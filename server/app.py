"""FastAPI 应用：账号 + 房间 + WebSocket。

权限模型：
- admin   ：玩家能做的一切 + 审核账号 / 审核房间 / 踢人 / 封禁
- player  ：进 active 房间（有口令要输）、申请建房（pending 等批准）、游玩
- pending ：注册后未审核，登录被拒
- banned  ：登录被拒，会话全部失效，在线连接被断开
"""
from __future__ import annotations

import logging
import os
import secrets
import time
from collections import defaultdict
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import auth, config, host, puzzles, store
from .game import MAX_PLAYERS, Room, registry

log = logging.getLogger("haiguitang")

BASE = Path(__file__).resolve().parent.parent
WEB = BASE / "web"

CONN: dict[str, dict[str, WebSocket]] = defaultdict(dict)  # room_code -> {pid: ws}
USER_WS: dict[int, WebSocket] = {}
USER_ROOM: dict[int, str] = {}


PW_FILE = BASE / "data" / "admin_password.txt"


def _bootstrap_admin() -> None:
    """库里一个账号都没有时，建第一个管理员。

    密码优先用 .env；没配就随机生成。生成的密码**只**写服务端日志和本地文件
    （权限 600），不走任何 HTTP 接口——公网访问者拿不到。
    """
    generated = not config.ADMIN_PASSWORD
    pwd = config.ADMIN_PASSWORD or secrets.token_urlsafe(12)
    store.create_user(config.ADMIN_USER, pwd, role="admin", status="active")

    if not generated:
        log.warning("首次启动，已创建管理员：%s（密码来自 .env）", config.ADMIN_USER)
        return

    try:
        PW_FILE.parent.mkdir(parents=True, exist_ok=True)
        PW_FILE.write_text(
            f"username: {config.ADMIN_USER}\npassword: {pwd}\n"
            "登录后请立刻在页面右上角改密码，然后删掉这个文件。\n",
            encoding="utf-8",
        )
        os.chmod(PW_FILE, 0o600)
        where = str(PW_FILE)
    except OSError as e:  # noqa: BLE001
        where = f"（写入失败：{e}）"

    log.warning(
        "\n"
        "================ 首次启动：管理员已生成 ================\n"
        "  用户名：%s\n"
        "  密  码：%s\n"
        "  已保存到：%s（权限 600）\n"
        "  这段只出现在服务端日志（docker logs）和上面的文件里，网页端不会显示。\n"
        "  登录后请立刻改密码，并删掉该文件。\n"
        "======================================================",
        config.ADMIN_USER,
        pwd,
        where,
    )


@asynccontextmanager
async def lifespan(_: FastAPI):
    from . import puzzles as puzzle_seed

    dsn = store.initialize()
    log.warning("数据库：%s", dsn)
    if store.seed_puzzles(puzzle_seed.PUZZLES):
        log.warning("已导入内置题库到数据库")

    if store.user_count() == 0:
        _bootstrap_admin()
    elif config.ADMIN_PASSWORD:
        if store.ensure_admin(config.ADMIN_USER, config.ADMIN_PASSWORD):
            log.warning("已创建初始管理员：%s", config.ADMIN_USER)
    yield


