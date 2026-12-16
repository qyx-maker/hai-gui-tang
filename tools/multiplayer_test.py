"""多人联机 + 自定义汤权限验证（v0.5 协议）。

起一个临时服务（独立端口 + 临时数据库），不碰 data/app.db。

    python3 tools/multiplayer_test.py
"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from io import BytesIO
from pathlib import Path

from PIL import Image
import websockets

ROOT = Path(__file__).resolve().parent.parent
PORT = 8126
BASE = f"http://127.0.0.1:{PORT}"
WSURL = f"ws://127.0.0.1:{PORT}/ws"
ADMIN = "admin"
ADMIN_PW = "test-admin-pass-123"


def req(path: str, method: str = "GET", body=None, token: str | None = None):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(BASE + path, data=data, method=method)
    r.add_header("content-type", "application/json")
    if token:
        r.add_header("authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(r, timeout=20) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except json.JSONDecodeError:
            return e.code, {}


def wait_up(timeout: float = 25.0) -> None:
    end = time.time() + timeout
    while time.time() < end:
        try:
            with urllib.request.urlopen(BASE + "/healthz", timeout=2):
                return
        except Exception:  # noqa: BLE001
            time.sleep(0.25)
    raise RuntimeError("服务起不来")


def upload_picture(raw: bytes, token: str | None = None, *, path: str = "/api/me/avatar"):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    request = urllib.request.Request(BASE + path, data=raw, headers=headers, method="PUT")
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as exc:
        return exc.code, json.load(exc)


async def login(username: str, password: str) -> str:
    code, r = req("/api/login", "POST", {"username": username, "password": password})
    assert code == 200, (code, r)
    return r["token"]


async def check_guest_invites(admin_token: str, player_token: str, other_room: str) -> None:
    password = "test-room-pass"
    status, payload = req("/api/rooms", "POST", {"name": "访客试玩房", "password": password}, admin_token)
    assert status == 200
    code = payload["room"]["code"]
    settings = f"/api/rooms/{code}/guest-invite"
    preview = f"/api/invites/{code}/preview"
    join = f"/api/invites/{code}/join"
    assert req(settings, token=admin_token) == (200, {"invite": None})
    assert req(settings, "PUT", {"enabled": True}, player_token)[0] == 404
    assert req(preview, "POST", {"invite": "bogus"})[0] == 404
    invite = req(settings, "PUT", {"enabled": True}, admin_token)[1]["invite"]
    assert req(preview, "POST", {"invite": invite}) == (200, {"name": "访客试玩房", "has_password": True})
    assert req(join, "POST", {"invite": invite, "nickname": "试玩朋友", "password": "wrong"})[0] == 400

    def ticket(nickname, link=None):
        status, response = req(join, "POST", {"invite": invite if link is None else link,
                                             "nickname": nickname, "password": password})
        assert status == 200
        return response["token"]

    token = ticket("试玩朋友")
    assert req("/api/me", token=token)[0] == 401
    assert upload_picture(b"guest", token)[0] == 401
    assert req("/api/admin/overview", token=token)[0] == 401
    assert req(settings, "PUT", {"enabled": False}, token)[0] == 401
    assert req(f"/api/rooms/{code}/puzzles", token=token)[0] == 401

    host_ws, host_pid = await connect(admin_token)
    guest_ws, guest_pid = await connect(token)
    try:
        await host_ws.send(json.dumps({"type": "enter", "room": code, "password": password}))
        await recv_until(host_ws, "entered")
        await guest_ws.send(json.dumps({"type": "enter", "room": other_room, "role": "admin"}))
        assert "只能进入邀请的房间" in (await recv_until(guest_ws, "error"))["message"]
        await guest_ws.send(json.dumps({"type": "tutorial", "puzzle_id": "seven_minutes"}))
        assert "只能进入邀请的房间" in (await recv_until(guest_ws, "error"))["message"]
        await guest_ws.send(json.dumps({"type": "enter", "room": code, "role": "admin", "host": True}))
        assert not (await recv_until(guest_ws, "entered"))["can_author"]
        state = (await recv_until(guest_ws, "state"))["state"]
        assert state["host"] == host_pid and next(p for p in state["players"] if p["id"] == guest_pid)["guest"]
        assert next(p for p in state["players"] if p["id"] == guest_pid)["avatar_url"] is None
        await guest_ws.send(json.dumps({"type": "remove_guest", "player_id": host_pid, "role": "admin"}))
        assert "正式账号" in (await recv_until(guest_ws, "error"))["message"]
        await guest_ws.send(json.dumps({"type": "start", "puzzle_id": "three_dry_alarms", "pid": host_pid}))
        assert "正式账号" in (await recv_until(guest_ws, "error"))["message"]
        assert req(f"/api/rooms/{code}/puzzles", token=token)[0] == 200
        assert req(f"/api/rooms/{other_room}/puzzles", token=token)[0] == 401

        await host_ws.close()
        async with asyncio.timeout(5):
            while True:
                state = (await recv_until(guest_ws, "state"))["state"]
                if not next(p for p in state["players"] if p["id"] == host_pid)["online"]:
                    assert state["host"] != guest_pid
                    break
        host_ws, _ = await connect(admin_token)
        await host_ws.send(json.dumps({"type": "enter", "room": code, "password": password}))
        await recv_until(host_ws, "entered")
        await guest_ws.close()
        guest_ws, resumed_pid = await connect(token)
        assert resumed_pid == guest_pid
        await guest_ws.send(json.dumps({"type": "enter", "room": code}))
        await recv_until(guest_ws, "entered")

        before = req("/api/me/profile", token=admin_token)[1]["profile"]["rank_rounds"]
        await host_ws.send(json.dumps({"type": "start", "puzzle_id": "three_dry_alarms"}))
        async with asyncio.timeout(5):
            while (state := (await recv_until(guest_ws, "state"))["state"])["phase"] != "playing":
                pass
        assert state["guest_round"]
        await guest_ws.send(json.dumps({"type": "ask", "text": "访客第一问"}))
        async with asyncio.timeout(5):
            while not any(item.get("q") == "访客第一问" for item in (await recv_until(guest_ws, "state"))["state"]["history"]):
                pass
        await host_ws.send(json.dumps({"type": "guess", "text": "正式账号答对"}))
        await guest_ws.send(json.dumps({"type": "guess", "text": "访客答对"}))
        async with asyncio.timeout(5):
            while True:
                packet = await recv_until(guest_ws, "state")
                if packet["state"]["exploration"]["closed"]:
                    break
        assert packet["private"]["round_result"] is None
        assert {seat["id"] for seat in packet["state"]["exploration"]["people"]} == {host_pid, guest_pid}
        assert req("/api/me/profile", token=admin_token)[1]["profile"]["rank_rounds"] == before

        await host_ws.send(json.dumps({"type": "remove_guest", "player_id": guest_pid}))
        assert "移除" in (await recv_until(guest_ws, "kicked"))["message"]
        assert req(preview, "POST", {"invite": invite})[0] == 404
        async with websockets.connect(f"{WSURL}?token={token}") as revoked:
            await revoked.wait_closed()
            assert revoked.close_code == 4401
        new_invite = req(settings, token=admin_token)[1]["invite"]
        unused = ticket("未入席", new_invite)
        async with websockets.connect(f"{WSURL}?token={unused}") as expired:
            await recv_until(expired, "hello")
            assert "已结束" in (await recv_until(expired, "kicked", timeout=5))["message"]
        next_ticket = ticket("等待加入", new_invite)
        next_guest, _ = await connect(next_ticket)
        try:
            await next_guest.send(json.dumps({"type": "enter", "room": code}))
            await recv_until(next_guest, "entered")
            assert req(settings, "PUT", {"enabled": False}, admin_token) == (200, {"invite": None})
            assert "关闭访客" in (await recv_until(next_guest, "kicked"))["message"]
        finally:
            await next_guest.close()
        assert req(preview, "POST", {"invite": new_invite})[0] == 404
        async with websockets.connect(f"{WSURL}?token={next_ticket}") as revoked:
            await revoked.wait_closed()
            assert revoked.close_code == 4401
    finally:
        await host_ws.close()
        await guest_ws.close()
    print("✓ 访客邀请、口令、房间绑定、首问、排位隔离、重连、移除和到期回收通过")


async def connect(token: str):
    ws = await websockets.connect(f"{WSURL}?token={token}", max_size=4_000_000)
    hello = await recv_until(ws, "hello")
    return ws, hello.get("player_id")


async def recv_until(ws, kind: str, timeout: float = 20.0):
    end = time.time() + timeout
    while time.time() < end:
        msg = json.loads(await asyncio.wait_for(ws.recv(), timeout))
        if msg.get("type") == kind:
            return msg
    raise TimeoutError(f"等不到 {kind}")


async def last_state(ws, quiet: float = 1.2):
    """把当前积压的消息读干净，返回最后一个 state 的 state 字段（没有就 None）。"""
    last = None
    try:
        while True:
            msg = json.loads(await asyncio.wait_for(ws.recv(), quiet))
            if msg.get("type") == "state":
                last = msg["state"]
    except asyncio.TimeoutError:
        pass
    return last


async def main() -> int:
    tmpdb = Path(tempfile.gettempdir()) / f"hgt_mp_{int(time.time())}.db"
    for suffix in ("", "-wal", "-shm"):
        p = Path(str(tmpdb) + suffix)
        if p.exists():
            p.unlink()

    env = os.environ.copy()
    env["HAIGUITANG_DB"] = str(tmpdb)
    env["HAIGUITANG_ADMIN_USER"] = ADMIN
    env["HAIGUITANG_ADMIN_PASSWORD"] = ADMIN_PW
    env["HAIGUITANG_ALLOW_REGISTER"] = "1"

    server = """
