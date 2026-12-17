"""FastAPI 应用：账号 + 房间 + WebSocket。

权限模型：
- admin   ：玩家能做的一切 + 管理账号与房间的封禁、删除
- player  ：进 active 房间（有口令要输）、直接建房、游玩
- banned  ：登录被拒，会话全部失效，在线连接被断开
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import logging
import os
import random
import secrets
import time
from collections import defaultdict
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.exc import IntegrityError

from . import night
from . import auth, avatars, banter, config, host, puzzle_quality, puzzles, store
from .awards import RoundAwards, validate_awards
from .game import AnswerFit, GuidedRoom, MAX_PLAYERS, Player, PrankFlight, Question, Room, SoupVote, TableFlip, registry
from .library import HALL_PUZZLES
from .mechanism import HostTurn, MechanismRoom
from .mechanism_cases import BUILTIN_CASES, MechanismCase

log = logging.getLogger("haiguitang")

BASE = Path(__file__).resolve().parent.parent
WEB = BASE / "web"
PREVIEW = BASE / "frontend" / "dist"

CONN: dict[str, dict[str, WebSocket]] = defaultdict(dict)  # room_code -> {pid: ws}
USER_WS: dict[int, WebSocket] = {}
USER_ROOM: dict[int, str] = {}
WEB_PRESENCE: dict[int, dict[WebSocket, str]] = defaultdict(dict)
VOTE_TASKS: set[asyncio.Task] = set()
QUALITY_JOBS: set[tuple[str, str]] = set()
ASK_TASKS: set[asyncio.Task] = set()
PRANK_TASKS: set[asyncio.Task] = set()
AWARD_TASKS: set[asyncio.Task] = set()
BANTER_TASKS: set[asyncio.Task] = set()
GUEST_TASKS: set[asyncio.Task] = set()
GUEST_LIFETIME = 4 * 3600
GUEST_JOIN_TIMEOUT = 60
GUEST_RECONNECT_TIMEOUT = 180
GUEST_ACTIONS = {
    "adult_reply", "ward_pose",
    "ask", "talk", "room_talk", "judge_talk", "guess", "group_answer", "group_answer_reply", "hint", "reveal", "give_up",
    "vote_soup", "next_suggest", "next_vote", "review_answer", "clue_follow", "table_presence",
    "theory_submit", "conclude", "answer_fit", "inspect_film", "inspect_scene",
    "table_flip", "table_flip_recover",
    "causal_chain", "watch", "unwatch", "leave", "resync", "ping", "table_slap", "prank_throw", "prank_wash", "prank_reflect",
    "mechanism_role", "mechanism_inspect", "mechanism_share", "mechanism_timeline", "mechanism_talk",
    "mechanism_follow", "mechanism_ask", "mechanism_submit",
}


@dataclass
class GuestSession:
    token: str
    uid: int
    code: str
    name: str
    expires_at: float
    password_proof: str
    timer: asyncio.TimerHandle | None = None
    deadline: float = 0

    def user(self) -> dict:
        return {"id": self.uid, "username": self.name, "role": "guest"}


GUESTS: dict[str, GuestSession] = {}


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
    if store.seed_puzzles([*puzzle_seed.PUZZLES, *HALL_PUZZLES], refresh_existing=True):
        log.warning("已同步内置题库到数据库")

    if store.user_count() == 0:
        _bootstrap_admin()
    elif config.ADMIN_PASSWORD:
        if store.ensure_admin(config.ADMIN_USER, config.ADMIN_PASSWORD):
            log.warning("已创建初始管理员：%s", config.ADMIN_USER)
    try:
        yield
    finally:
        for guest in GUESTS.values():
            if guest.timer:
                guest.timer.cancel()
        GUESTS.clear()
        tasks = tuple(ASK_TASKS | PRANK_TASKS | AWARD_TASKS | BANTER_TASKS | VOTE_TASKS | GUEST_TASKS)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


app = FastAPI(title="海龟汤 · 联机版", version="0.16.0", lifespan=lifespan)
app.add_api_websocket_route("/ws/night", night.endpoint)
app.mount("/static", StaticFiles(directory=str(WEB)), name="static")
if (PREVIEW / "index.html").is_file():
    app.mount("/preview", StaticFiles(directory=PREVIEW, html=True), name="preview")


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


def _room_resume_proof(room: dict, token: str) -> str:
    """Bind a verified room visit to its login session and current password."""
    if not room["pass_hash"]:
        return ""
    message = f"room-resume:{room['code']}:{token}".encode()
    return hmac.digest(room["pass_hash"].encode(), message, "sha256").hex()


class Credentials(BaseModel):
    username: str
    password: str


class FriendRequest(BaseModel):
    username: str = Field(min_length=1, max_length=20)


class NewRoom(BaseModel):
    name: str
    password: str | None = None


class CreateRoom(NewRoom):
    mode: Literal["classic", "mechanism", "guided"] = "classic"


class GuestInvite(BaseModel):
    invite: str = Field(max_length=64)


class GuestJoin(GuestInvite):
    nickname: str = Field(min_length=1, max_length=12)
    password: str = Field(default="", max_length=128)


class GuestSettings(BaseModel):
    enabled: bool = Field(strict=True)


class MechanismDraft(BaseModel):
    idea: str = Field(min_length=5, max_length=2000)


class MechanismImport(BaseModel):
    cases: list[MechanismCase] = Field(min_length=1, max_length=10)


class ChangePassword(BaseModel):
    old_password: str
    new_password: str


class PlayerFeedback(BaseModel):
    category: str
    topic: str = ""
    message: str


class DraftPuzzle(BaseModel):
    adult: bool = False
    surface: str = ""
    truth: str = ""
    title: str = ""
    inspiration: str = ""
    direction: str = ""
    twist: str = ""
    hidden_info: str = ""
    preserve_text: bool = False
    target_difficulty: Literal["", "浅", "中", "深"] = ""


class CustomPuzzle(BaseModel):
    adult: bool = False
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
    series: str | None = None


class ImportedPuzzle(CustomPuzzle):
    surface: str | list[str]
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,39}$")
    warnings: list[Literal["死亡", "超自然"]] = Field(default_factory=list, max_length=2)


class QualityAction(BaseModel):
    digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    action: Literal["submit", "audit", "blind"]
    note: str = Field(default="", max_length=1000)


class SoupRating(BaseModel):
    rating: int = Field(strict=True, ge=1, le=5)
    feedback: str = Field(default="", max_length=400)


class Visibility(BaseModel):
    public: bool


class GameSettings(BaseModel):
    hint_cost: int = Field(strict=True, ge=0, le=100)


# ---------------- 页面 ----------------

@app.get("/", response_class=HTMLResponse)
def index():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    for name in ("style.css", "app.js"):
        version = hashlib.sha256((WEB / name).read_bytes()).hexdigest()[:16]
        path = f"/static/{name}"
        html = html.replace(f'{path}"', f'{path}?v={version}"')
    return HTMLResponse(html, headers={"Cache-Control": "no-cache"})


@app.get("/healthz")
async def healthz():
    return JSONResponse({"ok": True, "rooms": len(registry.rooms)})


@app.get("/api/status")
async def api_status():
    return config.status()


@app.get("/api/puzzles")
async def api_puzzles(req: Request):
    user = cur_user(req)
    return _puzzle_cards(user)


@app.get("/api/puzzles/catalog")
async def api_puzzle_catalog(req: Request):
    cur_user(req)
    tutorials, hall = [], []
    for puzzle in store.list_puzzles():
        if puzzle["source"] == "builtin":
            (tutorials if puzzles.is_tutorial(puzzle) else hall).append(puzzles.public_card(puzzle))
    hall.extend(puzzles.public_card(puzzle) for puzzle in store.approved_puzzles() if puzzle["source"] != "builtin")
    return {"tutorials": tutorials, "hall": hall}


@app.get("/api/admin/puzzles")
async def api_admin_puzzles(req: Request):
    admin_user(req)
    return {"puzzles": [puzzles.public_card(p, for_admin=True) for p in store.list_puzzles() if p["source"] == "builtin"]}


def _puzzle_cards(user: dict, room: dict | None = None) -> dict:
    if room and room["mode"] == "mechanism":
        return {"puzzles": []}
    out = []
    recommended = {p["id"]: p["quality_score"] for p in store.approved_puzzles(recommended_only=True)}
    for p in store.list_puzzles_for(user, room):
        if room and puzzles.is_tutorial(p):
            continue
        card = puzzles.public_card(p)
        card["mine"] = p.get("owner_id") == user["id"]
        card["source"] = p.get("source") or "builtin"
        card["status"] = p.get("status")
        card["room_scoped"] = bool(p.get("room_code"))
        card["votable"] = _votable(p, room["code"]) if room else False
        card["quality_score"] = recommended.get(p["id"])
        out.append(card)
    return {"puzzles": out}


@app.get("/api/rooms/{code}/puzzles")
async def api_room_puzzles(code: str, req: Request):
    guest = guest_session(bearer(req))
    if guest and code == guest.code and USER_ROOM.get(guest.uid) == code:
        row = store.get_room(code)
        if row and row["status"] == "active" and row["guest_invite"]:
            return _puzzle_cards(guest.user(), row)
    user = cur_user(req)
    return _puzzle_cards(user, _room_access(code, user))


@app.post("/api/puzzles/analyze")
async def api_analyze_puzzle(body: DraftPuzzle, req: Request):
    """按作者选定的方向整理混合草稿，也支持沿用已分开的汤面和汤底。

    有歧义返回 questions，未通过试推返回 feedback。trial 只供本次创作核对。
    """
    user = cur_user(req)
    surface = (body.surface or "").strip()
    truth = (body.truth or "").strip()
    inspiration = body.inspiration.strip()
    direction = body.direction.strip()
    if body.preserve_text and min(len(surface), len(truth)) < 10:
        raise HTTPException(400, "汤面和汤底各自至少写 10 个字")
    if max(len(inspiration), len(truth)) < 5:
        raise HTTPException(400, "请写一句五个字以上的灵感或汤底")
    if len(truth) > 4000 or len(inspiration) > 4000 or len(surface) > 600:
        raise HTTPException(400, "草稿太长了")
    if len(direction) > 300 or len(body.twist) > 600 or len(body.hidden_info) > 1200:
        raise HTTPException(400, "发展方向、反转或隐藏信息太长了")
    try:
        result = await host.analyze_puzzle(
            surface, truth, body.title[:60],
            inspiration=inspiration, direction=("18+ 成人方向。" if body.adult else "") + direction,
            twist=body.twist.strip(), hidden_info=body.hidden_info.strip(),
            preserve_text=body.preserve_text, target_difficulty=body.target_difficulty,
        )
    except Exception:  # noqa: BLE001
        log.exception("analyze puzzle failed")
        raise HTTPException(502, "主持人暂时分析不了，稍后再试") from None

    usage = result.pop("_usage", {})
    store.log_usage(
        user["id"], user["username"], "-", "analyze",
        "（创作草稿已隐藏）", "补全" if result.get("ready") else ("退稿" if result.get("feedback") else "追问"),
        usage.get("ptok", 0), usage.get("ctok", 0),
    )

    if not result.get("ready"):
        if result.get("feedback"):
            return {"ready": False, "feedback": result["feedback"]}
        return {
            "ready": False,
            "questions": result.get("questions") or [],
            "partial": result.get("partial") or {},
        }
    draft = result["draft"]
    if body.preserve_text:
        draft.update(surface=surface, truth=truth)
    response = {"ready": True, "draft": {**draft, "direction": direction}}
    if not body.preserve_text and result.get("trial"):
        response["trial"] = result["trial"]
    return response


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
    user = cur_user(req)
    code = USER_ROOM.get(user["id"])
    if not code:
        own = [row for row in store.list_rooms(host_id=user["id"]) if row["status"] != "closed"]
        if len(own) != 1:
            raise HTTPException(400, "请先选择要提交新汤的房间")
        code = own[0]["code"]
    return await _create_room_puzzle(body, user, _room_access(code, user))


@app.post("/api/rooms/{code}/puzzles")
async def api_create_room_puzzle(code: str, body: CustomPuzzle, req: Request):
    user = cur_user(req)
    return await _create_room_puzzle(body, user, _room_access(code, user))


async def _screen(body):
    try:
        return await host.classify_submission(body.model_dump())
    except Exception:
        return ["18+", "复核未完成"]


def _check_editor_age(req, p):
    if puzzles.adult(p) and req.query_params.get("adult") != "yes":
        raise HTTPException(403, "查看强烈内容前请确认已满 18 岁")


async def _create_room_puzzle(body: CustomPuzzle, user: dict, room: dict) -> dict:
    if room["mode"] == "mechanism":
        raise HTTPException(400, "机制汤房使用独立场景，请到普通房投稿")
    surface = (body.surface or "").strip()
    truth = (body.truth or "").strip()
    if len(surface) < 10 or len(truth) < 10:
        raise HTTPException(400, "汤面和汤底各自至少写 10 个字")
    if len(truth) > 4000:
        raise HTTPException(400, "汤底太长了")

    warnings = await _screen(body)
    author = store.get_user(user["id"])
    if not author or author["status"] != "active":
        raise HTTPException(403, "账号不可用")
    _room_access(room["code"], user)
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
            "room_code": room["code"],
            "warnings": warnings,
            "status": "private" if "复核未完成" in warnings else "active",
        },
    )
    card = puzzles.public_card(p)
    card["mine"] = True
    card["source"] = "custom"
    await _room_puzzles_changed(room["code"])
    return {"ok": True, "puzzle": card, "message": "复核未通过，仅存草稿，请修改后重新保存" if "复核未完成" in warnings else "已提交，本房间可以选这碗汤"}


@app.delete("/api/puzzles/{pid}")
async def api_delete_puzzle(pid: str, req: Request):
    user = cur_user(req)
    p = store.get_puzzle(pid)
    _assert_can_edit(p, user)
    store.set_puzzle_status(pid, "hidden", user["id"])
    await _builtin_puzzles_changed()
    return {"ok": True, "message": "已下架"}


@app.get("/api/puzzles/recommended")
async def api_recommended_puzzles(req: Request):
    cur_user(req)
    rows = store.approved_puzzles(recommended_only=True)
    rows = [row for row in rows if not puzzles.is_tutorial(row)]
    rows.sort(key=lambda row: (-row["quality_score"], row["title"]))
    stats = store.puzzle_statistics([row["id"] for row in rows[:12]])
    return {"puzzles": [{**puzzles.public_card(row), "quality_score": row["quality_score"],
                         "rating": (stats.get(row["id"]) or {}).get("rating")}
                        for row in rows[:12]]}


class TrialAction(BaseModel):
    digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    action: Literal["open", "ask", "guess", "fair"]
    text: str = Field(default="", max_length=1000)
    adult: bool = Field(default=False, strict=True)
    fair: bool | None = Field(default=None, strict=True)


@app.get("/api/trials")
def trial_list(req: Request):
    rows = store.trial_queue(cur_user(req)["id"])
    return {"items": [{"id": p["id"], "digest": p["digest"], "title": p["title"],
                       "adult": puzzles.adult(p), "tags": puzzles.public_card(p).get("tags", [])} for p in rows]}


@app.post("/api/trials/{pid}")
async def trial_play(pid: str, body: TrialAction, req: Request):
    uid = cur_user(req)["id"]
    if puzzles.adult(store.get_puzzle(pid)) and not body.adult:
        raise HTTPException(403, "请确认已满 18 岁")
    args = (uid, pid, body.digest, body.action)
    try:
        p, qa, result = store.independent_trial(*args, fair=body.fair)
        if body.action in ("ask", "guess"):
            text = body.text.strip()
            if not text:
                raise HTTPException(400, "请填写问题或推断")
            try:
                if body.action == "ask":
                    answer = await host.judge_answer(p, {"asker": "盲测", "recent": qa[-8:], "confirmed": []}, text)
                    change = {"answer": {"name": "盲测", "q": text, "a": answer["answer"]}}
                else:
                    change = {"solved": (await host.judge_guess(p, text))["correct"] is True}
            except Exception:
                raise HTTPException(502, "主持暂不可用，本次不计入盲测")
            cur_user(req)
            p, qa, result = store.independent_trial(*args, step=len(qa), **change)
    except (ValueError, IntegrityError) as exc:
        raise HTTPException(409, str(exc) if isinstance(exc, ValueError) else "请重新打开盲测")
    if body.action == "fair":
        await _builtin_puzzles_changed()
        return {"ok": True}
    view = dict(surface=p["surface"], qa=qa, remaining=p["per_player"] - len(qa))
    if result is not None:
        view.update(solved=bool(result), truth=p["truth"])
    return view


@app.get("/api/puzzle-quality")
async def api_quality_queue(req: Request):
    user = cur_user(req)
    rows = [p for p in store.list_puzzles(include_hidden=True)
            if user["role"] == "admin" or p["owner_id"] == user["id"]]
    current = store.current_quality_status(rows)
    return {"puzzles": [{**puzzles.public_card(row), "source": row["source"], "status": row["status"],
                         "digest": puzzle_quality.fingerprint(row), **current.get(row["id"], {})} for row in rows]}


@app.post("/api/puzzle-quality/import", status_code=201)
async def api_import_puzzle(body: ImportedPuzzle, req: Request):
    user = admin_user(req)
    data = body.model_dump(exclude={"id", "adult"})
    surface = body.surface if isinstance(body.surface, str) else "\n".join(body.surface)
    if len(surface) > 6000 or len(body.truth) > 4000 or len(body.facts or []) > 40 or len(body.model_dump_json()) > 40_000:
        raise HTTPException(400, "汤面、汤底或 facts 超出导入长度限制")
    if store.get_puzzle(body.id):
        raise HTTPException(409, "该题目 ID 已存在，请通过编辑保留原版本")
    try:
        data["warnings"] = await _screen(body)
        saved = store.create_custom_puzzle(user["id"], data, puzzle_id=body.id)
    except IntegrityError:
        raise HTTPException(409, "该题目 ID 已存在")
    return {"id": saved["id"]}


@app.get("/api/puzzle-quality/{pid}")
async def api_quality_detail(pid: str, req: Request):
    user = cur_user(req)
    puzzle = store.get_puzzle(pid)
    _assert_can_edit(puzzle, user)
    _check_editor_age(req, puzzle)
    record = store.puzzle_quality_record(pid)
    if not record:
        raise HTTPException(404, "没有这碗汤")
    store.record_puzzle_reveals(pid, [user["id"]], "editor")
    if req.query_params.get("adult") != "yes":
        record["versions"] = [v for v in record["versions"] if not puzzles.adult(v["content"])]
    return {**record, "checks": puzzle_quality.check(record["puzzle"]),
            "feedback": store.puzzle_feedback(pid)}


@app.post("/api/puzzle-quality/{pid}")
async def api_quality_action(pid: str, body: QualityAction, req: Request):
    user = cur_user(req)
    puzzle = store.get_puzzle(pid)
    _assert_can_edit(puzzle, user)
    _check_editor_age(req, puzzle)
    if puzzle["status"] == "hidden" or "复核未完成" in (puzzle["warnings"] or []):
        raise HTTPException(409, "请先完成内容复核")
    if body.action == "submit" and (puzzle["source"] != "custom" or puzzle["owner_id"] != user["id"]):
        raise HTTPException(403, "只有作者可以申请公开")
    if body.action != "submit":
        admin_user(req)
    if puzzle_quality.fingerprint(puzzle) != body.digest:
        raise HTTPException(409, "题目已更新，请重新打开当前版本")
    meta = {"at": time.time(), "by": user["id"]}
    if body.action == "submit" and store.current_quality_status([puzzle]).get(pid, {}).get("review") is not None:
        raise HTTPException(409, "本版本已完成盲测，修改后可再申请")
    if not puzzle_quality.check(puzzle)["passed"]:
        raise HTTPException(400, "请先修复结构检查错误")
    job = (pid, "blind" if body.action == "submit" else body.action)
    if job in QUALITY_JOBS or len(QUALITY_JOBS) >= 2:
        raise HTTPException(409, "已有 AI 验收在运行，请稍后再试")
    QUALITY_JOBS.add(job)
    try:
        column = "ai_review" if body.action == "audit" else "blind_test"
        task = host.audit_puzzle_quality(puzzle) if body.action == "audit" else host.blind_test_puzzle(puzzle)
        value = {**meta, **await asyncio.wait_for(task, timeout=180)}
    except Exception:
        log.exception("puzzle quality job failed puzzle=%s kind=%s", pid, body.action)
        raise HTTPException(502, "AI 验收暂未完成，请稍后重试")
    finally:
        QUALITY_JOBS.discard(job)
    try:
        store.save_quality_result(pid, body.digest, column, value)
        if body.action == "submit":
            if not value.get("solved"):
                raise HTTPException(409, "AI 未能还原真相，请查看试推记录后修订")
            store.save_quality_result(pid, body.digest, "submission", {**meta, "note": body.note.strip()})
    except ValueError as error:
        raise HTTPException(409, str(error))
    return {"result": value}


@app.post("/api/rounds/{round_id}/puzzle-rating")
async def api_puzzle_rating(round_id: str, body: SoupRating, req: Request):
    user = cur_user(req)
    if not store.rate_puzzle(round_id, user["id"], body.rating, body.feedback.strip()):
        raise HTTPException(403, "只有已结算的首次有效参与者可以评价")
    return {"ok": True}


@app.get("/api/puzzles/{pid}")
async def api_get_puzzle(pid: str, req: Request):
    """只有作者和管理员能拿到完整内容（含汤底），用来回填编辑表单。"""
    user = cur_user(req)
    p = store.get_puzzle(pid)
    if not p:
        raise HTTPException(404, "没有这碗汤")
    if p.get("owner_id") != user["id"] and user["role"] != "admin":
        raise HTTPException(403, "只能看自己加的汤")
    if p.get("room_code"):
        _room_access(p["room_code"], user)
    _check_editor_age(req, p)
    store.record_puzzle_reveals(pid, [user["id"]], "editor")
    full = puzzles.public_card(p, unlocked=True)
    full.update(
        {
            "truth": p.get("truth") or "",
            "core": p.get("core") or "",
            "facts": p.get("facts") or [],
            "forbidden": p.get("forbidden") or [],
            "openers": p.get("openers") or [],
            "keystones": sorted(puzzles.completion_keys(p)) if p["source"] == "builtin" else p.get("keystones") or [],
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
    if p["source"] == "builtin" and user["role"] != "admin":
        raise HTTPException(403, "只有管理员可以管理内置汤")
    if p.get("owner_id") != user["id"] and user["role"] != "admin":
        raise HTTPException(403, "只能改自己加的汤")
    if p.get("room_code") and p["owner_id"] != user["id"]:
        _room_access(p["room_code"], user)


@app.put("/api/puzzles/{pid}/cover")
@app.delete("/api/puzzles/{pid}/cover")
async def api_puzzle_cover(pid: str, req: Request):
    user = cur_user(req)
    puzzle = store.get_puzzle(pid)
    _assert_can_edit(puzzle, user)
    if puzzle["source"] != "custom":
        raise HTTPException(400, "只能为自定义汤上传封面")
    image = await _read_picture(req, size=(640, 420)) if req.method == "PUT" else None
    key = store.save_puzzle_cover(pid, image)
    await _room_puzzles_changed(puzzle.get("room_code"))
    return {"cover_url": f"/api/puzzle-covers/{pid}/{key}" if key else None}


@app.get("/api/puzzle-covers/{pid}/{key}")
def api_puzzle_cover_image(pid: str, key: str, req: Request):
    if len(pid) > 40 or len(key) != 48 or any(char not in "0123456789abcdef" for char in key):
        raise HTTPException(404)
    puzzle = store.get_puzzle(pid)
    if not puzzle or puzzles.adult(puzzle) or puzzle["cover_key"] != key or puzzle["status"] == "hidden":
        raise HTTPException(404)
    if not store.is_published(puzzle):
        token = bearer(req)
        guest = guest_session(token)
        user = guest.user() if guest else auth.current(token)
        room = None
        if user and (code := puzzle.get("room_code")):
            if guest:
                if guest.code != code or USER_ROOM.get(guest.uid) != code:
                    raise HTTPException(404)
                room = store.get_room(code)
                if not room or room["status"] != "active" or not room["guest_invite"]:
                    raise HTTPException(404)
            else:
                room = _room_access(code, user)
        if not user or not store.can_use_puzzle(puzzle, user, room):
            raise HTTPException(404)
    image = store.puzzle_cover_image(pid, key)
    if image is None:
        raise HTTPException(404)
    return Response(image, media_type="image/webp", headers={
        "Cache-Control": "private, no-cache", "X-Content-Type-Options": "nosniff",
    })


@app.put("/api/puzzles/{pid}")
async def api_update_puzzle(pid: str, body: CustomPuzzle, req: Request):
    """改自己加的汤。汤面/汤底/所有参数都能改，owner 和可见性不变。"""
    user = cur_user(req)
    p = store.get_puzzle(pid)
    _assert_can_edit(p, user)
    expected = req.headers.get("if-match")

    surface = (body.surface or "").strip()
    truth = (body.truth or "").strip()
    if len(surface) < 10 or len(truth) < 10:
        raise HTTPException(400, "汤面和汤底各自至少写 10 个字")
    if len(truth) > 4000:
        raise HTTPException(400, "汤底太长了")

    builtin = p["source"] == "builtin"
    if builtin and body.series is not None and body.series not in puzzles.BUILTIN_SERIES:
        raise HTTPException(400, "请选择内置汤分类")
    if builtin:
        facts = body.facts or []
        keys = body.keystones or []
        ids = {fact.get("id") for fact in facts if isinstance(fact.get("id"), str)
               and isinstance(fact.get("text"), str) and fact["text"].strip()}
        limit = 3 if body.difficulty == "深" else 2
        if len(ids) != len(facts) or not 1 <= len(set(keys)) == len(keys) <= limit or not set(keys) <= ids:
            raise HTTPException(400, f"事实需有不同编号，并选择 1–{limit} 个已列出的必解点")
    warnings = (p.get("warnings") or []) if builtin else await _screen(body)
    if builtin and (body.adult or puzzles.adult(p)) and (body.series or p.get("series")) == "新手教程":
        raise HTTPException(400, "强烈内容不能设为新手教程")
    if builtin and body.adult and "18+" not in warnings:
        warnings = ["18+", *warnings]
    if p.get("room_code"):
        row = store.get_room(p["room_code"])
        if not row or row["status"] != "active":
            raise HTTPException(409, "房间不可用")
    try:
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
                "series": body.series if builtin else None,
                "warnings": warnings,
                **({"status": "private"} if "复核未完成" in warnings and p["status"] != "hidden" else {}),
                **_puzzle_author_notes(body),
            },
            user["id"], expected=expected,
        )
    except ValueError as error:
        raise HTTPException(409, str(error))
    if not updated:
        raise HTTPException(404, "没有这碗汤")
    store.record_puzzle_reveals(pid, [user["id"]], "editor")
    card = puzzles.public_card(updated)
    card["mine"] = updated["owner_id"] == user["id"]
    card["source"] = updated["source"]
    card["status"] = updated.get("status")
    await _builtin_puzzles_changed()
    return {"ok": True, "puzzle": card, "message": "复核未通过，仅存草稿" if "复核未完成" in (warnings or []) else "已保存修改"}


@app.post("/api/puzzles/{pid}/visibility")
async def api_puzzle_visibility(pid: str, body: Visibility, req: Request):
    """在仅作者与本房间可选之间切换。"""
    user = cur_user(req)
    p = store.get_puzzle(pid)
    _assert_can_edit(p, user)
    if p["status"] == "hidden":
        raise HTTPException(409, "该题已经下架")
    if not p["room_code"]:
        raise HTTPException(400, "旧汤只对作者可见，请在房间里提交新汤")
    if "复核未完成" in (p["warnings"] or []):
        raise HTTPException(409, "修改后重新复核才能开放")
    status = "active" if body.public else "private"
    store.set_puzzle_status(pid, status, user["id"])
    await _room_puzzles_changed(p["room_code"])
    return {
        "ok": True,
        "status": status,
        "message": "已设为房内可见"
        if body.public
        else "已收回为作者可见",
    }


# ---------------- 账号 ----------------

@app.post("/api/register")
async def api_register(body: Credentials):
    if not config.ALLOW_REGISTER:
        raise HTTPException(403, "本站暂时关闭了注册")
    try:
        user = auth.register(body.username, body.password)
    except store.UsernameTakenError as e:
        raise HTTPException(409, str(e)) from None
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    return {"ok": True, "user": user, "message": "注册成功，可以直接登录。"}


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
    token = bearer(req)
    auth.logout(token, user["id"])
    await night.disconnect(user["id"], token)
    await close_web_presence(user["id"], token=token)
    return {"ok": True}


@app.get("/api/friends")
async def api_friends(req: Request):
    uid = cur_user(req)["id"]
    result = {"friends": [], "incoming": [], "outgoing": []}
    for row in store.list_friendships(uid):
        entry = {"id": row["id"], "username": row["username"]}
        if row["accepted"]:
            entry["online"] = bool(WEB_PRESENCE.get(row["id"]))
            result["friends"].append(entry)
        else:
            section = "outgoing" if row["requester_id"] == uid else "incoming"
            result[section].append(entry)
    return result


@app.post("/api/friends", status_code=201)
async def api_request_friend(body: FriendRequest, req: Request):
    uid = cur_user(req)["id"]
    other = store.get_user_by_name(body.username)
    if not other or other["status"] != "active":
        raise HTTPException(404, "没有找到可添加的账号")
    if other["id"] == uid:
        raise HTTPException(400, "不能添加自己")
    if not store.request_friend(uid, other["id"]):
        raise HTTPException(409, "已是好友或已有待处理的申请")
    return {"ok": True}


@app.post("/api/friends/{uid}/accept")
async def api_accept_friend(uid: int, req: Request):
    actor = cur_user(req)["id"]
    if not store.accept_friend(actor, uid):
        raise HTTPException(404, "没有找到可接受的好友申请")
    return {"ok": True}


@app.delete("/api/friends/{uid}")
async def api_remove_friend(uid: int, req: Request):
    actor = cur_user(req)["id"]
    if not store.remove_friend(actor, uid):
        raise HTTPException(404, "好友关系或申请已不存在")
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
    """本人探索记录、历史战绩和模型画像。"""
    user = cur_user(req)
    p = store.player_profile(user["id"])
    if not p:
        raise HTTPException(404, "没有这个账号")
    p["exploration"] = store.exploration_profile(user["id"])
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
    user = cur_user(req)
    return {**user, "avatar_url": store.avatar_url(user["id"])}


async def _read_picture(req: Request, *, size: tuple[int, int]) -> bytes:
    raw = bytearray()
    async for chunk in req.stream():
        if len(raw) + len(chunk) > avatars.MAX_UPLOAD:
            raise HTTPException(413, "上传图片不能超过 1 MB")
        raw.extend(chunk)
    try:
        return await asyncio.to_thread(avatars.normalize, bytes(raw), size=size)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None


@app.put("/api/me/avatar")
async def api_upload_avatar(req: Request):
    uid = cur_user(req)["id"]
    image = await _read_picture(req, size=avatars.SIZE)
    url = store.save_avatar(uid, image)
    code = USER_ROOM.get(uid)
    room = registry.get(code) if code else None
    pid = f"u{uid}"
    if room and pid in room.players:
        room.players[pid].avatar_url = url
        await broadcast(room)
    return {"avatar_url": url}


@app.get("/api/avatars/{user_id}/{version}")
def api_avatar_image(user_id: int, version: str):
    if user_id <= 0 or len(version) != 64 or any(char not in "0123456789abcdef" for char in version):
        raise HTTPException(404)
    image = store.avatar_image(user_id, version)
    if image is None:
        raise HTTPException(404)
    return Response(image, media_type="image/webp", headers={
        "Cache-Control": "public, max-age=86400, immutable", "X-Content-Type-Options": "nosniff",
    })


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

def _manages_room(row: dict, viewer: dict) -> bool:
    return row["host_id"] == viewer["id"]


def _room_access(code: str, user: dict, *, manage: bool = False) -> dict:
    row = store.get_room(code.strip().lower())
    if row and row["status"] == "active":
        if _manages_room(row, user) or (not manage and user["role"] == "admin"):
            return row
        uid = user["id"]
        ws = USER_WS.get(uid)
        if not manage and row["status"] == "active" and ws is not None and (
            USER_ROOM.get(uid) == row["code"] and CONN.get(row["code"], {}).get(f"u{uid}") is ws
        ):
            return row
    raise HTTPException(404, "找不到可访问的房间")


async def _room_puzzles_changed(code: str | None) -> None:
    if code and (live := registry.get(code)):
        await broadcast(live, puzzles_changed=True)


async def _builtin_puzzles_changed() -> None:
    for live in list(registry.rooms.values()):
        await broadcast(live, puzzles_changed=True)


def _room_public(row, viewer: dict) -> dict:
    live = registry.get(row["code"])
    return {
        "code": row["code"],
        "name": row["name"],
        "host": row["host_name"],
        "status": row["status"],
        "mode": row["mode"],
        "has_password": bool(row["pass_hash"]),
        "guests_allowed": bool(row["guest_invite"]),
        "mine": row["host_id"] == viewer["id"],
        "can_manage": row["status"] == "active" and _manages_room(row, viewer),
        "online": sum(player.online for player in live.players.values()) if live else 0,
    }


@app.get("/api/rooms")
async def api_rooms(req: Request):
    user = cur_user(req)
    rows = store.list_rooms(host_id=None if user["role"] == "admin" else user["id"])
    out = [_room_public(row, user) for row in rows if row["status"] != "closed"]
    out.sort(key=lambda r: (r["status"] != "active", -int(r["online"])))
    return {"rooms": out}


def _mechanism_author_room(code: str, req: Request) -> tuple[dict, dict]:
    user = cur_user(req)
    row = _room_access(code, user, manage=True)
    if row["mode"] != "mechanism":
        raise HTTPException(404, "请在机制汤房创作")
    return row, user


@app.post("/api/rooms/{code}/mechanisms/draft")
async def api_mechanism_draft(code: str, body: MechanismDraft, req: Request):
    room, user = _mechanism_author_room(code, req)
    idea = body.idea.strip()
    if len(idea) < 5:
        raise HTTPException(400, "请写出至少 5 个字的玩法构想")
    try:
        raw = await host.draft_mechanism(idea, MechanismCase.model_json_schema())
        usage = raw.pop("_usage", None)
        case = MechanismCase.model_validate(raw)
    except ValidationError as exc:
        error = exc.errors(include_context=False, include_input=False)[0]
        raise HTTPException(422, f"草稿校验未通过，{error['msg']}。请调整构想后重试。") from None
    except Exception:  # noqa: BLE001
        log.warning("mechanism drafting failed for room %s", room["code"])
        raise HTTPException(502, "模型未能完成机制汤草稿，可以手写配置或稍后重试") from None
    if usage:
        store.log_usage(user["id"], user["username"], room["code"], "mechanism_draft", "机制汤草稿", case.title, **usage)
    return {"case": case.model_dump(exclude_defaults=True, exclude_none=True)}


@app.put("/api/rooms/{code}/mechanisms")
async def api_save_mechanisms(code: str, body: MechanismImport, req: Request):
    room, _ = _mechanism_author_room(code, req)
    ids = {case.id for case in body.cases}
    if len(ids) != len(body.cases) or ids.intersection(BUILTIN_CASES):
        raise HTTPException(400, "编号不能重复，也不能使用内置机制汤编号")
    try:
        store.save_mechanism_cases(room["code"], [case.model_dump() for case in body.cases])
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    if isinstance(live := registry.get(room["code"]), MechanismRoom):
        await broadcast(live)
    return {"saved": len(ids)}


@app.get("/api/rooms/{code}/mechanisms")
async def api_mechanism_drafts(code: str, req: Request):
    room, _ = _mechanism_author_room(code, req)
    return {"cases": store.mechanism_case_cards(room["code"])}


@app.get("/api/rooms/{code}/mechanisms/{case_id}")
async def api_mechanism_draft_detail(code: str, case_id: str, req: Request):
    room, _ = _mechanism_author_room(code, req)
    definition = store.get_mechanism_case(room["code"], case_id)
    if definition is None:
        raise HTTPException(404, "没有找到本房的自定义机制汤")
    return {"case": MechanismCase.model_validate(definition).model_dump(exclude_defaults=True, exclude_none=True)}


@app.post("/api/rooms")
async def api_create_room(body: CreateRoom, req: Request):
    user = cur_user(req)
    status = "active"
    try:
        room = store.create_room(
            body.name, user["id"], body.password, status, limited=user["role"] != "admin", mode=body.mode,
        )
    except store.RoomLimitError as e:
        raise HTTPException(409, str(e)) from None
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    msg = "房间已创建"
    return {"room": room, "message": msg}


@app.patch("/api/rooms/{code}")
async def api_update_room(code: str, body: NewRoom, req: Request):
    user = cur_user(req)
    room = _room_access(code, user, manage=True)
    try:
        store.update_room(room["code"], user["id"], name=body.name, password=body.password)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    if body.password is not None:
        await revoke_room_guests(room["code"], "房间口令已变更，请重新加入")
    return {"room": _room_public(store.get_room(room["code"]), user), "message": "房间设置已保存"}


def guest_session(token: str | None) -> GuestSession | None:
    guest = GUESTS.get(token or "")
    if guest and guest.deadline > time.monotonic():
        return guest
    return None


def arm_guest(guest: GuestSession, deadline: float) -> None:
    if guest.timer:
        guest.timer.cancel()
    guest.deadline = min(deadline, guest.expires_at)

    async def expire_if_due() -> None:
        if GUESTS.get(guest.token) is not guest or guest.timer is not timer:
            return
        if guest.deadline > time.monotonic():
            arm_guest(guest, guest.deadline)
        else:
            await revoke_guest(guest, "访客会话已结束，请重新打开邀请链接")

    def expire() -> None:
        task = asyncio.create_task(expire_if_due())
        GUEST_TASKS.add(task)
        task.add_done_callback(GUEST_TASKS.discard)

    timer = asyncio.get_running_loop().call_later(max(0, guest.deadline - time.monotonic()), expire)
    guest.timer = timer


def forget_guest(guest: GuestSession) -> None:
    GUESTS.pop(guest.token, None)
    if guest.timer:
        guest.timer.cancel()


async def revoke_guest(guest: GuestSession, reason: str) -> None:
    if GUESTS.get(guest.token) is not guest:
        return
    forget_guest(guest)
    pid = f"u{guest.uid}"
    ws = USER_WS.pop(guest.uid, None)
    USER_ROOM.pop(guest.uid, None)
    if guest.code in CONN:
        CONN[guest.code].pop(pid, None)
    room = registry.get(guest.code)
    if room and pid in room.players:
        room.leave(pid, hard=True)
    if ws:
        try:
            await ws.send_json({"type": "kicked", "message": reason})
            await ws.close(code=4003)
        except Exception:  # 连接可能已断开
            pass
    if room:
        await broadcast(room)
        registry.drop_if_empty(room.id)


async def revoke_room_guests(code: str, reason: str) -> None:
    for guest in tuple(GUESTS.values()):
        if guest.code == code:
            await revoke_guest(guest, reason)


def invited_room(code: str, invite: str) -> dict:
    row = store.get_room(code.strip().lower())
    if not row or row["status"] != "active" or not row["guest_invite"] or not invite.isascii() or not hmac.compare_digest(
        row["guest_invite"], invite
    ):
        raise HTTPException(404, "访客邀请已失效，请向房主索取新链接或使用正式账号")
    return row


@app.post("/api/invites/{code}/preview")
async def api_invite_preview(code: str, body: GuestInvite):
    row = invited_room(code, body.invite)
    return {"name": row["name"], "has_password": bool(row["pass_hash"])}


@app.post("/api/invites/{code}/join")
async def api_invite_join(code: str, body: GuestJoin, req: Request):
    row = invited_room(code, body.invite)
    code = row["code"]
    nickname = body.nickname.strip()
    if not nickname or not nickname.isprintable():
        raise HTTPException(400, "请输入 1–12 字的临时昵称")
    guests = [guest for guest in GUESTS.values() if guest.code == code]
    live = registry.get(code)
    seats = live.players if live else {}
    limit = 5 if row["mode"] == "mechanism" else MAX_PLAYERS
    reserved = sum(f"u{guest.uid}" not in seats for guest in guests)
    if len(seats) + reserved >= limit:
        raise HTTPException(409, "房间当前没有空座")
    if any(guest.name.casefold() == nickname.casefold() for guest in guests) or any(
        player.name.casefold() == nickname.casefold() for player in seats.values()
    ):
        raise HTTPException(409, "房里已有这个昵称，请换一个")
    try:
        auth.verify_guest_password(row, body.password, req.client.host if req.client else "")
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    uid = -secrets.randbelow(2_000_000_000) - 1
    while any(guest.uid == uid for guest in GUESTS.values()) or f"u{uid}" in seats or (
        live and f"u{uid}" in live.departed
    ):
        uid = -secrets.randbelow(2_000_000_000) - 1
    token = "guest_" + secrets.token_urlsafe(32)
    now = time.monotonic()
    guest = GuestSession(token, uid, code, nickname, now + GUEST_LIFETIME, _room_resume_proof(row, token))
    GUESTS[token] = guest
    arm_guest(guest, now + GUEST_JOIN_TIMEOUT)
    return {"token": token}


@app.get("/api/rooms/{code}/guest-invite")
async def api_guest_invite(code: str, req: Request):
    row = _room_access(code, cur_user(req), manage=True)
    return {"invite": row["guest_invite"] if row["status"] == "active" else None}


@app.put("/api/rooms/{code}/guest-invite")
async def api_guest_settings(code: str, body: GuestSettings, req: Request):
    user = cur_user(req)
    row = _room_access(code, user, manage=True)
    if row["status"] != "active":
        raise HTTPException(409, "房间不可用")
    invite = (row["guest_invite"] or secrets.token_urlsafe(24)) if body.enabled else None
    store.set_guest_invite(row["code"], user["id"], invite)
    if not body.enabled:
        await revoke_room_guests(row["code"], "房主已关闭访客加入")
    return {"invite": invite}


async def _detach_room(code: str) -> None:
    await revoke_room_guests(code, "这个房间已关闭")
    if live := registry.rooms.pop(code, None):
        live.vote = None
        live.consent = None
        if live.host_id is not None:
            live.end_round(live.host_id)
    for pid, ws in CONN.pop(code, {}).items():
        uid = int(pid[1:])
        if USER_WS.get(uid) is ws:
            USER_WS.pop(uid, None)
        if USER_ROOM.get(uid) == code:
            USER_ROOM.pop(uid, None)
        try:
            await ws.send_json({"type": "kicked", "message": "这个房间已关闭"})
            await ws.close(code=4003)
        except Exception:  # 连接可能已由玩家关闭
            pass


async def _close_room(code: str, actor_id: int) -> None:
    if not store.set_room_status(code, "closed", actor_id):
        raise HTTPException(404, "房间不存在或已关闭")
    await _detach_room(code)


@app.post("/api/rooms/{code}/close")
async def api_close_room(code: str, req: Request):
    user = cur_user(req)
    room = _room_access(code, user, manage=True)
    await _close_room(room["code"], user["id"])
    return {"message": "房间已关闭"}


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
        "online": bool(WEB_PRESENCE.get(row["id"])),
        "room": USER_ROOM.get(row["id"]),
        "calls": u.get("calls", 0),
        "tokens": u.get("tokens", 0),
        "last_at": u.get("last_at"),
    }


@app.get("/api/admin/overview")
async def admin_overview(req: Request):
    admin = admin_user(req)
    rows = store.list_users()
    rooms = store.list_rooms()
    usage = store.usage_summary()
    return {
        "users": [_user_row(r, usage.get(int(r["id"]))) for r in rows],
        "settings": {"hint_cost": store.get_hint_cost()},
        "total_tokens": sum(u["tokens"] for u in usage.values()),
        "total_calls": sum(u["calls"] for u in usage.values()),
        "rooms": [_room_public(r, admin) for r in rooms],
        "audit": [
            {"at": a["at"], "who": a["username"] or "-", "action": a["action"], "detail": a["detail"]}
            for a in store.recent_audit(30)
        ],
    }


@app.put("/api/admin/settings")
async def update_game_settings(body: GameSettings, req: Request):
    admin = admin_user(req)
    store.set_hint_cost(body.hint_cost, admin["id"])
    await asyncio.gather(*(broadcast(room) for room in tuple(registry.rooms.values())
                           if room.id in CONN and not isinstance(room, MechanismRoom)))
    return {"hint_cost": body.hint_cost}


@app.post("/api/feedback", status_code=201)
async def api_create_feedback(body: PlayerFeedback, req: Request):
    user = cur_user(req)
    topic = body.topic.strip()
    message = body.message.strip()
    if body.category not in ("题目", "AI 主持", "联机", "功能建议", "其他"):
        raise HTTPException(400, "请选择反馈类别")
    if len(topic) > 80:
        raise HTTPException(400, "涉及的题目或功能最多 80 字")
    if not 1 <= len(message) <= 2000:
        raise HTTPException(400, "反馈内容需填写 1–2000 字")
    store.create_feedback(user, body.category, topic, message)
    return {"ok": True}


@app.get("/api/admin/feedback")
async def api_list_feedback(req: Request, before: int | None = Query(default=None, ge=1, le=2_147_483_647)):
    admin_user(req)
    page_size = 30
    rows = store.list_feedback(before, page_size + 1)
    next_before = rows[page_size - 1]["id"] if len(rows) > page_size else None
    return {"rows": rows[:page_size], "next_before": next_before}


async def kick_user(uid: int, reason: str) -> None:
    await night.disconnect(uid)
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


@app.delete("/api/admin/user/{uid}")
async def admin_delete_user(uid: int, req: Request):
    adm = admin_user(req)
    if uid == adm["id"]:
        raise HTTPException(400, "不能删除自己")
    row = store.get_user(uid)
    if not row:
        raise HTTPException(404, "没有这个账号")
    name = row["username"]
    owned = store.list_rooms(host_id=uid)
    await kick_user(uid, "账号已被管理员删除")
    store.drop_sessions_for_user(uid)
    await close_web_presence(uid)
    for room in owned:
        await _detach_room(room["code"])
    store.delete_user(uid)
    store.audit(adm["id"], "user_delete", f"#{uid}")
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
    if uid == adm["id"] and action == "ban":
        raise HTTPException(400, "不能对自己操作")

    if action == "ban":
        if not store.set_user_status(uid, "banned", adm["id"], expected="active"):
            raise HTTPException(409, "仅能封禁已启用的账号")
        store.drop_sessions_for_user(uid)
        await close_web_presence(uid)
        await kick_user(uid, "账号已被封禁")
    elif action == "unban":
        if not store.set_user_status(uid, "active", adm["id"], expected="banned"):
            raise HTTPException(409, "该账号尚未封禁或不存在")
    else:
        raise HTTPException(400, "未知操作")
    return {"ok": True}


@app.post("/api/admin/room/{code}/{action}")
async def admin_room_action(code: str, action: str, req: Request):
    adm = admin_user(req)
    if action == "close":
        _room_access(code, adm, manage=True)
        await _close_room(code, adm["id"])
    elif action in ("ban", "unban"):
        if not store.set_room_status(code, "banned" if action == "ban" else "active", adm["id"]):
            raise HTTPException(409, "房间状态已变更")
        if action == "ban":
            await _detach_room(code)
    elif action == "delete":
        if not store.get_room(code):
            raise HTTPException(404, "房间不存在")
        store.set_room_status(code, "banned", adm["id"])
        await _detach_room(code)
        store.erase_room(code)
        store.audit(adm["id"], "room_delete", code)
    else:
        raise HTTPException(400, "未知操作")
    return {"ok": True}


# ---------------- WebSocket ----------------

async def _judge_round_awards(room: Room, result: RoundAwards) -> None:
    try:
        nominations = await host.judge_awards(result.events)
        awards = validate_awards(result.events, nominations)
        store.save_round_awards(result.round_id, result.title, [award for award in awards if award["user_id"] > 0])
        result.awards = [{key: value for key, value in award.items() if key != "user_id"} for award in awards]
        result.status = "complete"
    except Exception:  # noqa: BLE001
        log.exception("round awards failed room=%s round=%s", room.id, result.round_id)
        result.status = "unavailable"
    finally:
        result.events.clear()
    previous = room.previous_round
    if registry.get(room.id) is room and (room.round_awards is result or (previous and previous.awards is result)):
        await broadcast(room)


async def _judge_answer_fit(
    room: Room, player: Player, round_id: str, puzzle: dict, fit: AnswerFit, text: str,
) -> None:
    def is_current() -> bool:
        context = room.answer_fit_context(player.id, round_id)
        return registry.get(room.id) is room and context is not None and context[1].fit is fit

    if registry.get(room.id) is not room:
        return
    try:
        result = await host.judge_answer_fit(puzzle, text)
    except Exception:
        log.warning("answer fit unavailable room=%s round=%s", room.id, round_id)
        fit.status = "unavailable"
    else:
        fit.percent, fit.status = result["percent"], "complete"
        fit.criteria = result.get("criteria", [])
        usage = result.get("_usage", {})
        try:
            store.log_usage(player.user_id, player.name, room.id, "answer_fit", "（提交答案已隐藏）",
                            "已完成", usage.get("ptok", 0), usage.get("ctok", 0))
        except Exception:
            log.warning("answer fit usage unavailable room=%s round=%s", room.id, round_id)
    if is_current():
        await broadcast(room, only=player.id)


async def broadcast(
    room: Room, *, puzzles_changed: bool = False, only: str | None = None,
    practice_origin: WebSocket | None = None, prank_action: dict | None = None,
) -> None:
    # 并行回答可能同时完成，同一房间的状态按发送顺序取快照。
    async with room.broadcast_lock:
        connections = CONN.get(room.id, {})
        if practice_origin is not None and connections.get(only) is not practice_origin:
            return
        previous_awards = room.previous_round.awards if room.previous_round else None
        for result in (room.round_awards, previous_awards):
            if result is not None and result.status == "queued":
                result.status = "pending"
                task = asyncio.create_task(_judge_round_awards(room, result))
                AWARD_TASKS.add(task)
                task.add_done_callback(AWARD_TASKS.discard)
        if room.consent and not _same_seats(room):
            _cancel_proposal(room)
            only = None
        state = room.snapshot()
        if room.scene and room.scene.ward:
            state["scene"]["ward"] = room.scene.ward.public(room.scene.objects, room.visual)
        visual = room.visual.copy()
        recipients = [
            (pid, ws, room.private_state(pid))
            for pid, ws in connections.items() if pid in room.players and (only is None or pid == only)
        ]
        for pid, ws, private in recipients:
            if connections.get(pid) is not ws:
                continue
            try:
                view = state.copy()
                if proposal := room.consent:
                    view["consent"] = {**proposal["prompt"], "answered": pid in proposal["yes"]}
                if state.get("card") and state["card"].get("adult") and pid not in visual and view.get("scene"):
                    view["findings"] = view.pop("scene")["found"]
                await ws.send_json({"type": "state", "state": view, "private": private, "puzzles_changed": puzzles_changed})
                if prank_action is not None and prank_action["round_id"] == state["round_id"]:
                    await ws.send_json(prank_action)
            except Exception:  # noqa: BLE001
                if connections.get(pid) is ws:
                    connections.pop(pid, None)
                    uid = int(pid[1:])
                    if USER_ROOM.get(uid) == room.id:
                        USER_ROOM.pop(uid, None)
                    room.leave(pid, hard=False)


async def _generate_banter(
    room: Room, state: banter.BanterRound, actor: Player, persona: str, puzzle: dict, context: dict,
) -> None:
    usage, status = {}, "失败"
    try:
        if registry.get(room.id) is not room or room.banter_round is not state or room.phase != "playing" or room.pending_questions:
            return
        reply = await host.generate_banter(persona, context)
        usage = reply.get("_usage") or {}
        status = "静默"
        if registry.get(room.id) is room and room.banter_round is state and room.phase == "playing" and not room.pending_questions:
            text = banter.clean_reply(reply.get("say"), puzzle)
            if text and not any(item["kind"] == "banter" and item["text"] == text for item in room.history):
                room._push("banter", text, name=banter.PERSONAS[persona][0], persona=persona, created_at=time.time())
                status = "已发布"
                await broadcast(room)
    except Exception:
        log.warning("banter failed room=%s", room.id)
    finally:
        state.pending = False
    try:
        store.log_usage(actor.user_id, actor.name, room.id, "banter", "（自动插话）", status,
                        usage.get("ptok", 0), usage.get("ctok", 0))
    except Exception:
        log.exception("banter usage failed room=%s", room.id)


def _maybe_banter(room: Room) -> None:
    state = room.banter_round
    actor = room.players.get(room.host_id)
    if (not state or not actor or not room.puzzle or room.phase != "playing" or room.pending_questions
            or len(BANTER_TASKS) >= 2 or state.turns < banter.MIN_TURNS or not config.get_api_key()):
        return
    if not state.reserve(time.monotonic(), random.random):
        return
    persona = room.frozen["persona"]
    puzzle = room.puzzle
    task = asyncio.create_task(_generate_banter(room, state, actor, persona, puzzle, banter.public_context(puzzle, room.history)))
    BANTER_TASKS.add(task)
    task.add_done_callback(BANTER_TASKS.discard)


async def _answer_question(room: Room, question: Question, round_id: str, origin: WebSocket) -> None:
    published = None
    try:
        published = await room.answer_question(question)
    except Exception:  # noqa: BLE001
        log.exception("question processing failed (room=%s)", room.id)
        if room.round_id == round_id and room.phase == "playing" and not question.player.finished:
            question.player.ask_error = "这一问处理失败，请稍后再试。"
            if question.progress.status == "pending":
                question.progress.status = "failed"
    if room.round_id != round_id:
        return
    if room.practice:
        await broadcast(room, only=question.player.id, practice_origin=origin)
    elif registry.get(room.id) is room:
        await broadcast(room)
        if published and room.round_id == round_id:
            _maybe_banter(room)


async def _answer_mechanism_turn(room: MechanismRoom, turn: HostTurn) -> None:
    await room.answer_turn(turn)
    if registry.get(room.id) is room and room.round_id == turn.round_id:
        await broadcast(room)


async def _mechanism_action(room: MechanismRoom, pid: str, kind: str, msg: dict) -> None:
    if msg.get("round_id") != room.round_id:
        raise ValueError("对局已更新，请在当前场景操作")
    if kind == "mechanism_start":
        room.begin_scene(pid, str(msg.get("case_id") or ""))
    elif kind == "mechanism_role":
        role = msg.get("role")
        if role is not None and not isinstance(role, str):
            raise ValueError("请选择场景中的身份凭证")
        room.move_role(pid, role)
    elif kind == "mechanism_inspect":
        room.inspect(pid, str(msg.get("target") or ""))
    elif kind == "mechanism_share":
        room.share_evidence(pid, str(msg.get("target") or ""))
    elif kind == "mechanism_timeline":
        order = msg.get("order")
        if not isinstance(order, list) or len(order) > 8 or not all(isinstance(key, str) for key in order):
            raise ValueError("请提交这一局的事件顺序")
        room.submit_timeline(pid, order)
    elif kind == "mechanism_talk":
        room.discuss(pid, str(msg.get("text") or ""), msg.get("reply_to"), msg.get("surface_quote"))
    elif kind == "mechanism_follow":
        room.follow_clue(pid, msg.get("seq"), msg.get("follow"), only_answer=False)
    elif kind in ("mechanism_ask", "mechanism_submit"):
        turn = room.begin_turn(pid, str(msg.get("text") or ""), submit=kind == "mechanism_submit",
                               reply_to=msg.get("reply_to"), surface_quote=msg.get("surface_quote"),
                               retry_id=msg.get("retry_id"))
        if turn is not None:
            task = asyncio.create_task(_answer_mechanism_turn(room, turn))
            ASK_TASKS.add(task)
            task.add_done_callback(ASK_TASKS.discard)
    elif kind == "mechanism_abandon":
        room.abandon_scene(pid)
    elif kind == "mechanism_reset":
        room.reset_scene(pid)
    else:
        raise ValueError("请使用机制房的场景操作")
    await broadcast(room)


async def relay_ward_pose(room: Room, pid, msg):
    # 只投递给本局现场玩家，移动不触发全房快照，也不推进证据版本。
    if (room.phase != "playing" or not room.scene or not room.scene.ward or pid not in room.visual
            or room.round_id != msg.get("round_id") or room.players[pid].finished or room.players[pid].watching):
        return
    change = room.scene.ward.move(pid, msg, room.scene.objects)
    if not change:
        return
    event = {"type": "ward_pose", "round_id": room.round_id, "pid": pid, **change}
    for other, socket in list(CONN.get(room.id, {}).items()):
        if other not in room.visual or (other == pid) != ("correction" in change):
            continue
        try:
            await socket.send_json(event)
        except (WebSocketDisconnect, RuntimeError, OSError):
            continue


@app.get("/api/scenes/{round_id}")
def scene_art(round_id: str, req: Request):
    token = bearer(req)
    guest = guest_session(token)
    user = guest.user() if guest else cur_user(req)
    uid = user["id"]
    room = registry.get(USER_ROOM.get(uid, ""))
    if (not room or room.round_id != round_id or not room.scene or room.phase != "playing"
            or room.scene.ward or f"u{uid}" not in room.visual or not puzzles.adult(room.puzzle)):
        raise HTTPException(404, "没有可查看的现场")
    path = BASE / "server" / "scenes" / (room.scene.puzzle_id + ".png")
    return Response(path.read_bytes(), media_type="image/png", headers={"Cache-Control": "private, no-store"})


CONSENT_SECONDS = 60


def _same_seats(room):
    return (set(room.players) == room.consent["seats"] and all(p.online for p in room.players.values())
            and room.is_host(room.consent["host"]))


def _cancel_proposal(room):
    room.consent = None
    if room.phase == "revealed" and room.host_id:
        room.end_round(room.host_id)
    room.notice = "本次未达成一致，请重新选汤。"


async def _expire_proposal(room, proposal):
    await asyncio.sleep(CONSENT_SECONDS)
    if room.consent is proposal:
        _cancel_proposal(room)
        await broadcast(room)


def _open_soup(room, pid, puzzle):
    if room.consent:
        raise ValueError("正在等待确认")
    if not puzzles.adult(puzzle):
        return room.start(pid, puzzle["id"])
    if not room.is_host(pid) or room.phase not in ("lobby", "revealed") or room.vote:
        raise ValueError("请由房主在选汤时提议")
    card = puzzles.public_card(puzzle)
    proposal = room.consent = dict(host=pid, puzzle=puzzle["id"], digest=puzzle_quality.fingerprint(puzzle),
        seats=set(room.players), yes=set(), visual=set(), prompt={"id": secrets.token_hex(12),
        "tags": card["tags"], "has_scene": card["has_scene"], "title": card["title"]})
    timer = asyncio.create_task(_expire_proposal(room, proposal))
    VOTE_TASKS.add(timer)
    timer.add_done_callback(VOTE_TASKS.discard)


def _adult_reply(room, pid, msg):
    vote = room.consent
    if not vote or msg.get("id") != vote["prompt"]["id"] or pid not in vote["seats"]:
        raise ValueError("确认已过期")
    if msg.get("adult") is not True or not _same_seats(room):
        return _cancel_proposal(room)
    if pid in vote["yes"]:
        return
    vote["yes"].add(pid)
    if msg.get("visual") is True and vote["prompt"]["has_scene"]:
        vote["visual"].add(pid)
    if vote["yes"] == vote["seats"]:
        p = store.get_puzzle(vote["puzzle"])
        if (not p or puzzle_quality.fingerprint(p) != vote["digest"] or
                not store.can_use_puzzle(p, store.get_user(room.players[vote["host"]].user_id), store.get_room(room.id))):
            return _cancel_proposal(room)
        room.consent = None
        room.start(vote["host"], vote["puzzle"], consent=vote)


def _votable(puzzle: dict | None, room_code: str) -> bool:
    return bool(puzzle and "复核未完成" not in (puzzle.get("warnings") or []) and puzzle["status"] == "active" and not puzzles.is_tutorial(puzzle) and (
        puzzle["source"] == "builtin" or puzzle["room_code"] == room_code or store.is_published(puzzle)
    ))


def _finish_soup_vote(room: Room, vote: SoupVote) -> bool:
    if room.vote is not vote or room.phase not in ("lobby", "revealed"):
        return False
    room.vote = None
    if isinstance(room, MechanismRoom):
        current_host = room.players.get(room.host_id)
        for case_id in vote.winners():
            if current_host and current_host.online:
                try:
                    room.begin_scene(current_host.id, case_id, next_round=True)
                except ValueError:
                    continue
                return True
        room.notice = "当前人手不足或场景已变更，可以重新投票。"
        return True
    if room.host_id and any(p.online and not p.guest for p in room.players.values()):
        for pid in vote.winners():
            winner = store.get_puzzle(pid)
            if _votable(winner, room.id):
                _open_soup(room, room.host_id, winner)
                room._push("system", f"《{winner['title']}》投票胜出")
                return True
    room.notice = "本轮没有可开的汤，可以重新发起投票。"
    return True


def _suggest_next(room: Room) -> None:
    if room.next_cards:
        return
    if isinstance(room, MechanismRoom):
        cards = [case for case in room.list_cases() if case["id"] != room.case.id]
        keys = {card["id"]: room.case_history_key(card["id"]) for card in cards}
    else:
        cards = [{"id": p["id"], "title": p["title"], "summary": f"{p['difficulty']}汤 · {p['flavor']} · {p['type']}",
                  "cover_url": puzzles.public_cover(p)}
                 for p in store.list_puzzles() if _votable(p, room.id) and not puzzles.adult(p) and p["id"] != room.puzzle["id"]]
        keys = {card["id"]: card["id"] for card in cards}
    online = [p for p in room.players.values() if p.online]
    seen = store.puzzle_seen_counts([p.user_id for p in online], list(keys.values()))
    for card in cards:
        card["seen"] = seen.get(keys[card["id"]], 0)
    random.shuffle(cards)
    recommended = {p["id"] for p in store.approved_puzzles(recommended_only=True)} if not isinstance(room, MechanismRoom) else set()
    cards.sort(key=lambda card: (card.get("min_players", 0) > len(online), card["seen"], card["id"] not in recommended))
    room.next_cards = cards[:3]


async def _cast_room_vote(room: Room, pid: str, puzzle_id: str, *, next_round: bool = False) -> None:
    if room.consent:
        raise ValueError("正在等待确认")
    vote, created = room.cast_vote(pid, puzzle_id, next_round=next_round)
    if len(vote.ballots) == len(vote.electorate):
        _finish_soup_vote(room, vote)
    elif created:
        timer = asyncio.create_task(_await_soup_vote(room, vote))
        VOTE_TASKS.add(timer)
        timer.add_done_callback(VOTE_TASKS.discard)
    await broadcast(room)


async def _review_event(room: Room, item: dict, pid: str, round_id: str) -> None:
    await room.review_answer(item, pid, round_id)
    if registry.get(room.id) is room and room.round_id == round_id:
        await broadcast(room)


async def _await_soup_vote(room: Room, vote: SoupVote) -> None:
    await asyncio.sleep(max(0, vote.expires_at - time.time()))
    if _finish_soup_vote(room, vote):
        await broadcast(room)


async def _await_prank(room: Room, flight: PrankFlight) -> None:
    while (remaining := flight.deadline - time.monotonic()) > 0:
        await asyncio.sleep(remaining)
    if registry.get(room.id) is not room or room.prank_flights.get(flight.target.id) is not flight:
        return
    action = None
    try:
        hit = room.land_prank(flight)
        if hit:
            action = {
                "type": "prank_action", "round_id": room.round_id, "action": hit["action"],
                "thrower": hit["name"], "target": hit["target_name"], "target_id": hit["target_id"],
            }
            target = flight.thrower if flight.reflected else flight.target
            if target.prank_splats == 1:
                timer = asyncio.create_task(_await_input_unlock(room, target, target.prank_unlock_at, room.round_id))
                PRANK_TASKS.add(timer)
                timer.add_done_callback(PRANK_TASKS.discard)
    except Exception:  # noqa: BLE001
        log.exception("prank landing failed room=%s", room.id)
        room._push("prank", "这次投掷没能结算。")
    await broadcast(room, prank_action=action)


async def _await_table_flip(room: Room, pid: str, flip: TableFlip) -> None:
    while (remaining := flip.until - time.monotonic()) > 0:
        await asyncio.sleep(remaining)
    if registry.get(room.id) is room and room.phase == "playing" and (player := room.players.get(pid)):
        if player.table_flip is flip:
            await broadcast(room, only=pid)


async def _await_input_unlock(room: Room, player: Player, deadline: float, round_id: str) -> None:
    while (remaining := deadline - time.monotonic()) > 0:
        await asyncio.sleep(remaining)
    if registry.get(room.id) is room and room.round_id == round_id and room.expire_prank_input(player, deadline):
        await broadcast(room)


async def close_web_presence(uid: int, *, token: str | None = None) -> None:
    connections = WEB_PRESENCE.get(uid, {})
    sockets = [ws for ws, session in connections.items() if token is None or token == session]
    for ws in sockets:
        connections.pop(ws, None)
    if not connections:
        WEB_PRESENCE.pop(uid, None)
    for ws in sockets:
        try:
            await ws.close(code=4401)
        except (RuntimeError, WebSocketDisconnect):
            pass


@app.websocket("/ws/presence")
async def ws_web_presence(ws: WebSocket, token: str = ""):
    user = auth.current(token)
    if not user:
        await ws.close(code=4401)
        return
    await ws.accept()
    uid = user["id"]
    connections = WEB_PRESENCE[uid]
    connections[ws] = token
    try:
        while True:
            try:
                event = await asyncio.wait_for(ws.receive(), timeout=40)
            except TimeoutError:
                if not auth.current(token):
                    await ws.close(code=4401)
                    break
                continue
            if event["type"] == "websocket.disconnect":
                break
            await ws.close(code=1003)
            break
    finally:
        connections.pop(ws, None)
        if WEB_PRESENCE.get(uid) is connections and not connections:
            WEB_PRESENCE.pop(uid, None)


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket, token: str = ""):
    guest = guest_session(token)
    user = guest.user() if guest else auth.current(token)
    if not user:
        if token.startswith("guest_"):
            await ws.accept()
        await ws.close(code=4401)
        return

    await ws.accept()
    uid = int(user["id"])
    pid = f"u{uid}"
    room: Room | None = None

    # 同一账号重复连接：踢掉旧的，避免一个人占两个座位
    old = USER_WS.get(uid)
    USER_WS[uid] = ws
    if old is not None:
        try:
            await old.close(code=4002, reason="账号在别处打开了")
        except Exception:  # noqa: BLE001
            pass

    await ws.send_json(
        {"type": "hello", "player_id": pid, "name": user["username"], "role": user["role"],
         "avatar_url": store.avatar_url(uid) if not guest else None}
    )

    pending_entry = None

    async def err(msg: str):
        await ws.send_json({"type": "error", "message": msg})

    try:
        while True:
            msg = await ws.receive_json()
            if USER_WS.get(uid) is not ws or (guest and guest_session(token) is not guest):
                break
            kind = msg.get("type")

            accepted_entry = None
            if room is None and kind == "adult_reply":
                entry, pending_entry = pending_entry, None
                if not entry or msg.get("id") != entry["id"] or msg.get("adult") is not True:
                    await err("未加入本局")
                    continue
                accepted_entry = (entry["round"], msg.get("visual") is True)
                msg = entry["message"]
                kind = "enter"

            if kind == "tutorial":
                if guest:
                    await err("访客会话只能进入邀请的房间")
                    continue
                if room is not None:
                    await err("请先离开当前房间")
                    continue
                pz = store.get_puzzle(str(msg.get("puzzle_id") or ""))
                if not pz or pz["status"] != "active" or not puzzles.is_tutorial(pz):
                    await err("这碗教程暂不可用")
                    continue
                room = Room(f"practice-{uid}", practice=True)
                room.join(uid, user["username"]).avatar_url = store.avatar_url(uid)
                room.start(pid, pz["id"])
                CONN[room.id][pid] = ws
                await ws.send_json({"type": "entered", "room": room.id, "name": "新手练习", "practice": True})
                await broadcast(room)
                continue

            if kind == "enter":
                if room is not None:
                    await err("你已经在房间里了")
                    continue
                code = str(msg.get("room") or "").strip().lower()
                pwd = str(msg.get("password") or "")
                row = store.get_room(code)
                if guest and (code != guest.code or not row or row["status"] != "active" or not row["guest_invite"] or
                              guest.password_proof != _room_resume_proof(row, token)):
                    await err("访客会话只能进入邀请的房间，或房间设置已变更")
                    continue
                if not row or row["status"] == "closed":
                    await err("房间码或口令不正确，或房间暂不可加入")
                    continue
                if row["status"] != "active":
                    await err("房间暂不可用" if row["host_id"] == uid else "房间码或口令不正确，或房间暂不可加入")
                    continue
                proof = msg.get("resume")
                expected = _room_resume_proof(row, token)
                authorized = expected and isinstance(proof, str) and proof.isascii() and hmac.compare_digest(expected, proof)
                if not guest and not authorized and not store.check_room_password(row, pwd):
                    await ws.send_json({"type": "error", "code": "room_password", "message": "房间码或口令不正确，或房间暂不可加入"})
                    continue

                room_type = {"guided": GuidedRoom, "mechanism": MechanismRoom}.get(row["mode"], Room)
                room = registry.get_or_create(code, room_type)
                if not isinstance(room, MechanismRoom):
                    room.set_pranks_enabled(bool(row["pranks_enabled"]))
                room.apply_settings(store.room_settings(row))
                if puzzles.adult(room.puzzle) and pid not in room.admitted:
                    if not accepted_entry or accepted_entry[0] != room.round_id:
                        card = puzzles.public_card(room.puzzle)
                        pending_entry = dict(id=secrets.token_hex(12), round=room.round_id, message=msg)
                        room = None
                        await ws.send_json({"type": "adult_join", "proposal": {"id": pending_entry["id"],
                            "late": True, "tags": card["tags"], "has_scene": card["has_scene"],
                            "title": card["title"]}})
                        continue
                    room.admitted.add(pid)
                    if accepted_entry[1] and room.scene:
                        room.visual.add(pid)
                try:
                    player = room.join(uid, user["username"], as_host=(row["host_id"] == uid))
                    player.avatar_url = store.avatar_url(uid) if not guest else None
                except ValueError as e:
                    if accepted_entry:
                        room.admitted.discard(pid)
                        room.visual.discard(pid)
                    room = None
                    await err(str(e))
                    continue
                CONN[code][pid] = ws
                USER_ROOM[uid] = code
                if guest:
                    arm_guest(guest, guest.expires_at)
                # 先告诉进入者"你进来了"，再广播状态，前端才知道该切到游戏视图
                await ws.send_json({"type": "entered", "room": code, "name": row["name"],
                                    "can_author": not guest and _manages_room(row, user), "resume": "" if guest else expected})
                await broadcast(room)
                continue

            if room is None:
                await err("还没进房间")
                continue
            if CONN[room.id].get(pid) is not ws:
                break

            try:
                if guest and (not isinstance(kind, str) or kind not in GUEST_ACTIONS):
                    raise ValueError("这项操作只对正式账号开放")
                if kind == "remove_guest":
                    if not room.is_host(pid):
                        raise ValueError("只有房主可以移除访客")
                    target = msg.get("player_id")
                    removed = next((session for session in GUESTS.values()
                                    if session.code == room.id and f"u{session.uid}" == target), None)
                    if removed is None:
                        raise ValueError("该访客已离开")
                    store.set_guest_invite(room.id, uid, secrets.token_urlsafe(24))
                    await revoke_guest(removed, "房主已移除你的访客席位")
                    continue
                has_reference = (
                    kind in ("ask", "talk") and (msg.get("reply_to") is not None or msg.get("surface_quote") is not None)
                ) or (kind == "ask" and msg.get("discussion_refs") is not None)
                if (kind == "clue_follow" or has_reference) and msg.get("round_id") != room.round_id:
                    raise ValueError("对局已切换，请重新选择线索")
                if kind in ("guided_advance", "guided_reveal", "guided_continue"):
                    if not isinstance(room, GuidedRoom) or not room.guided_active:
                        raise ValueError("请在新人路线房操作")
                    if kind == "guided_advance":
                        room.advance(pid, msg.get("round_id"))
                    elif kind == "guided_reveal":
                        room.show_solution(pid, msg.get("round_id"))
                    else:
                        room.enter_classic(pid, msg.get("round_id"), msg.get("puzzle_id"))
                    await broadcast(room)
                elif isinstance(room, GuidedRoom) and room.guided_active and kind in ("start", "vote_soup", "next_suggest", "next_vote", "end"):
                    raise ValueError("请按新人路线继续")
                elif kind == "ready":
                    value = msg.get("value")
                    if not isinstance(value, bool):
                        raise ValueError("请选择准备或取消准备")
                    room.set_ready(pid, value)
                    await broadcast(room)
                elif kind == "settings":
                    if room.practice:
                        raise ValueError("练习局不能改房间设置")
                    if not room.is_host(pid):
                        raise ValueError("只有房主可以改房间设置")
                    rounds = msg.get("rounds", room.settings["rounds"])
                    hints = msg.get("hints_per_round")
                    if type(rounds) is not int or type(hints) is not int:
                        raise ValueError("设置值不合法")
                    if "persona" in msg and not isinstance(msg["persona"], str):
                        raise ValueError("请选择可用的主持人气质")
                    if "banter_enabled" in msg and type(msg["banter_enabled"]) is not bool:
                        raise ValueError("请选择开启或关闭主持人插话")
                    updated = store.set_room_settings(room.id, uid, rounds, hints,
                                                      str(msg.get("ruleset") or store.DEFAULT_RULESET),
                                                      persona=msg.get("persona"), banter_enabled=msg.get("banter_enabled"))
                    room.update_settings(updated, pid)
                    await broadcast(room)
                elif kind == "room_talk":
                    room.talk_in_lobby(pid, msg.get("text"))
                    await broadcast(room)
                elif kind == "table_presence":
                    if not isinstance(msg.get("present"), bool):
                        raise ValueError("请选择进入或离开推理桌")
                    room.set_table_presence(pid, msg.get("round_id"), msg["present"])
                    await broadcast(room)
                elif kind == "ward_pose":
                    await relay_ward_pose(room, pid, msg)
                elif kind == "inspect_scene":
                    room.inspect_scene(pid, msg)
                    await broadcast(room)
                elif kind == "inspect_film":
                    if room.inspect_film(pid, msg):
                        await broadcast(room)
                elif kind == "causal_chain":
                    if room.edit_causal_chain(pid, msg):
                        await broadcast(room)
                elif kind in ("review_answer", "next_suggest", "next_vote"):
                    if msg.get("round_id") != room.round_id:
                        raise ValueError("对局已更新，请重新选择")
                    if kind == "review_answer":
                        item = room.begin_review(pid, msg.get("seq"))
                        task = asyncio.create_task(_review_event(room, item, pid, room.round_id))
                        ASK_TASKS.add(task)
                        task.add_done_callback(ASK_TASKS.discard)
                        await broadcast(room)
                    else:
                        if room.practice or room.phase != "revealed":
                            raise ValueError("全房揭底后可以续局")
                        _suggest_next(room)
                        if kind == "next_suggest":
                            await broadcast(room)
                        else:
                            await _cast_room_vote(room, pid, str(msg.get("puzzle_id") or ""), next_round=True)
                elif isinstance(room, MechanismRoom) and kind not in ("resync", "leave", "ping"):
                    await _mechanism_action(room, pid, kind, msg)
                elif kind == "start":
                    pz = store.get_puzzle(str(msg.get("puzzle_id") or ""))
                    if room.practice or not pz or puzzles.is_tutorial(pz) or not store.can_use_puzzle(pz, user, store.get_room(room.id)):
                        await ws.send_json({"type": "error", "message": "这碗汤你没有权限用"})
                        continue
                    _open_soup(room, pid, pz)
                    await broadcast(room)
                elif kind == "adult_reply":
                    _adult_reply(room, pid, msg)
                    await broadcast(room)
                elif kind == "vote_soup":
                    pz = store.get_puzzle(str(msg.get("puzzle_id") or ""))
                    if not _votable(pz, room.id):
                        raise ValueError("这碗汤当前不能参加投票")
                    await _cast_room_vote(room, pid, pz["id"])
                elif kind == "ask":
                    if "round_id" in msg and msg["round_id"] != room.round_id:
                        raise ValueError("对局已更新，请在当前汤提问")
                    question = room.begin_question(pid, str(msg.get("text") or ""), msg.get("reply_to"),
                                                   msg.get("surface_quote"), msg.get("retry_id"),
                                                   discussion_refs=msg.get("discussion_refs"))
                    task = asyncio.create_task(_answer_question(room, question, room.round_id, ws))
                    ASK_TASKS.add(task)
                    task.add_done_callback(ASK_TASKS.discard)
                    await broadcast(room)
                elif kind == "talk":
                    sequence = room.seq
                    round_id = room.round_id
                    await room.talk(pid, str(msg.get("text") or ""), msg.get("reply_to"), msg.get("surface_quote"))
                    await broadcast(room)
                    if room.round_id == round_id and room.seq != sequence:
                        _maybe_banter(room)
                elif kind == "clue_follow":
                    room.follow_clue(pid, msg.get("seq"), msg.get("follow"))
                    await broadcast(room)
                elif kind == "judge_talk":
                    await room.judge_talk(pid, str(msg.get("text") or ""))
                    await broadcast(room)
                elif kind == "guess":
                    text = str(msg.get("text") or "")
                    await room.guess(pid, text)
                    await broadcast(room)
                elif kind == "answer_fit":
                    round_id = msg.get("round_id")
                    if "version" not in msg or not isinstance(round_id, str):
                        raise ValueError("请选择自己本局的一份推理")
                    fit, text, puzzle = room.begin_answer_fit(pid, round_id, msg["version"])
                    task = asyncio.create_task(_judge_answer_fit(room, room.players[pid], round_id, puzzle, fit, text))
                    AWARD_TASKS.add(task)
                    task.add_done_callback(AWARD_TASKS.discard)
                    await broadcast(room, only=pid)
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
                    cost = msg.get("cost", store.DEFAULT_HINT_COST)
                    if type(cost) is not int:
                        raise ValueError("请确认本次方向费用")
                    room.hint(pid, cost)
                    await broadcast(room)
                elif kind == "prank_toggle":
                    if room.practice or not room.is_host(pid):
                        raise ValueError("只有房主可以切换丢大便")
                    enabled = msg.get("enabled")
                    if not isinstance(enabled, bool):
                        raise ValueError("请选择开启或关闭")
                    if enabled != room.pranks_enabled:
                        store.set_room_pranks(room.id, enabled)
                        room.set_pranks_enabled(enabled)
                    await broadcast(room)
                elif kind == "prank_throw":
                    target_id = str(msg.get("target") or "")
                    cost = msg.get("cost")
                    if type(cost) is not int:
                        raise ValueError("请确认本次投掷费用")
                    flight = room.throw_prank(pid, target_id, expected_cost=cost, power=msg.get("power", 0))
                    timer = asyncio.create_task(_await_prank(room, flight))
                    PRANK_TASKS.add(timer)
                    timer.add_done_callback(PRANK_TASKS.discard)
                    await broadcast(room)
                elif kind == "prank_reflect":
                    flight_id = str(msg.get("flight_id") or "")
                    result = room.reflect_prank(pid, flight_id)
                    await ws.send_json({"type": "prank_defense", "round_id": room.round_id,
                                        "flight_id": flight_id, "result": result})
                    await broadcast(room, only=None if result == "reflected" else pid)
                elif kind == "table_slap":
                    action = room.slap_table(pid, msg.get("cue", "agree"))
                    await broadcast(room, prank_action={
                        "type": "prank_action", "round_id": room.round_id, "action": "slap",
                        "target": action["name"], "phrase": action["phrase"],
                    })
                elif kind == "table_flip":
                    flip = room.flip_table(pid, msg.get("round_id"))
                    timer = asyncio.create_task(_await_table_flip(room, pid, flip))
                    PRANK_TASKS.add(timer)
                    timer.add_done_callback(PRANK_TASKS.discard)
                    await broadcast(room)
                elif kind == "table_flip_recover":
                    room.recover_table(pid, msg.get("round_id"), msg.get("pick_up"))
                    await broadcast(room, only=pid)
                elif kind == "prank_wash":
                    action = room.wash_prank(pid)
                    await broadcast(room, prank_action={
                        "type": "prank_action", "round_id": room.round_id,
                        "action": "wash", "target": action["name"], "target_id": pid,
                    })
                elif kind == "theory_submit":
                    public = msg.get("public", False)
                    room.submit_theory(pid, msg.get("round_id"), msg.get("text"), public, msg.get("revises"))
                    await broadcast(room, only=None if public else pid)
                elif kind == "conclude":
                    if msg.get("confirmed") is not True:
                        raise ValueError("请确认结束个人推理并查看汤底")
                    room.conclude(pid, msg.get("round_id"), msg.get("text", ""), msg.get("public", False),
                                  msg.get("revises"))
                    await broadcast(room)
                elif kind in ("give_up", "reveal"):
                    room.give_up(pid)
                    await broadcast(room)
                elif kind == "end":
                    if room.practice:
                        raise ValueError("结束练习后请返回新手教程")
                    room.end_round(pid)
                    await broadcast(room)
                elif kind == "watch":
                    room.watch(pid)
                    await broadcast(room)
                elif kind == "unwatch":
                    room.unwatch(pid)
                    await broadcast(room)
                elif kind == "resync":
                    await broadcast(room, only=pid)
                elif kind == "leave":
                    code = room.id
                    room.leave(pid, hard=True)
                    CONN[code].pop(pid, None)
                    USER_ROOM.pop(uid, None)
                    if guest:
                        forget_guest(guest)
                    await ws.send_json({"type": "left"})
                    await broadcast(room)
                    if room.practice:
                        CONN.pop(code, None)
                    else:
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
        owns_connection = USER_WS.get(uid) is ws
        if owns_connection:
            USER_WS.pop(uid, None)
        if room is not None and CONN[room.id].get(pid) is ws:
            CONN[room.id].pop(pid, None)
            if USER_ROOM.get(uid) == room.id:
                USER_ROOM.pop(uid, None)
            room.leave(pid, hard=room.practice)
            await broadcast(room)
            if room.practice:
                CONN.pop(room.id, None)
            else:
                registry.drop_if_empty(room.id)
        if guest and room is not None and owns_connection and uid not in USER_WS and GUESTS.get(token) is guest:
            arm_guest(guest, time.monotonic() + GUEST_RECONNECT_TIMEOUT)
