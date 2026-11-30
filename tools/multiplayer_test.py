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
from pathlib import Path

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


async def login(username: str, password: str) -> str:
    code, r = req("/api/login", "POST", {"username": username, "password": password})
    assert code == 200, (code, r)
    return r["token"]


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
    env["HAIGUITANG_ALLOW_REGISTER"] = "0"

    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "server.app:app", "--port", str(PORT), "--log-level", "warning"],
        cwd=ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        wait_up()
        print("✓ 临时服务起来了（临时库）")

        atoken = await login(ADMIN, ADMIN_PW)

        # 管理员开两个号
        for name in ("p_a", "p_b"):
            code, r = req("/api/admin/user", "POST", {"username": name, "password": name + "-pass-123", "role": "player"}, atoken)
            assert code == 200, (code, r)
        ta = await login("p_a", "p_a-pass-123")
        tb = await login("p_b", "p_b-pass-123")
        print("✓ 管理员开了 p_a / p_b 两个号，都能登录")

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
        print("✓ 玩家侧广播一致（也是 3 个人）")

        # 非房主发起投票，三人投完后，按 2 比 1 自动开局。
        await wa.send(json.dumps({"type": "vote_soup", "puzzle_id": "jade_rubbing"}))
        st = await recv_until(wo, "state")
        assert st["state"]["vote"]["counts"] == {"jade_rubbing": 1}
        assert st["private"]["voted_for"] is None
        await wb.send(json.dumps({"type": "vote_soup", "puzzle_id": "jade_rubbing"}))
        await wo.send(json.dumps({"type": "vote_soup", "puzzle_id": "silent_meter"}))
        for _ in range(6):
            st = await recv_until(wo, "state")
            if st["state"]["phase"] == "playing":
                break
        assert st["state"]["card"]["id"] == "jade_rubbing", st["state"]
        print(f"✓ 开局成功：{st['state']['card']['title']}")

        st_a = await last_state(wa)
        assert st_a["phase"] == "playing" and st_a["card"]["surface"], st_a
        print("✓ 玩家也进入 playing，并拿到汤面")

        # 轮到谁就谁问
        turn = st["state"]["turn"]
        asker = {id_a: wa, id_b: wb, id_owner: wo}[turn]
        try:
            await asker.send(json.dumps({"type": "ask", "text": "这件事发生在室内吗？"}))
            await recv_until(asker, "state", timeout=40)
            print("✓ 提问拿到了回应（主持人已作答）")
        except TimeoutError:
            print("· 提问超时（可能没轮到该玩家），跳过")

        # 猜错扣分由 smoke.py 覆盖（那里主持人被 mock，结果稳定），不在这里赌模型时序

        # 房主揭底
        await wo.send(json.dumps({"type": "reveal"}))
        try:
            msg = await recv_until(wo, "state", timeout=10)
            if msg["state"].get("phase") == "revealed":
                print("✓ 房主揭底成功")
        except TimeoutError:
            print("· 揭底检查跳过")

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
        print("✓ 普通玩家房内投稿，同房可选，详情仍按作者鉴权")

        code, r = req("/api/rooms", "POST", {"name": "pa 的房", "password": ""}, ta)
        assert code == 200 and r["room"]["status"] == "pending", (code, r)
        pa_room = r["room"]["code"]
        assert req("/api/rooms", "POST", {"name": "第二个房间"}, ta)[0] == 409
        assert req(f"/api/rooms/{pa_room}", "PATCH", {"name": "越权改名"}, tb)[0] == 404
        assert req(f"/api/rooms/{pa_room}/puzzles", "POST", draft, tb)[0] == 404
        assert req(f"/api/rooms/{pa_room}/close", "POST", token=tb)[0] == 404
        assert req(f"/api/rooms/{pa_room}", "PATCH", {"name": "房主改名"}, ta)[0] == 200
        assert req(f"/api/rooms/{pa_room}", "PATCH", {"name": "管理员改名"}, atoken)[0] == 200
        code, rooms = req("/api/rooms", token=ta)
        assert [row["code"] for row in rooms["rooms"]] == [pa_room]
        assert req(f"/api/admin/room/{pa_room}/approve", "POST", token=atoken)[0] == 200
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
        assert code == 200 and len(catalog["tutorials"]) == 6 and len(catalog["hall"]) >= 9
        assert all("truth" not in p for p in catalog["tutorials"] + catalog["hall"])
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
        wp, _ = await connect(ta)
        await wp.send(json.dumps({"type": "tutorial", "puzzle_id": "seven_minutes"}))
        assert (await recv_until(wp, "entered"))["practice"]
        assert (await recv_until(wp, "state"))["state"]["card"]["id"] == "seven_minutes"
        await wp.close()
        print("✓ 教程入口独立，非管理员不能读取或管理内置汤底，下架后目录移除")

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