import asyncio
import sys
import uvicorn
from server import app as app_module, host, puzzles

app_module.GUEST_JOIN_TIMEOUT = 2

release_slow_answer = asyncio.Event()

async def answer(puzzle, context, text):
    if text == "第一条慢问":
        await release_slow_answer.wait()
    if text == "同一人后发的问题":
        release_slow_answer.set()
    if text == "一条确认线索":
        return {"answer": "是", "score": 3, "new_facts": ["f3"], "repeat": False,
                "comment": "", "coach": "", "split": ""}
    return {"answer": "否", "score": 2 if text == "另一人的快问" else 1, "new_facts": [], "repeat": False,
            "comment": "", "coach": "", "split": ""}

async def guess(puzzle, text):
    return {"matched": list(puzzles.completion_keys(puzzle))}

async def answer_fit(puzzle, text):
    if text == "这是私下提交的完整答案":
        await asyncio.sleep(1.5)
        return {"percent": 83, "criteria": [{"id": "f1", "fact": "测试要点", "status": "matched", "reason": "语义一致"}]}
    assert text == "只给自己的结案版本"
    return {"percent": 71}

async def analyze(surface, truth, title, *, preserve_text=False, **kwargs):
    assert preserve_text
    return {"ready": True, "draft": {"surface": "模型重新写的汤面", "truth": "模型重新写的汤底",
            "facts": [{"id": "f1", "text": "他用假时间骗自己起床"}], "keystones": ["f1"]}}