app = FastAPI(title="海龟汤 · 联机版", version="0.11.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(WEB)), name="static")


# ---------------- 鉴权辅助 ----------------

def bearer(req: Request) -> str | None:
    raw = req.headers.get("authorization") or ""
    return raw[7:].strip() if raw.lower().startswith("bearer ") else None


def cur_user(req: Request) -> dict:
    user = auth.current(bearer(req))
    if not user:
        raise HTTPException(401, "请先登录")
    return user


def admin_user(req: Request) -> dict:
    user = cur_user(req)
    if user["role"] != "admin":
        raise HTTPException(403, "需要管理员权限")
    return user


class Credentials(BaseModel):
    username: str
    password: str


class NewRoom(BaseModel):
    name: str
    password: str | None = None


class NewUser(BaseModel):
    username: str
    password: str
    role: str = "player"


class ChangePassword(BaseModel):
    old_password: str
    new_password: str


class DraftPuzzle(BaseModel):
    surface: str = ""
    truth: str = ""
    title: str = ""
    inspiration: str = ""
    direction: str = ""
    twist: str = ""
    hidden_info: str = ""


class CustomPuzzle(BaseModel):
    title: str = ""
    surface: str
    truth: str
    type: str = "人心长期行为"
    flavor: str = "清汤"
    difficulty: str = "中"
    per_player: int = 6
    core: str = ""
    facts: list[dict] | None = None
    forbidden: list[str] | None = None
    openers: list[str] | None = None
    keystones: list[str] | None = None
    accepted: list[str] | None = None
    reject: list[str] | None = None
    direction: str | None = None
    twist: str | None = None
    hidden_info: str | None = None


class Visibility(BaseModel):
    public: bool


# ---------------- 页面 ----------------

@app.get("/")
async def index():
    return FileResponse(str(WEB / "index.html"))


@app.get("/healthz")
async def healthz():
    return JSONResponse({"ok": True, "rooms": len(registry.rooms)})


@app.get("/api/status")
async def api_status():
    return config.status()


@app.get("/api/puzzles")
async def api_puzzles(req: Request):
    user = cur_user(req)
    out = []
    for p in store.list_puzzles_for(user):
        card = puzzles.public_card(p)
        card["mine"] = p.get("owner_id") == user["id"]
        card["source"] = p.get("source") or "builtin"
        card["status"] = p.get("status")
        out.append(card)
    return {"puzzles": out}


@app.post("/api/puzzles/analyze")
async def api_analyze_puzzle(body: DraftPuzzle, req: Request):
    """按作者选定的方向整理混合草稿，也支持沿用已分开的汤面和汤底。

    草稿有歧义时返回 ready=false + questions，前端让作者补一句再来。
    """
    user = cur_user(req)
    surface = (body.surface or "").strip()
    truth = (body.truth or "").strip()
    inspiration = body.inspiration.strip()
    direction = body.direction.strip()
    if max(len(inspiration), len(truth)) < 5:
        raise HTTPException(400, "请写一句五个字以上的灵感或汤底")
    if len(truth) > 4000 or len(inspiration) > 4000 or len(surface) > 600:
        raise HTTPException(400, "草稿太长了")
    if len(direction) > 300 or len(body.twist) > 600 or len(body.hidden_info) > 1200:
        raise HTTPException(400, "发展方向、反转或隐藏信息太长了")
    try:
        result = await host.analyze_puzzle(
            surface, truth, body.title[:60],
            inspiration=inspiration, direction=direction,
            twist=body.twist.strip(), hidden_info=body.hidden_info.strip(),
        )
    except Exception:  # noqa: BLE001
        log.exception("analyze puzzle failed")
        raise HTTPException(502, "主持人暂时分析不了，稍后再试") from None

    usage = result.pop("_usage", {})
    store.log_usage(
        user["id"], user["username"], "-", "analyze",
        body.title[:60] or (inspiration or truth)[:40], "补全" if result.get("ready") else "追问",
        usage.get("ptok", 0), usage.get("ctok", 0),
    )

    if not result.get("ready"):
        return {
            "ready": False,
            "questions": result.get("questions") or [],
            "partial": result.get("partial") or {},
        }
    return {"ready": True, "draft": {**result["draft"], "direction": direction}}


def _puzzle_author_notes(body: CustomPuzzle) -> dict:
    notes = {
        "direction": (body.direction, 300),
        "twist": (body.twist, 600),
        "hidden_info": (body.hidden_info, 1200),
    }
    if any(value is not None and len(value) > limit for value, limit in notes.values()):
        raise HTTPException(400, "发展方向、反转或隐藏信息太长了")
    return {key: value.strip() for key, (value, _) in notes.items() if value is not None}


@app.post("/api/puzzles")
async def api_create_puzzle(body: CustomPuzzle, req: Request):
    """保存自定义汤：只进数据库，不改代码里的内置题库。默认私有（只有作者和管理员能选）。"""
    user = cur_user(req)
    surface = (body.surface or "").strip()
    truth = (body.truth or "").strip()
    if len(surface) < 10 or len(truth) < 10:
        raise HTTPException(400, "汤面和汤底各自至少写 10 个字")
    if len(truth) > 4000:
        raise HTTPException(400, "汤底太长了")

    p = store.create_custom_puzzle(
        user["id"],
        {
            "title": body.title,
            "surface": surface,
            "truth": truth,
            "type": body.type,
            "flavor": body.flavor,
            "difficulty": body.difficulty,
            "per_player": body.per_player,
            "core": body.core,
            "facts": body.facts or [],
            "forbidden": body.forbidden or [],
            "openers": body.openers or [],
            "keystones": body.keystones or [],
            "accepted": body.accepted or [],
            "reject": body.reject or [],
            **_puzzle_author_notes(body),
            "status": "private",
        },
    )
    card = puzzles.public_card(p)
    card["mine"] = True
    card["source"] = "custom"
    return {"ok": True, "puzzle": card, "message": "已保存，房间选汤时能看到它"}


@app.delete("/api/puzzles/{pid}")
async def api_delete_puzzle(pid: str, req: Request):
    user = cur_user(req)
    p = store.get_puzzle(pid)
    if not p:
        raise HTTPException(404, "没有这碗汤")
    if (p.get("source") or "builtin") == "builtin":
        raise HTTPException(403, "内置汤不能删")
    if p.get("owner_id") != user["id"] and user["role"] != "admin":
        raise HTTPException(403, "只能删自己加的汤")
    store.delete_puzzle(pid)
    store.audit(user["id"], "puzzle_delete", pid)
    return {"ok": True, "message": "已删除"}


@app.get("/api/puzzles/{pid}")
async def api_get_puzzle(pid: str, req: Request):
    """只有作者和管理员能拿到完整内容（含汤底），用来回填编辑表单。"""
    user = cur_user(req)
    p = store.get_puzzle(pid)
    if not p:
        raise HTTPException(404, "没有这碗汤")
    if p.get("owner_id") != user["id"] and user["role"] != "admin":
        raise HTTPException(403, "只能看自己加的汤")
    full = puzzles.public_card(p)
    full.update(
        {
            "truth": p.get("truth") or "",
            "core": p.get("core") or "",
            "facts": p.get("facts") or [],
            "forbidden": p.get("forbidden") or [],
            "openers": p.get("openers") or [],
            "keystones": p.get("keystones") or [],
            "accepted": p.get("accepted") or [],
            "reject": p.get("reject") or [],
            "direction": p.get("direction") or "",
            "twist": p.get("twist") or "",
            "hidden_info": p.get("hidden_info") or "",
            "status": p.get("status"),
            "source": p.get("source") or "builtin",
        }
    )
    return {"puzzle": full}


def _assert_can_edit(p: dict | None, user: dict) -> None:
    if not p:
        raise HTTPException(404, "没有这碗汤")
    if (p.get("source") or "builtin") == "builtin":
        raise HTTPException(403, "内置汤不能改")
    if p.get("owner_id") != user["id"] and user["role"] != "admin":
        raise HTTPException(403, "只能改自己加的汤")


@app.put("/api/puzzles/{pid}")
async def api_update_puzzle(pid: str, body: CustomPuzzle, req: Request):
    """改自己加的汤。汤面/汤底/所有参数都能改，owner 和可见性不变。"""
    user = cur_user(req)
    p = store.get_puzzle(pid)
    _assert_can_edit(p, user)

    surface = (body.surface or "").strip()
    truth = (body.truth or "").strip()
    if len(surface) < 10 or len(truth) < 10:
        raise HTTPException(400, "汤面和汤底各自至少写 10 个字")
    if len(truth) > 4000:
        raise HTTPException(400, "汤底太长了")

    updated = store.update_puzzle(
        pid,
        {
            "title": (body.title or p["title"])[:60],
            "surface": surface,
            "truth": truth,
            "type": body.type,
            "flavor": body.flavor,
            "difficulty": body.difficulty,
            "per_player": max(4, min(20, int(body.per_player or 6))),
            "core": body.core,
            "facts": body.facts or [],
            "forbidden": body.forbidden or [],
            "openers": body.openers or [],
            "keystones": body.keystones or [],
            "accepted": body.accepted or [],
            "reject": body.reject or [],
            **_puzzle_author_notes(body),
        },
        user["id"],
    )
    card = puzzles.public_card(updated)
    card["mine"] = True
    card["source"] = "custom"
    card["status"] = updated.get("status")
    return {"ok": True, "puzzle": card, "message": "已保存修改"}


@app.post("/api/puzzles/{pid}/visibility")
async def api_puzzle_visibility(pid: str, body: Visibility, req: Request):
    """私有 ↔ 公开。公开后所有人能在选汤列表里看到并开局。"""
    user = cur_user(req)
    p = store.get_puzzle(pid)
    _assert_can_edit(p, user)
    status = "active" if body.public else "private"
    store.set_puzzle_status(pid, status, user["id"])
    return {
        "ok": True,
        "status": status,
        "message": "已公开，所有人都能在选汤列表里看到"
        if body.public
        else "已收回，只有你自己能选",
    }


# ---------------- 账号 ----------------

@app.post("/api/register")
async def api_register(body: Credentials, req: Request):
    if not config.ALLOW_REGISTER:
        raise HTTPException(403, "注册已关闭，请联系管理员开号")
    ip = req.client.host if req.client else "-"
    try:
        user = auth.register(body.username, body.password, ip)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    return {"ok": True, "user": user, "message": "注册成功。等管理员审核通过后就能登录。"}


@app.post("/api/login")
async def api_login(body: Credentials, req: Request):
    ip = req.client.host if req.client else "-"
    try:
        token, user = auth.login(body.username, body.password, ip)
    except ValueError as e:
        raise HTTPException(401, str(e)) from None
    return {"token": token, "user": user}


@app.post("/api/logout")
async def api_logout(req: Request):
    user = cur_user(req)
    auth.logout(bearer(req), user["id"])
    return {"ok": True}


@app.get("/api/players/{uid}/profile")
async def api_player_card(uid: int, req: Request):
    """房间内点别人头像看的简档：段位、场次、场均、最近两条高光。不含画像。"""
    cur_user(req)
    p = store.player_profile(uid)
    if not p:
        raise HTTPException(404, "没有这个账号")
    return {
        "profile": {
            "username": p["username"],
            "rank": p["rank"],
            "rounds": p["rounds"],
            "avg": p["avg"],
            "rank_rounds": p["rank_rounds"],
            "rank_avg": p["rank_avg"],
            "best": p["best"],
            "highlights": (p["highlights"] or [])[:2],
        }
    }


@app.get("/api/me/profile")
async def api_profile(req: Request):
    """玩家主页：贡献排位、历史战绩、高光提问、模型画像。"""
    user = cur_user(req)
    p = store.player_profile(user["id"])
    if not p:
        raise HTTPException(404, "没有这个账号")
    return {"profile": p}


@app.post("/api/me/profile/bio")
async def api_profile_bio(req: Request):
    """重新生成画像。限频：打满 5 局，或过 24 小时。"""
    user = cur_user(req)
    p = store.player_profile(user["id"])
    if not p:
        raise HTTPException(404, "没有这个账号")
    if p["rounds"] < 1:
        raise HTTPException(400, "先打一局，才有东西可写")

    now = time.time()
    if p["bio"]:
        played = p["rounds"] - p["bio_rounds"]
        cooled = now - p["bio_at"] >= 86400
        if played < 5 and not cooled:
            hours = int((86400 - (now - p["bio_at"])) // 3600) + 1
            raise HTTPException(
                429,
                f"画像还没旧。再打 {5 - played} 局，或者等 {hours} 小时。",
            )

    try:
        r = await host.generate_bio(p)
    except Exception:  # noqa: BLE001
        log.exception("generate_bio failed")
        raise HTTPException(502, "解说员没空，稍后再试") from None

    store.set_bio(user["id"], r["bio"], p["rounds"])
    usage = r.get("_usage") or {}
    store.log_usage(
        user["id"], user["username"], "-", "bio", "玩家画像", "生成",
        usage.get("ptok", 0), usage.get("ctok", 0),
    )
    return {"bio": r["bio"], "profile": store.player_profile(user["id"])}


@app.get("/api/me")
async def api_me(req: Request):
    return cur_user(req)


@app.post("/api/me/password")
async def api_change_password(body: ChangePassword, req: Request):
    """自己改密码。旧密码必须对，否则拒绝。"""
    user = cur_user(req)
    row = store.get_user(user["id"])
    if not row or not store.verify(body.old_password or "", row["pass_hash"], row["pass_salt"]):
        raise HTTPException(400, "当前密码不对")
    if body.new_password == body.old_password:
        raise HTTPException(400, "新密码不能和当前密码一样")
    try:
        store.change_password(user["id"], body.new_password)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    store.audit(user["id"], "password_change", user["username"])
    return {"ok": True, "message": "密码已修改，下次登录用新密码"}


# ---------------- 房间 ----------------

def _room_public(row, viewer: dict) -> dict:
    live = registry.get(row["code"])
    return {
        "code": row["code"],
        "name": row["name"],
        "host": row["host_name"],
        "status": row["status"],
        "has_password": bool(row["pass_hash"]),
        "mine": row["host_id"] == viewer["id"],
        "online": len(live.players) if live else 0,
    }


@app.get("/api/rooms")
async def api_rooms(req: Request):
    user = cur_user(req)
    out = []
    for row in store.list_rooms():
        visible = (
            row["status"] == "active"
            or user["role"] == "admin"
            or row["host_id"] == user["id"]
        )
        if visible and row["status"] != "closed":
            out.append(_room_public(row, user))
    out.sort(key=lambda r: (r["status"] != "active", -int(r["online"])))
    return {"rooms": out}


@app.post("/api/rooms")
async def api_create_room(body: NewRoom, req: Request):
    user = cur_user(req)
    # 管理员建的房直接可用；普通玩家要等审核
    status = "active" if user["role"] == "admin" else "pending"
    try:
        room = store.create_room(body.name, user["id"], body.password, status)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    msg = "房间已创建" if status == "active" else "建房申请已提交，等管理员批准后就能进"
    return {"room": room, "message": msg}


# ---------------- 管理面 ------------

def _user_row(row, usage: dict | None = None) -> dict:
    u = usage or {}
    return {
        "id": row["id"],
        "username": row["username"],
        "role": row["role"],
        "status": row["status"],
        "created_at": row["created_at"],
        "last_login": row["last_login"],
        "online": row["id"] in USER_WS,
        "room": USER_ROOM.get(row["id"]),
        "calls": u.get("calls", 0),
        "tokens": u.get("tokens", 0),
        "last_at": u.get("last_at"),
    }


@app.get("/api/admin/overview")
async def admin_overview(req: Request):
    admin_user(req)
    rows = store.list_users()
    rooms = store.list_rooms()
    usage = store.usage_summary()
    return {
        "users": [_user_row(r, usage.get(int(r["id"]))) for r in rows],
        "total_tokens": sum(u["tokens"] for u in usage.values()),
        "total_calls": sum(u["calls"] for u in usage.values()),
        "rooms": [
            {
                "code": r["code"],
                "name": r["name"],
                "host": r["host_name"],
                "status": r["status"],
                "has_password": bool(r["pass_hash"]),
                "online": len(registry.get(r["code"]).players) if registry.get(r["code"]) else 0,
            }
            for r in rooms
        ],
        "audit": [
            {"at": a["at"], "who": a["username"] or "-", "action": a["action"], "detail": a["detail"]}
            for a in store.recent_audit(30)
        ],
    }


async def kick_user(uid: int, reason: str) -> None:
    rid = USER_ROOM.get(uid)
    if rid:
        live = registry.get(rid)
        if live:
            live.leave(f"u{uid}", hard=True)
            await broadcast(live)
    ws = USER_WS.get(uid)
    if ws:
        try:
            await ws.send_json({"type": "kicked", "message": reason})
            await ws.close(code=4003, reason=reason[:100])
        except Exception:  # noqa: BLE001
            pass
    USER_WS.pop(uid, None)
    USER_ROOM.pop(uid, None)


@app.post("/api/admin/user")
async def admin_create_user(body: NewUser, req: Request):
    """管理员直接开号，建出来就是 active，不用再审一遍。"""
    adm = admin_user(req)
    role = body.role if body.role in ("admin", "player") else "player"
    try:
        uid = store.create_user(body.username, body.password, role=role, status="active")
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    store.audit(adm["id"], "user_create", f"{body.username}/{role}")
    return {"ok": True, "id": uid, "message": f"账号 {body.username} 已创建"}


@app.delete("/api/admin/user/{uid}")
async def admin_delete_user(uid: int, req: Request):
    adm = admin_user(req)
    if uid == adm["id"]:
        raise HTTPException(400, "不能删除自己")
    row = store.get_user(uid)
    if not row:
        raise HTTPException(404, "没有这个账号")
    name = row["username"]
    await kick_user(uid, "账号已被管理员删除")
    store.delete_user(uid)
    store.audit(adm["id"], "user_delete", f"{name}#{uid}")
    return {"ok": True, "message": f"已删除 {name}"}


@app.get("/api/admin/user/{uid}/usage")
async def admin_user_usage(uid: int, req: Request):
    admin_user(req)
    return {
        "rows": [
            {
                "at": r["at"],
                "room": r["room"],
                "kind": r["kind"],
                "question": r["question"],
                "answer": r["answer"],
                "total": r["total"],
            }
            for r in store.recent_usage(uid, 30)
        ]
    }


@app.post("/api/admin/user/{uid}/{action}")
async def admin_user_action(uid: int, action: str, req: Request):
    adm = admin_user(req)
    if uid == adm["id"] and action in ("reject", "ban"):
        raise HTTPException(400, "不能对自己操作")

    if action == "approve":
        store.set_user_status(uid, "active", adm["id"])
    elif action == "reject":
        store.set_user_status(uid, "rejected", adm["id"])
        store.drop_sessions_for_user(uid)
        await kick_user(uid, "账号审核未通过")
    elif action == "ban":
        store.set_user_status(uid, "banned", adm["id"])
        store.drop_sessions_for_user(uid)
        await kick_user(uid, "账号已被封禁")
    elif action == "unban":
        store.set_user_status(uid, "active", adm["id"])
    else:
        raise HTTPException(400, "未知操作")
    return {"ok": True}


@app.post("/api/admin/room/{code}/{action}")
async def admin_room_action(code: str, action: str, req: Request):
    adm = admin_user(req)
    if action == "approve":
        store.set_room_status(code, "active", adm["id"])
    elif action == "close":
        store.set_room_status(code, "closed", adm["id"])
    else:
        raise HTTPException(400, "未知操作")
    return {"ok": True}


@app.post("/api/admin/kick/{uid}")
async def admin_kick(uid: int, req: Request):
    adm = admin_user(req)
    if uid == adm["id"]:
        raise HTTPException(400, "踢自己干什么")
    await kick_user(uid, f"被管理员 {adm['username']} 移出房间")
    store.audit(adm["id"], "kick", str(uid))
    return {"ok": True}


# ---------------- WebSocket ----------------

async def broadcast(room: Room) -> None:
    state = room.snapshot()
    recipients = [
        (pid, ws, room.private_state(pid))
        for pid, ws in list(CONN[room.id].items()) if pid in room.players
    ]
    dead = []
    for pid, ws, private in recipients:
        if CONN[room.id].get(pid) is not ws:
            continue
        try:
            await ws.send_json({"type": "state", "state": state, "private": private})
        except Exception:  # noqa: BLE001
            dead.append((pid, ws))
    for pid, ws in dead:
        if CONN[room.id].get(pid) is ws:
            CONN[room.id].pop(pid, None)
            room.leave(pid, hard=False)


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket, token: str = ""):
    user = auth.current(token)
    if not user:
        await ws.close(code=4401)
        return

    await ws.accept()
    uid = int(user["id"])
    pid = f"u{uid}"
    room: Room | None = None

    # 同一账号重复连接：踢掉旧的，避免一个人占两个座位
    old = USER_WS.get(uid)
    if old is not None:
        try:
            await old.close(code=4002, reason="账号在别处打开了")
        except Exception:  # noqa: BLE001
            pass

    USER_WS[uid] = ws
    await ws.send_json(
        {"type": "hello", "player_id": pid, "name": user["username"], "role": user["role"]}
    )

    async def err(msg: str):
        await ws.send_json({"type": "error", "message": msg})

    try:
        while True:
            msg = await ws.receive_json()
            kind = msg.get("type")

            if kind == "enter":
                if room is not None:
                    await err("你已经在房间里了")
                    continue
                code = str(msg.get("room") or "").strip()
                pwd = str(msg.get("password") or "")
                row = store.get_room(code)
                if not row:
                    await err("没有这个房间")
                    continue
                if row["status"] == "closed":
                    await err("这个房间已经关闭")
                    continue
                if row["status"] != "active" and user["role"] != "admin":
                    await err("房间还没被批准，等等管理员")
                    continue
                if not store.check_room_password(row, pwd):
                    await err("房间口令不对")
                    continue

                room = registry.get_or_create(code)
                try:
                    room.join(uid, user["username"], as_host=(row["host_id"] == uid))
                except ValueError as e:
                    room = None
                    await err(str(e))
                    continue
                CONN[code][pid] = ws
                USER_ROOM[uid] = code
                # 先告诉进入者"你进来了"，再广播状态，前端才知道该切到游戏视图
                await ws.send_json({"type": "entered", "room": code, "name": row["name"]})
                await broadcast(room)
                continue

            if room is None:
                await err("还没进房间")
                continue
            if CONN[room.id].get(pid) is not ws:
                break

            try:
                if kind == "start":
                    pz = store.get_puzzle(str(msg.get("puzzle_id") or ""))
                    if not store.can_use_puzzle(pz, user):
                        await ws.send_json({"type": "error", "message": "这碗汤你没有权限用"})
                        continue
                    room.start(pid, pz["id"])
                    await broadcast(room)
                elif kind == "ask":
                    text = str(msg.get("text") or "")
                    room.active_player(pid)
                    await ws.send_json({"type": "thinking", "who": "主持人", "text": "正在判定提问"})
                    await room.ask(pid, text)
                    await broadcast(room)
                elif kind == "talk":
                    await room.talk(pid, str(msg.get("text") or ""))
                    await broadcast(room)
                elif kind == "judge_talk":
                    await room.judge_talk(pid, str(msg.get("text") or ""))
                    await broadcast(room)
                elif kind == "guess":
                    text = str(msg.get("text") or "")
                    await room.guess(pid, text)
                    await broadcast(room)
                elif kind == "group_answer":
                    teammates = msg.get("teammates")
                    if not isinstance(teammates, list) or len(teammates) > MAX_PLAYERS or any(
                        not isinstance(member, str) for member in teammates
                    ):
                        raise ValueError("请选择有效的队友")
                    room.propose_group_answer(pid, str(msg.get("text") or ""), teammates)
                    await broadcast(room)
                elif kind == "group_answer_reply":
                    await room.reply_group_answer(pid, str(msg.get("id") or ""), msg.get("accept") is True)
                    await broadcast(room)
                elif kind == "hint":
                    room.hint(pid)
                    await broadcast(room)
                elif kind == "pass":
                    room.pass_turn(pid)
                    await broadcast(room)
                elif kind == "reveal":
                    room.reveal(pid)
                    await broadcast(room)
                elif kind == "end":
                    room.end_round(pid)
                    await broadcast(room)
                elif kind == "watch":
                    room.watch(pid)
                    await broadcast(room)
                elif kind == "unwatch":
                    room.unwatch(pid)
                    await broadcast(room)
                elif kind == "resync":
                    await ws.send_json({"type": "state", "state": room.snapshot(), "private": room.private_state(pid)})
                elif kind == "leave":
                    code = room.id
                    room.leave(pid, hard=True)
                    CONN[code].pop(pid, None)
                    USER_ROOM.pop(uid, None)
                    await ws.send_json({"type": "left"})
                    await broadcast(room)
                    registry.drop_if_empty(code)
                    room = None
                elif kind == "ping":
                    await ws.send_json({"type": "pong"})
                else:
                    await err(f"不认识的消息类型：{kind}")
            except ValueError as e:
                await err(str(e))
                if room is not None:
                    await broadcast(room)
            except Exception as e:  # noqa: BLE001
                log.exception("ws handler failed")
                await err(f"出错了：{e}")

    except WebSocketDisconnect:
        pass
    except Exception:  # noqa: BLE001
        log.exception("ws loop crashed")
    finally:
        if USER_WS.get(uid) is ws:
            USER_WS.pop(uid, None)
        if room is not None and CONN[room.id].get(pid) is ws:
            CONN[room.id].pop(pid, None)
            USER_ROOM.pop(uid, None)
            room.leave(pid, hard=False)
            await broadcast(room)
            registry.drop_if_empty(room.id)
