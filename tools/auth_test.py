"""端到端认证 / 权限测试。

起一个临时服务（独立端口 + 临时数据库），不碰 data/app.db。

    python3 tools/auth_test.py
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
PORT = 8123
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
        with urllib.request.urlopen(r, timeout=15) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except json.JSONDecodeError:
            return e.code, {}


def wait_up(timeout=20.0) -> None:
    end = time.time() + timeout
    while time.time() < end:
        try:
            with urllib.request.urlopen(BASE + "/healthz", timeout=2):
                return
        except Exception:  # noqa: BLE001
            time.sleep(0.2)
    raise RuntimeError("服务起不来")


async def recv_until(ws, kind: str, timeout: float = 10.0):
    end = time.time() + timeout
    while time.time() < end:
        msg = json.loads(await asyncio.wait_for(ws.recv(), timeout))
        if msg.get("type") == kind:
            return msg
    raise TimeoutError(kind)


async def main() -> int:
    tmpdb = Path(tempfile.gettempdir()) / f"hgt_test_{int(time.time())}.db"
    for suffix in ("", "-wal", "-shm"):
        p = Path(str(tmpdb) + suffix)
        if p.exists():
            p.unlink()

    env = os.environ.copy()
    env["HAIGUITANG_DB"] = str(tmpdb)
    env["HAIGUITANG_ADMIN_USER"] = ADMIN
    env["HAIGUITANG_ADMIN_PASSWORD"] = ADMIN_PW
    # 这个测试要跑"注册审核"流程，所以显式打开自助注册；
    # 生产默认是关的（只允许管理员后台开号）
    env["HAIGUITANG_ALLOW_REGISTER"] = "1"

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

        # 1. 注册
        code, r = req("/api/register", "POST", {"username": "player1", "password": "player1-pass"})
        assert code == 200 and r["user"]["status"] == "pending" and "token" not in r, (code, r)
        for username in (" player1 ", ADMIN):
            duplicate_code, duplicate = req("/api/register", "POST", {"username": username, "password": "another-pass"})
            assert duplicate_code == 409 and "用户名" in duplicate["detail"], (duplicate_code, duplicate)
        print(f"✓ 注册成功：{r['user']['status']}（等审核）")

        # 2. 未审核不能登录
        code, r = req("/api/login", "POST", {"username": "player1", "password": "player1-pass"})
        assert code == 401 and "审核" in r.get("detail", ""), (code, r)
        print(f"✓ 未审核登录被拒：{r['detail']}")

        # 3. 管理员登录
        code, r = req("/api/login", "POST", {"username": ADMIN, "password": ADMIN_PW})
        assert code == 200, (code, r)
        admin_token = r["token"]
        assert r["user"]["role"] == "admin"
        print(f"✓ 管理员登录，角色 {r['user']['role']}")

        # 4. 批准玩家
        code, ov = req("/api/admin/overview", token=admin_token)
        assert code == 200
        uid = next(u["id"] for u in ov["users"] if u["username"] == "player1")
        code, _ = req(f"/api/admin/user/{uid}/approve", "POST", token=admin_token)
        assert code == 200
        assert req(f"/api/admin/user/{uid}/reject", "POST", token=admin_token)[0] == 409
        print("✓ 管理员批准了 player1")

        # 5. 现在能登录
        code, r = req("/api/login", "POST", {"username": "player1", "password": "player1-pass"})
        assert code == 200, (code, r)
        p1_token = r["token"]
        code, pending = req("/api/register", "POST", {"username": "waiting", "password": "waiting-pass"})
        assert code == 200
        pending_action = f"/api/admin/user/{pending['user']['id']}"
        assert req(f"{pending_action}/approve", "POST", token=p1_token)[0] == 403
        assert req(f"{pending_action}/unban", "POST", token=admin_token)[0] == 409
        assert req(f"{pending_action}/ban", "POST", token=admin_token)[0] == 409
        print("✓ player1 现在能登录了")

        # 6. 普通玩家建房 → pending
        code, r = req("/api/rooms", "POST", {"name": "玩家的房", "password": ""}, p1_token)
        assert code == 200, (code, r)
        room_code = r["room"]["code"]
        assert r["room"]["status"] == "pending"
        print(f"✓ 玩家建房进待审：{room_code}（{r['message']}）")

        # 7. 未批准进不去
        ws = await websockets.connect(f"{WSURL}?token={p1_token}")
        await recv_until(ws, "hello")
        await ws.send(json.dumps({"type": "enter", "room": room_code, "password": ""}))
        msg = await recv_until(ws, "error")
        assert "批准" in msg["message"], msg
        print(f"✓ 未批准的房进不去：{msg['message']}")

        # 8. 管理员批准房间
        code, _ = req(f"/api/admin/room/{room_code}/approve", "POST", token=admin_token)
        assert code == 200

        # 9. 现在能进
        await ws.send(json.dumps({"type": "enter", "room": room_code, "password": ""}))
        msg = await recv_until(ws, "entered")
        assert msg["room"] == room_code
        print("✓ 批准后 player1 进房成功")

        # 10. 管理员也进同一个房
        aws = await websockets.connect(f"{WSURL}?token={admin_token}")
        await recv_until(aws, "hello")
        await aws.send(json.dumps({"type": "enter", "room": room_code, "password": ""}))
        await recv_until(aws, "entered")
        st = await recv_until(aws, "state")
        names = [p["name"] for p in st["state"]["players"]]
        assert "admin" in names and "player1" in names, names
        print(f"✓ 管理员也在房里：{names}")

        # 11. 踢人
        code, _ = req(f"/api/admin/kick/{uid}", "POST", token=admin_token)
        assert code == 200
        kicked = await recv_until(ws, "kicked")
        print(f"✓ 踢人生效：{kicked['message']}")

        # 12. 封禁后登录被拒 + 会话失效
        code, _ = req(f"/api/admin/user/{uid}/ban", "POST", token=admin_token)
        assert code == 200
        code, r = req("/api/login", "POST", {"username": "player1", "password": "player1-pass"})
        assert code == 401 and "封禁" in r.get("detail", ""), (code, r)
        code, _ = req("/api/me", token=p1_token)
        assert code == 401, "封禁后旧 token 应该失效"
        print(f"✓ 封禁生效：{r['detail']}，旧会话也失效了")

        # 13. 管理员直接开号（自助注册关闭时的正常路径）
        code, r = req(
            "/api/admin/user",
            "POST",
            {"username": "staff1", "password": "staff1-pass", "role": "player"},
            admin_token,
        )
        assert code == 200, (code, r)
        code, r = req("/api/login", "POST", {"username": "staff1", "password": "staff1-pass"})
        assert code == 200, (code, r)
        staff_token = r["token"]
        print("✓ 管理员直接开号：建完就能登录，不用再审")

        # 14. 后台能看到每个玩家的用量
        code, ov = req("/api/admin/overview", token=admin_token)
        staff = next(x for x in ov["users"] if x["username"] == "staff1")
        assert "calls" in staff and "tokens" in staff, staff
        print(f"✓ 后台用量字段就位（calls={staff['calls']}, tokens={staff['tokens']}）")

        # 15. 删除账号：立即登录不上，旧会话失效
        code, r = req(f"/api/admin/user/{staff['id']}", "DELETE", token=admin_token)
        assert code == 200, (code, r)
        code, _ = req("/api/login", "POST", {"username": "staff1", "password": "staff1-pass"})
        assert code == 401
        code, _ = req("/api/me", token=staff_token)
        assert code == 401, "删除后旧会话应该失效"
        print("✓ 删除账号：登录失败，旧会话也失效")

        # 16. 不能删自己
        me = next(x for x in ov["users"] if x["username"] == ADMIN)
        code, r = req(f"/api/admin/user/{me['id']}", "DELETE", token=admin_token)
        assert code == 400, (code, r)
        print(f"✓ 不能删除自己：{r.get('detail')}")

        # 17. 口令房间
        code, r = req("/api/rooms", "POST", {"name": "有口令的房", "password": "s3cret"}, admin_token)
        assert code == 200 and r["room"]["status"] == "active"
        code, rooms = req("/api/rooms", token=admin_token)
        target = next(x for x in rooms["rooms"] if x["code"] == r["room"]["code"])
        assert target["has_password"] is True

        aws2 = await websockets.connect(f"{WSURL}?token={admin_token}")
        await recv_until(aws2, "hello")
        await aws2.send(json.dumps({"type": "enter", "room": r["room"]["code"], "password": "wrong"}))
        msg = await recv_until(aws2, "error")
        assert "口令" in msg["message"], msg
        print(f"✓ 口令错了进不去：{msg['message']}")

        protected_room = r["room"]["code"]
        await aws2.send(json.dumps({"type": "enter", "room": protected_room, "password": "s3cret"}))
        proof = (await recv_until(aws2, "entered"))["resume"]
        assert len(proof) == 64
        print("✓ 口令对了能进")
        await aws2.close()

        code, login = req("/api/login", "POST", {"username": ADMIN, "password": ADMIN_PW})
        assert code == 200
        resume = {"type": "enter", "room": protected_room, "resume": proof}
        async with websockets.connect(f"{WSURL}?token={login['token']}") as other:
            await recv_until(other, "hello")
            await other.send(json.dumps(resume))
            assert (await recv_until(other, "error"))["code"] == "room_password"

        async with websockets.connect(f"{WSURL}?token={admin_token}") as rejoined:
            await recv_until(rejoined, "hello")
            await rejoined.send(json.dumps(resume))
            assert (await recv_until(rejoined, "entered"))["room"] == protected_room

        assert req(f"/api/rooms/{protected_room}", "PATCH", {"name": "有口令的房", "password": "new-s3cret"}, admin_token)[0] == 200
        async with websockets.connect(f"{WSURL}?token={admin_token}") as rejoined:
            await recv_until(rejoined, "hello")
            await rejoined.send(json.dumps(resume))
            assert (await recv_until(rejoined, "error"))["code"] == "room_password"
        print("✓ 口令房恢复绑定登录会话，改口令后旧凭证失效")

        assert req("/api/admin/settings", "PUT", {"hint_cost": 3})[0] == 401
        assert req("/api/admin/overview", token=admin_token)[1]["settings"]["hint_cost"] == 2
        for invalid in (-1, 101, True, 1.5):
            assert req("/api/admin/settings", "PUT", {"hint_cost": invalid}, admin_token)[0] == 422
        assert req("/api/admin/settings", "PUT", {"hint_cost": 3}, admin_token) == (200, {"hint_cost": 3})
        assert req("/api/admin/settings", "PUT", {"hint_cost": 0}, admin_token) == (200, {"hint_cost": 0})
        assert req("/api/admin/overview", token=admin_token)[1]["settings"]["hint_cost"] == 0
        print("✓ 管理员可设置方向费用并重新读取，非法价格和未登录请求被拒绝")

        code, friend = req("/api/admin/user", "POST", {"username": "friend1", "password": "friend-pass-123"}, admin_token)
        assert code == 200
        friend_id = friend["id"]
        friend_token = req("/api/login", "POST", {"username": "friend1", "password": "friend-pass-123"})[1]["token"]
        admin_id = login["user"]["id"]
        assert req("/api/friends")[0] == 401
        assert req("/api/friends", "POST", {"username": "admin"}, admin_token)[0] == 400
        assert req("/api/friends", "POST", {"username": "friend1"}, admin_token)[0] == 201
        assert req("/api/friends", "POST", {"username": "admin"}, friend_token)[0] == 409
        assert req(f"/api/friends/{friend_id}/accept", "POST", token=admin_token)[0] == 404
        assert req("/api/friends", token=friend_token)[1]["incoming"] == [{"id": admin_id, "username": "admin"}]
        assert req(f"/api/friends/{admin_id}/accept", "POST", token=friend_token)[0] == 200

        async def wait_online(expected):
            async with asyncio.timeout(4):
                while req("/api/friends", token=admin_token)[1]["friends"][0]["online"] != expected:
                    await asyncio.sleep(0.05)

        presence = f"{WSURL}/presence?token={friend_token}"
        await wait_online(False)
        async with websockets.connect(presence) as website, websockets.connect(presence):
            await wait_online(True)
            admin_users = req("/api/admin/overview", token=admin_token)[1]["users"]
            row = next(user for user in admin_users if user["id"] == friend_id)
            assert row["online"] and row["room"] is None
            await website.close()
            await wait_online(True)
            assert req("/api/logout", "POST", token=friend_token)[0] == 200
            await wait_online(False)
        assert req(f"/api/friends/{friend_id}", "DELETE", token=admin_token)[0] == 200
        assert req("/api/friends", token=admin_token)[1]["friends"] == []
        print("✓ 好友须对方接受，网页连接独立于房间，多标签和注销状态正常")

        await ws.close()
        await aws.close()

        print("\n认证与权限全部通过。")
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
                p.unlink()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