async def classify(data): return []
host.classify_submission = classify
host.judge_answer = answer
host.judge_guess = guess
host.judge_answer_fit = answer_fit
host.analyze_puzzle = analyze
uvicorn.run("server.app:app", port=int(sys.argv[1]), log_level="warning")
"""
    proc = subprocess.Popen(
        [sys.executable, "-c", server, str(PORT)],
        cwd=ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        wait_up()
        print("✓ 临时服务起来了（临时库）")

        atoken = await login(ADMIN, ADMIN_PW)

        # 玩家自助注册
        for name in ("p_a", "p_b"):
            code, r = req("/api/register", "POST", {"username": name, "password": name + "-pass-123", "role": "player"}, atoken)
            assert code == 200, (code, r)
        ta = await login("p_a", "p_a-pass-123")
        tb = await login("p_b", "p_b-pass-123")
        print("✓ p_a / p_b 自助注册，都能登录")

        report = {"category": "题目", "topic": "七分钟", "message": "线索衔接需要更清楚\n可以再加一个对照。"}
        assert req("/api/feedback", "POST", report)[0] == 401
        assert req("/api/feedback", "POST", dict(report, message="  "), ta)[0] == 400
        for index in range(31):
            assert req("/api/feedback", "POST", dict(report, message=f"{index} {report['message']}"), ta)[0] == 201
        assert req("/api/admin/feedback", token=tb)[0] == 403
        code, page = req("/api/admin/feedback", token=atoken)
        assert code == 200 and len(page["rows"]) == 30 and page["next_before"]
        assert page["rows"][0]["username"] == "p_a" and page["rows"][0]["topic"] == report["topic"]
        code, last = req(f"/api/admin/feedback?before={page['next_before']}", token=atoken)
        assert code == 200 and last["next_before"] is None
        assert len(last["rows"]) == 1 and last["rows"][0]["message"] == f"0 {report['message']}"
        print("✓ 玩家反馈入库，管理员可分页查看，普通玩家无法读取")

        # 房主建房
        code, r = req("/api/rooms", "POST", {"name": "多人测试房", "password": ""}, atoken)
        assert code == 200, (code, r)
        room = r["room"]["code"]

        code, rooms = req("/api/rooms", token=ta)
        assert code == 200 and rooms == {"rooms": []}, rooms
        assert req(f"/api/rooms/{room}/puzzles", token=ta)[0] == 404
        print("✓ 未入房的玩家看不到管理员房间码和题库")

        wa, id_a = await connect(ta)
        wb, id_b = await connect(tb)
        wo, id_owner = await connect(atoken)
        for ws in (wa, wb, wo):
            await ws.send(json.dumps({"type": "enter", "room": room, "password": ""}))
            await recv_until(ws, "entered")

        st = await last_state(wo)
        assert len(st["players"]) == 3, st["players"]
        print(f"✓ 三人进房，房主看到 {len(st['players'])} 个人")

        st_a = await last_state(wa)
        assert len(st_a["players"]) == 3, st_a["players"]
        assert st_a["host"] == id_owner and all(p["online"] for p in st_a["players"])
        assert upload_picture(b"<svg/>", tb)[0] == 400
        assert upload_picture(b"x" * (1024 * 1024 + 1), tb)[0] == 413
        assert upload_picture(b"anonymous")[0] == 401
        photo = BytesIO()
        exif = Image.Exif()
        exif[270] = "private original metadata"
        Image.new("RGB", (300, 200), "orange").save(photo, "JPEG", exif=exif)
        status, avatar = upload_picture(photo.getvalue(), tb)
        url = avatar["avatar_url"]
        assert status == 200 and req("/api/me", token=tb)[1]["avatar_url"] == url
        with urllib.request.urlopen(BASE + url, timeout=8) as response:
            assert response.headers.get_content_type() == "image/webp"
            with Image.open(BytesIO(response.read())) as image:
                assert image.size == (128, 128) and not image.getexif()
        st = await last_state(wo)
        assert next(p for p in st["players"] if p["id"] == id_b)["avatar_url"] == url
        print("✓ 头像上传鉴权、格式与大小校验、元数据去除及房间实时同步")
        chat_colors = {p["id"]: p["chat_color"] for p in st_a["players"]}
        await wa.send(json.dumps({"type": "room_talk", "text": "选汤时先聊聊"}))
        async with asyncio.timeout(8):
            while not (room_chat := (await recv_until(wo, "state"))["state"]["room_chat"]):
                pass
        assert room_chat[-1]["text"] == "选汤时先聊聊" and room_chat[-1]["chat_color"] == chat_colors[id_a]
        await wb.send(json.dumps({"type": "resync"}))
        async with asyncio.timeout(8):
            while (await recv_until(wb, "state"))["state"]["room_chat"] != room_chat:
                pass

        await wb.close()
        st = (await recv_until(wo, "state"))["state"]
        assert [p["online"] for p in st["players"] if p["id"] == id_b] == [False]
        wb, rejoined_id = await connect(tb)
        await wb.send(json.dumps({"type": "enter", "room": room, "password": ""}))
        await recv_until(wb, "entered")
        st = (await recv_until(wo, "state"))["state"]
        assert rejoined_id == id_b and [p["online"] for p in st["players"] if p["id"] == id_b] == [True]
        assert next(p for p in st["players"] if p["id"] == id_b)["avatar_url"] == url

        await wb.send(json.dumps({"type": "leave"}))
        await recv_until(wb, "left")
        st = (await recv_until(wo, "state"))["state"]
        assert {p["id"] for p in st["players"]} == {id_a, id_owner}
        await wb.send(json.dumps({"type": "enter", "room": room, "password": ""}))
        await recv_until(wb, "entered")
        st = (await recv_until(wo, "state"))["state"]
        assert {p["id"] for p in st["players"]} == {id_a, id_b, id_owner}
        print("✓ 房间成员状态随加入、掉线、重连和主动离开实时更新")

        # 非房主发起投票，三人投完后，按 2 比 1 自动开局。
        await wa.send(json.dumps({"type": "vote_soup", "puzzle_id": "three_dry_alarms"}))
        st = await recv_until(wo, "state")
        assert st["state"]["vote"]["counts"] == {"three_dry_alarms": 1}
        assert st["private"]["voted_for"] is None
        await wb.send(json.dumps({"type": "vote_soup", "puzzle_id": "three_dry_alarms"}))
        await wo.send(json.dumps({"type": "vote_soup", "puzzle_id": "silent_meter"}))
        for _ in range(6):
            st = await recv_until(wo, "state")
            if st["state"]["phase"] == "playing":
                break
        assert st["state"]["card"]["id"] == "three_dry_alarms", st["state"]
        assert st["state"]["budget"] == 28 and st["state"]["board"]["total"] == 7
        assert st["state"]["settings"]["ruleset"] == "explore"
        assert st["state"]["ranking"] == []
        assert st["state"]["room_chat"] == [] and "选汤时先聊聊" not in str(st["state"]["history"])
        assert {p["id"]: p["chat_color"] for p in st["state"]["players"]} == chat_colors
        print(f"✓ 开局成功：{st['state']['card']['title']}")

        st_a = await last_state(wa)
        assert st_a["phase"] == "playing" and st_a["card"]["surface"], st_a
        print("✓ 玩家也进入 playing，并拿到汤面")

        # 个人结束需要确认，房主身份不会解锁汤底。
        round_id = st_a["round_id"]
        await wo.send(json.dumps({"type": "conclude", "round_id": round_id}))
        msg = await recv_until(wo, "error", timeout=10)
        assert "请确认" in str(msg), msg

        async def theory_state(ws, condition):
            async with asyncio.timeout(8):
                while True:
                    packet = await recv_until(ws, "state")
                    assert "私密版本一" not in str(packet["state"])
                    if condition(packet):
                        return packet

        async def submit_theory(text, public=False):
            await wa.send(json.dumps({"type": "theory_submit", "round_id": round_id, "text": text, "public": public}))

        await submit_theory("私密版本一")
        packet = await theory_state(wa, lambda m: len(m["private"]["theories"]) == 1)
        assert packet["private"]["theories"][0]["text"] == "私密版本一"
        assert packet["state"]["asks_used"] == 0 and packet["private"]["can_submit_theory"]
        await wb.send(json.dumps({"type": "resync"}))
        packet = await theory_state(wb, lambda m: m["state"]["round_id"] == round_id)
        assert "私密版本一" not in str(packet) and not packet["private"]["theories"]
        await submit_theory("全桌版本二", True)
        packet = await theory_state(wb, lambda m: len(m["state"]["theories"]) == 1)
        assert packet["state"]["theories"][0]["version"] == 2
        assert packet["state"]["theories"][0]["text"] == "全桌版本二" and not packet["private"]["theories"]
        assert [row["text"] for row in packet["state"]["exploration"]["hypotheses"]] == ["全桌版本二"]
        await wa.close()
        wa, resumed_pid = await connect(ta)
        assert resumed_pid == id_a
        await wa.send(json.dumps({"type": "enter", "room": room}))
        packet = await theory_state(wa, lambda m: len(m["private"]["theories"]) == 2)
        assert [entry["text"] for entry in packet["private"]["theories"]] == ["私密版本一", "全桌版本二"]
        print("✓ 无问数提交、私密与公开版本隔离、断线重连恢复")

        # 甲的第一问挂起，乙的快问先返回，甲仍可用同一个连接提交第二问。
        asker, solver, spectator = wa, wb, wo
        await asker.send(json.dumps({"type": "ask", "text": "第一条慢问"}))
        async with asyncio.timeout(8):
            while (msg := await recv_until(asker, "state"))["private"]["pending_asks"] != 1:
                pass
        slow, = msg["private"]["questions"]
        assert slow["text"] == "第一条慢问" and slow["status"] == "pending"
        assert "第一条慢问" not in json.dumps(msg["state"], ensure_ascii=False)
        await solver.send(json.dumps({"type": "ask", "text": "另一人的快问"}))
        async with asyncio.timeout(8):
            while True:
                msg = await recv_until(solver, "state")
                if any(q["text"] == "另一人的快问" and q["status"] == "answered"
                       for q in msg["private"]["questions"]):
                    break
        assert msg["private"]["pending_asks"] == 0 and msg["state"]["asks_pending"] == 1
        fast, = msg["private"]["questions"]
        assert fast["text"] == "另一人的快问" and fast["status"] == "answered"
        seat_scores = {p["id"]: p["score"] for p in msg["state"]["players"]}
        assert seat_scores == {id_a: 0, id_b: 2, id_owner: 0}
        await asyncio.sleep(1.05)
        await asker.send(json.dumps({"type": "ask", "text": "同一人后发的问题"}))
        async with asyncio.timeout(8):
            while (msg := await recv_until(asker, "state"))["state"]["asks_used"] < 3:
                pass
        answers = [item for item in msg["state"]["history"] if item["kind"] == "answer"]
        assert [item["q"] for item in answers] == ["另一人的快问", "同一人后发的问题", "第一条慢问"]
        assert [item["pid"] for item in answers] == [id_b, id_a, id_a]
        assert msg["private"]["pending_asks"] == 0
        first, second = msg["private"]["questions"]
        assert first["id"] == slow["id"] and first["status"] == second["status"] == "answered"
        assert first["id"] != second["id"]
        final_scores = {p["id"]: p["score"] for p in msg["state"]["players"]}
        assert final_scores == {id_a: 2, id_b: 2, id_owner: 0}
        print("✓ 不同玩家和同一连接均可并行提问，按答案返回顺序显示并独立记分")

        await wa.send(json.dumps({"type": "prank_toggle", "enabled": True}))
        assert "只有房主" in (await recv_until(wa, "error"))["message"]
        await wo.send(json.dumps({"type": "prank_toggle", "enabled": True}))
        async with asyncio.timeout(8):
            while not (await recv_until(wa, "state"))["state"]["pranks_enabled"]:
                pass
        await wa.send(json.dumps({"type": "prank_throw", "target": id_b, "cost": 1}))
        async with asyncio.timeout(8):
            while not ((hit := await recv_until(wb, "state"))["private"]["pranks"] or {}).get("splats"):
                pass
        action = await recv_until(wb, "prank_action")
        assert action == {"type": "prank_action", "round_id": hit["state"]["round_id"], "action": "hit", "thrower": "p_a", "target": "p_b", "target_id": id_b}
        assert hit["state"]["asks_used"] == 4
        assert "splats" not in str(hit["state"])
        for other in (wa, wo):
            async with asyncio.timeout(8):
                while True:
                    packet = await recv_until(other, "state")
                    history = packet["state"]["history"]
                    if history and history[-1]["kind"] == "prank":
                        break
            assert not packet["private"]["pranks"]["splats"]
            assert packet["state"]["history"][-1]["kind"] == "prank"
            assert (await recv_until(other, "prank_action")) == action
        await wb.send(json.dumps({"type": "prank_wash"}))
        async with asyncio.timeout(8):
            while (washed := await recv_until(wb, "state"))["state"]["asks_used"] < 7:
                pass
        assert washed["private"]["pranks"]["splats"] == 0
        assert {p["id"]: p["score"] for p in washed["state"]["players"]} == final_scores
        assert req("/api/me/profile", token=tb)[1]["profile"]["prank_hits"] == 1
        await wo.send(json.dumps({"type": "prank_toggle", "enabled": False}))
        async with asyncio.timeout(8):
            while (await recv_until(wo, "state"))["state"]["pranks_enabled"]:
                pass
        print("✓ 房主开关、全房投掷动画、目标独有遮挡、清洗和主页累计")

        await wa.send(json.dumps({"type": "talk", "text": "对照警报响起的时间"}))
        await wb.send(json.dumps({"type": "talk", "text": "也许与现场动作同时发生"}))
        async with asyncio.timeout(8):
            while True:
                packet = await recv_until(wo, "state")
                discussions = [item for item in packet["state"]["history"] if item["kind"] == "talk"]
                if len(discussions) == 2:
                    break
        refs = [item["seq"] for item in discussions]
        await wo.send(json.dumps({"type": "ask", "text": "一条确认线索", "round_id": "old-round", "discussion_refs": refs}))
        assert "重新选择线索" in (await recv_until(wo, "error"))["message"]
        await wo.send(json.dumps({"type": "ask", "text": "一条确认线索",
                                 "round_id": packet["state"]["round_id"], "discussion_refs": refs}))
        async with asyncio.timeout(8):
            while not (round_state := await recv_until(wa, "state"))["state"]["board"]["confirmed"]:
                pass
        round_id = round_state["state"]["round_id"]
        answer = next(item for item in round_state["state"]["history"] if item.get("q") == "一条确认线索")
        assert [reference["seq"] for reference in answer["discussion_refs"]] == refs
        assert {credit["pid"] for credit in answer["discussion_credits"]} == {id_a, id_b}
        assert round_state["private"]["assist_score"] == 1 and answer["delta"] == 4
        assert round_state["state"]["exploration"]["totals"]["relays"] == 2
        assert round_state["state"]["exploration"]["totals"]["found"] == 1
        print("✓ 同一问可引用两位玩家的讨论，服务端拒绝过期引用并独立结算助攻")
        before_table = round_state["state"]["asks_used"]
        await wa.send(json.dumps({"type": "table_presence", "round_id": "old-round", "present": True}))
        assert "当前多人对局" in (await recv_until(wa, "error"))["message"]
        await wa.send(json.dumps({"type": "table_presence", "round_id": round_id, "present": True}))
        async with asyncio.timeout(8):
            while not (table_state := await recv_until(wb, "state"))["state"]["table"]:
                pass
        table = table_state["state"]["table"]
        assert table["members"] == [id_a]
        assert table_state["state"]["asks_used"] == before_table
        assert [row["q"] for row in table["cards"]["confirmed"] if row["priority"] == 0] == ["一条确认线索"]
        assert "另一人的快问" in [row["q"] for row in table["cards"]["excluded"]]
        assert "第一条慢问" in [row["q"] for row in table["cards"]["pending"]]
        await wb.send(json.dumps({"type": "table_presence", "round_id": round_id, "present": True}))
        async with asyncio.timeout(8):
            while set(((await recv_until(wa, "state"))["state"]["table"] or {}).get("members", [])) != {id_a, id_b}:
                pass
        await wb.send(json.dumps({"type": "table_presence", "round_id": round_id, "present": False}))
        async with asyncio.timeout(8):
            while (await recv_until(wa, "state"))["state"]["table"]["members"] != [id_a]:
                pass
        print("✓ 推理桌独立进出，自动整理确认、排除及待验证问答，不消耗问数")

        assert msg["private"]["reveal"] is None
        await asker.send(json.dumps({"type": "conclude", "round_id": round_id, "confirmed": True,
                                     "text": "只给自己的结案版本"}))
        async with asyncio.timeout(8):
            while not (msg := await recv_until(asker, "state"))["private"]["reveal"]:
                pass
        assert msg["state"]["phase"] == "playing" and msg["private"]["round_review"] is None
        assert "reveal" not in msg["state"]
        assert msg["private"]["theories"][-1]["text"] == "只给自己的结案版本"
        assert "只给自己的结案版本" not in str(msg["state"])
        version = msg["private"]["theories"][-1]["version"]
        await asker.send(json.dumps({"type": "answer_fit", "round_id": round_id, "version": version}))
        async with asyncio.timeout(8):
            while ((await recv_until(asker, "state"))["private"]["answer_fit"]["result"] or {}).get("status") != "complete":
                pass
        await asker.send(json.dumps({"type": "resync"}))
        fit_view = (await recv_until(asker, "state"))["private"]["answer_fit"]
        assert fit_view["result"] == {"version": version, "status": "complete", "percent": 71}

        await solver.send(json.dumps({"type": "guess", "text": "这是私下提交的完整答案"}))
        async with asyncio.timeout(8):
            while not (msg := await recv_until(solver, "state"))["private"]["reveal"]:
                pass
        assert msg["state"]["phase"] == "playing" and "reveal" not in msg["state"]
        assert msg["private"]["answer_fit"]["has_guess"] and msg["private"]["answer_fit"]["result"] is None
        assert "answer_fit" not in msg["state"]
        assert "私下提交的完整答案" not in str(msg["state"])
        await spectator.send(json.dumps({"type": "watch"}))
        async with asyncio.timeout(8):
            while (msg := await recv_until(spectator, "state"))["state"]["phase"] != "revealed":
                assert msg["private"]["reveal"] is None
        assert "reveal" not in msg["state"] and msg["private"]["reveal"] is None
        assert msg["private"]["round_review"] is None and "round_review" not in msg["state"]
        assert msg["private"]["answer_fit"] is None
        assert msg["state"]["exploration"]["closed"]
        assert msg["state"]["ranking"] == []
        assert "只给自己的结案版本" not in str(msg["state"]["exploration"])
        assert msg["state"]["exploration"]["totals"]["relays"] == 2
        async with asyncio.timeout(8):
            while not (summary := await recv_until(solver, "state"))["private"]["round_review"]:
                pass
        review = summary["private"]["round_review"]
        assert review["story"] and any(entry["name"] == ADMIN for entry in review["clues"]), review
        assert "私下提交的完整答案" not in str(review)
        print("✓ 结束者和通关者各自看到汤底，旁观者在结算后仍不收到汤底")
        print("✓ 贴合度按本人选择的版本请求，私有快照恢复，其他玩家及旁观者不可见")

        await solver.send(json.dumps({"type": "answer_fit", "round_id": round_id, "version": None}))
        async with asyncio.timeout(8):
            while ((await recv_until(solver, "state"))["private"]["answer_fit"]["result"] or {}).get("status") != "pending":
                pass
        await spectator.send(json.dumps({"type": "next_suggest", "round_id": round_id}))
        async with asyncio.timeout(8):
            while not (next_cards := (await recv_until(spectator, "state"))["state"]["next_cards"]):
                pass
        for conn in (asker, solver, spectator):
            await conn.send(json.dumps({"type": "next_vote", "round_id": round_id, "puzzle_id": next_cards[0]["id"]}))
        async with asyncio.timeout(8):
            while not (previous := (new_round := await recv_until(spectator, "state"))["state"]["previous_round"]):
                pass
        assert previous["round_id"] == round_id and new_round["state"]["round_id"] != round_id
        assert previous["exploration"]["closed"] and not new_round["private"]["previous_round"]
        assert "只给自己的结案版本" not in str(previous) and "测试要点" not in str(previous)
        async with asyncio.timeout(8):
            while True:
                packet = await recv_until(solver, "state")
                archived_fit = ((packet["private"]["previous_round"] or {}).get("answer_fit") or {}).get("result")
                if archived_fit and archived_fit["status"] == "complete":
                    assert archived_fit["percent"] == 83 and archived_fit["criteria"][0]["reason"] == "语义一致"
                    break
        await asker.send(json.dumps({"type": "resync"}))
        async with asyncio.timeout(8):
            while not (archive := (await recv_until(asker, "state"))["private"]["previous_round"]):
                pass
        assert archive["answer_fit"]["result"]["percent"] == 71
        print("✓ 三人投票续局保留独立回顾，切换时后台评估在原轮私有视图完成")

        await wo.send(json.dumps({"type": "end"}))
        async with asyncio.timeout(8):
            while (msg := await recv_until(spectator, "state"))["state"]["phase"] != "lobby":
                assert "reveal" not in msg["state"] and msg["private"]["reveal"] is None
        assert msg["state"]["table"] is None
        assert msg["state"]["theories"] == [] and msg["private"]["theories"] == []
        assert msg["state"]["exploration"]["closed"]
        assert msg["state"]["room_chat"] == room_chat
        print("✓ 选汤聊天跨局保留，进入对局时隔离，玩家颜色跨重连与开局保持一致")
        assert msg["private"]["reveal"] is None
        print("✓ 房主不能强制公开汤底，回大厅也不会泄露")

        # 入房的普通玩家可以投稿，其他成员马上可选，作者身份无法绕过隔离。
        draft = {
            "title": "房间投稿测试",
            "surface": "他每天都把闹钟拨快十分钟，却从来不迟到。",
            "truth": "他知道自己会赖床，所以用假时间骗自己起床。",
            "type": "人心长期行为",
            "flavor": "清汤",
            "difficulty": "浅",
            "per_player": 5,
            "core": "他用提前的闹钟对抗自己的拖延",
            "facts": [{"id": "f1", "text": "闹钟被他调快了十分钟"}],
        }
        code, extracted = req("/api/puzzles/analyze", "POST", {
            "surface": draft["surface"], "truth": draft["truth"], "preserve_text": True,
        }, ta)
        assert code == 200 and extracted["ready"], (code, extracted)
        assert extracted["draft"]["surface"] == draft["surface"] and extracted["draft"]["truth"] == draft["truth"]
        assert extracted["draft"]["keystones"] == ["f1"]
        code, r = req(f"/api/rooms/{room}/puzzles", "POST", draft, ta)
        assert code == 200, (code, r)
        pid = r["puzzle"]["id"]
        async with asyncio.timeout(8):
            while not (await recv_until(wb, "state")).get("puzzles_changed"):
                pass
        code, r = req(f"/api/rooms/{room}/puzzles", token=tb)
        card = next(p for p in r["puzzles"] if p["id"] == pid)
        assert not card["mine"] and "truth" not in card
        assert req(f"/api/puzzles/{pid}", token=tb)[0] == 403
        cover_path = f"/api/puzzles/{pid}/cover"
        assert upload_picture(photo.getvalue(), tb, path=cover_path)[0] == 403
        assert upload_picture(b"<svg/>", ta, path=cover_path)[0] == 400
        status, cover = upload_picture(photo.getvalue(), ta, path=cover_path)
        cover_url = cover["cover_url"]
        assert status == 200 and cover_url
        peer_cards = req(f"/api/rooms/{room}/puzzles", token=tb)[1]["puzzles"]
        assert next(p for p in peer_cards if p["id"] == pid)["cover_url"] == cover_url
        assert req(cover_url)[0] == 404
        cover_request = urllib.request.Request(BASE + cover_url, headers={"Authorization": f"Bearer {tb}"})
        with urllib.request.urlopen(cover_request, timeout=8) as response:
            with Image.open(BytesIO(response.read())) as image:
                assert image.format == "WEBP" and image.size == (640, 420) and not image.getexif()
        assert req(cover_path, "DELETE", token=ta) == (200, {"cover_url": None})
        assert req(cover_url, token=tb)[0] == 404
        print("✓ 自定义汤的作者可上传和撤下封面，同桌只读取重编码的小图")
        print("✓ 普通玩家房内投稿，同房可选，详情仍按作者鉴权")

        code, r = req("/api/rooms", "POST", {"name": "pa 的房", "password": ""}, ta)
        assert code == 200 and r["room"]["status"] == "active", (code, r)
        pa_room = r["room"]["code"]
        assert req(f"/api/rooms/{pa_room}/guest-invite", "PUT", {"enabled": True}, ta)[0] == 200
        assert req("/api/rooms", "POST", {"name": "第二个房间"}, ta)[0] == 409
        assert req(f"/api/rooms/{pa_room}", "PATCH", {"name": "越权改名"}, tb)[0] == 404
        assert req(f"/api/rooms/{pa_room}/puzzles", "POST", draft, tb)[0] == 404
        assert req(f"/api/rooms/{pa_room}/close", "POST", token=tb)[0] == 404
        assert req(f"/api/rooms/{pa_room}", "PATCH", {"name": "房主改名"}, ta)[0] == 200
        assert req(f"/api/rooms/{pa_room}", "PATCH", {"name": "管理员改名"}, atoken)[0] == 404
        code, rooms = req("/api/rooms", token=ta)
        assert [row["code"] for row in rooms["rooms"]] == [pa_room]
        assert req(f"/api/admin/room/{pa_room}/approve", "POST", token=atoken)[0] == 400
        assert req("/api/rooms", "POST", {"name": "第二个开放房间"}, ta)[0] == 409

        code, r = req(f"/api/rooms/{pa_room}/puzzles", "POST", draft, ta)
        assert code == 200
        own_puzzle = r["puzzle"]["id"]
        code, r = req(f"/api/rooms/{pa_room}/puzzles", token=ta)
        own_ids = {p["id"] for p in r["puzzles"]}
        assert {"jade_rubbing", own_puzzle} <= own_ids
        assert "seven_minutes" not in own_ids and pid not in own_ids
        assert req(f"/api/rooms/{pa_room}/puzzles", token=atoken)[0] == 200

        wa2, _ = await connect(ta)
        await wa2.send(json.dumps({"type": "enter", "room": pa_room, "password": ""}))
        await recv_until(wa2, "entered")
        assert req(f"/api/rooms/{room}/puzzles", token=ta)[0] == 404
        assert req(f"/api/puzzles/{pid}", token=ta)[0] == 404
        await wa2.send(json.dumps({"type": "start", "puzzle_id": pid}))
        msg = await recv_until(wa2, "error")
        assert "权限" in msg["message"], msg
        await wa2.send(json.dumps({"type": "start", "puzzle_id": own_puzzle}))
        for _ in range(6):
            if (await recv_until(wa2, "state"))["state"]["phase"] == "playing":
                break
        else:
            raise AssertionError("自建房不能使用本房间投稿")
        print("✓ 房间隔离覆盖列表、详情、投稿、管理和 WebSocket 开局")

        assert req(f"/api/rooms/{pa_room}/close", "POST", token=ta)[0] == 200
        assert "已关闭" in (await recv_until(wa2, "kicked"))["message"]
        assert req("/api/rooms", "POST", {"name": "替换房间"}, ta)[0] == 200
        print("✓ 关闭房间断开在房玩家并释放自建房额度")

        code, catalog = req("/api/puzzles/catalog", token=ta)
        assert code == 200 and len(catalog["tutorials"]) == 6 and len(catalog["hall"]) >= 22
        assert all("truth" not in p for p in catalog["tutorials"] + catalog["hall"])
        deep = next(p for p in catalog["hall"] if p["id"] == "nightshift_slot_seventeen")
        assert (deep["tradition"], deep["tone"], deep["difficulty"], deep["per_player"]) == ("变格", "黑汤", "深", 18)
        assert req("/api/admin/puzzles", token=ta)[0] == 403
        assert req("/api/puzzles/jade_rubbing", "DELETE", token=ta)[0] == 403
        code, r = req("/api/puzzles/jade_rubbing", token=atoken)
        assert code == 200 and r["puzzle"]["truth"]
        edited = r["puzzle"]
        edited["surface"] = "\n".join(edited["surface"])
        edited["title"] = "双鱼印修订"
        assert req("/api/puzzles/jade_rubbing", "PUT", edited, atoken)[0] == 200
        assert req("/api/puzzles/jade_rubbing", "DELETE", token=atoken)[0] == 200
        assert all(p["id"] != "jade_rubbing" for p in req("/api/puzzles/catalog", token=ta)[1]["hall"])
        wp, practice_id = await connect(ta)
        await wp.send(json.dumps({"type": "tutorial", "puzzle_id": "seven_minutes"}))
        assert (await recv_until(wp, "entered"))["practice"]
        assert (await recv_until(wp, "state"))["state"]["card"]["id"] == "seven_minutes"
        await wp.send(json.dumps({"type": "ask", "text": "单人练习的异步提问"}))
        async with asyncio.timeout(8):
            while (practice := await recv_until(wp, "state"))["state"]["asks_used"] < 1:
                pass
        assert practice["state"]["history"][-1]["pid"] == practice_id
        assert practice["private"]["pending_asks"] == 0
        await wp.close()
        print("✓ 教程独立异步问答，非管理员不能读取或管理内置汤底，下架后目录移除")

        await check_guest_invites(atoken, ta, room)

        print("\n多人联机与自定义汤权限全部通过。")
        return 0
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
        for suffix in ("", "-wal", "-shm"):
            p = Path(str(tmpdb) + suffix)
            if p.exists():
                try:
                    p.unlink()
                except OSError:
                    pass


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
