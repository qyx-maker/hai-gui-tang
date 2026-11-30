"""用真实管理员账号走一遍前端：登录 → 房间列表 → 建房 → 进房 → 管理面板。

密码从 .env 读，不打印。
"""
import asyncio
import base64
import json
import time
import urllib.request
from pathlib import Path

import websockets

ROOT = Path(__file__).resolve().parent.parent
URL = f"http://127.0.0.1:8000/?t={int(time.time())}"


def admin_pw() -> str:
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if line.startswith("HAIGUITANG_ADMIN_PASSWORD="):
            return line.split("=", 1)[1].strip()
    raise SystemExit("没找到管理员密码")


def who() -> str:
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if line.startswith("HAIGUITANG_ADMIN_USER="):
            return line.split("=", 1)[1].strip()
    return "admin"


async def main():
    pw = admin_pw()
    user = who()
    targets = json.loads(urllib.request.urlopen("http://127.0.0.1:9222/json").read())
    page = [t for t in targets if t["type"] == "page"][0]

    async with websockets.connect(page["webSocketDebuggerUrl"], max_size=30_000_000) as ws:
        mid = 0

        async def cmd(method, **params):
            nonlocal mid
            mid += 1
            await ws.send(json.dumps({"id": mid, "method": method, "params": params}))
            while True:
                msg = json.loads(await ws.recv())
                if msg.get("id") == mid:
                    return msg

        async def ev(expr):
            r = await cmd("Runtime.evaluate", expression=expr, returnByValue=True)
            res = r.get("result", {}).get("result", {})
            return res.get("value")

        async def shot(path):
            r = await cmd("Page.captureScreenshot", format="png")
            open(path, "wb").write(base64.b64decode(r["result"]["data"]))
            print("  saved", path)

        await cmd("Page.enable")
        await cmd("Runtime.enable")
        await cmd("Page.navigate", url=URL)
        await asyncio.sleep(3)

        print("登录页可见 =", await ev("!document.querySelector('#auth').hidden"))
        await shot("/tmp/a1_login.png")

        # 填表登录（密码不落盘、不回显）
        await ev(
            "(()=>{"
            f"document.querySelector('#authUser').value={json.dumps(user)};"
            f"document.querySelector('#authPass').value={json.dumps(pw)};"
            "document.querySelector('#authGo').click();})()"
        )
        await asyncio.sleep(2.5)
        print("进入房间列表 =", await ev("!document.querySelector('#home').hidden"))
        await shot("/tmp/a2_rooms.png")

        # 新建房间
        await ev("document.querySelector('#newRoomBtn').click()")
        await asyncio.sleep(0.4)
        name = "周五夜场"
        await ev(
            "(()=>{"
            f"document.querySelector('#roomName').value={json.dumps(name)};"
            "document.querySelector('#createRoomBtn').click();})()"
        )
        await asyncio.sleep(1.5)
        cards = await ev("document.querySelectorAll('.roomcard').length")
        print("房间卡数量 =", cards)

        # 进房
        await ev("document.querySelectorAll('.roomcard')[0].click()")
        await asyncio.sleep(2)
        print("进入游戏 =", await ev("!document.querySelector('#app').hidden"))
        await shot("/tmp/a3_game.png")

        # 回列表 → 管理面板
        await ev("document.querySelector('#leaveBtn').click()")
        await asyncio.sleep(0.4)
        await ev("document.querySelector('#leaveBtn').click()")
        await asyncio.sleep(2)
        print("回到房间列表 =", await ev("!document.querySelector('#home').hidden"))

        await ev("document.querySelector('#adminBtn').click()")
        await asyncio.sleep(2)
        print("管理面板 =", await ev("!document.querySelector('#admin').hidden"))
        await shot("/tmp/a4_admin.png")


asyncio.run(main())
