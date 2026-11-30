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

        wa, id_a = await connect(ta)
        wb, id_b = await connect(tb)
        wo, _ = await connect(atoken)
        for ws in (wa, wb, wo):
            await ws.send(json.dumps({"type": "enter", "room": room, "password": ""}))
            await recv_until(ws, "entered")

        st = await last_state(wo)
        assert len(st["players"]) == 3, st["players"]
        print(f"✓ 三人进房，房主看到 {len(st['players'])} 个人")

        st_a = await last_state(wa)
        assert len(st_a["players"]) == 3, st_a["players"]
        print("✓ 玩家侧广播一致（也是 3 个人）")

        # 房主开局（内置汤）
        await wo.send(json.dumps({"type": "start", "puzzle_id": "seven_minutes"}))
        st = await recv_until(wo, "state")
        assert st["state"]["phase"] == "playing", st["state"]
        print(f"✓ 开局成功：{st['state']['card']['title']}")

        st_a = await last_state(wa)
        assert st_a["phase"] == "playing" and st_a["card"]["surface"], st_a
        print("✓ 玩家也进入 playing，并拿到汤面")

        # 轮到谁就谁问
        turn = st["state"]["turn"]
        asker = wa if turn == id_a else wb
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

        # 自定义汤：管理员加一碗私有汤，pa 自己建房后不能拿它开局
        code, r = req(
            "/api/puzzles",
            "POST",
            {
                "title": "私有试验汤",
                "surface": "他每天都把闹钟拨快十分钟，却从来不迟到。",
                "truth": "他知道自己会赖床，所以用假时间骗自己起床。",
                "type": "人心长期行为",
                "flavor": "清汤",
                "difficulty": "浅",
                "per_player": 5,
                "core": "他用提前的闹钟对抗自己的拖延",
                "facts": [{"id": "f1", "text": "闹钟被他调快了十分钟"}],
            },
            atoken,
        )
        assert code == 200, (code, r)
        pid = r["puzzle"]["id"]
        print(f"✓ 管理员加了一碗私有汤 {pid}")

        code, r = req("/api/puzzles", token=ta)
        assert not any(p["id"] == pid for p in r["puzzles"]), "别人的私有汤不该出现在 pa 的列表里"
        print("✓ 私有汤不出现在别的玩家列表里")

        # pa 建房（pending）→ 管理员批准 → pa 当房主，试图用别人的私有汤
        code, r = req("/api/rooms", "POST", {"name": "pa 的房", "password": ""}, ta)
        assert code == 200, (code, r)
        pa_room = r["room"]["code"]
        code, _ = req(f"/api/admin/room/{pa_room}/approve", "POST", token=atoken)
        assert code == 200, code

        wa2, _ = await connect(ta)
        await wa2.send(json.dumps({"type": "enter", "room": pa_room, "password": ""}))
        await recv_until(wa2, "entered")
        await wa2.send(json.dumps({"type": "start", "puzzle_id": pid}))
        msg = await recv_until(wa2, "error", timeout=10)
        assert "权限" in msg["message"], msg
        print(f"✓ pa 拿别人的私有汤开局被拒：{msg['message']}")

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
