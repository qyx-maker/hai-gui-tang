"""验证管理面板：新建账号、提问后 token 用量入库、删除。

用真实管理员账号，会真调一次主持人（几分钱）。
"""
import asyncio
import base64
import json
import time
import urllib.request
from pathlib import Path

import websockets

ROOT = Path(__file__).resolve().parent.parent


def env_val(key: str) -> str:
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if line.startswith(key + "="):
            return line.split("=", 1)[1].strip()
    return ""


ADMIN = env_val("HAIGUITANG_ADMIN_USER") or "admin"
PW = env_val("HAIGUITANG_ADMIN_PASSWORD")


async def main():
    targets = json.loads(urllib.request.urlopen("http://127.0.0.1:9222/json").read())
    page = [t for t in targets if t["type"] == "page"][0]

    async with websockets.connect(page["webSocketDebuggerUrl"], max_size=40_000_000) as ws:
        mid = 0

        async def cmd(method, **params):
            nonlocal mid
            mid += 1
            await ws.send(json.dumps({"id": mid, "method": method, "params": params}))
            while True:
                m = json.loads(await ws.recv())
                if m.get("id") == mid:
                    return m

        async def ev(expr):
            r = await cmd("Runtime.evaluate", expression=expr, returnByValue=True)
            return r["result"]["result"].get("value")

        async def shot(path):
            r = await cmd("Page.captureScreenshot", format="png")
            open(path, "wb").write(base64.b64decode(r["result"]["data"]))
            print("  saved", path)

        await cmd("Page.enable")
        await cmd("Runtime.enable")
        await cmd("Page.navigate", url=f"http://127.0.0.1:8000/?t={int(time.time())}")
        await asyncio.sleep(3)

        # 没登录就登一下
        if await ev("!document.querySelector('#auth').hidden"):
            await ev(
                "(()=>{document.querySelector('#authUser').value=" + json.dumps(ADMIN) + ";"
                "document.querySelector('#authPass').value=" + json.dumps(PW) + ";"
                "document.querySelector('#authGo').click();})()"
            )
            await asyncio.sleep(2.5)

        print("注册入口已隐藏 =", await ev("document.querySelector('#tabRegister').hidden"))

        # 进房 → 选汤 → 问一句，产生真实用量
        await ev("document.querySelector('.roomcard').click()")
        await asyncio.sleep(2)
        await ev("document.querySelectorAll('.pcard')[0].click()")
        await asyncio.sleep(2)
        await ev(
            "(()=>{const i=document.querySelector('#askInput');"
            "i.value='对面那间屋子是空的吗？';"
            "document.querySelector('#askBtn').click();})()"
        )
        print("已提问，等主持人…")
        await asyncio.sleep(12)
        await shot("/tmp/m1_playing.png")

        # 刷新回列表，再进管理面板
        await ev("location.reload()")
        await asyncio.sleep(3)
        await ev("document.querySelector('#adminBtn').click()")
        await asyncio.sleep(2)
        print("管理面板 =", await ev("!document.querySelector('#admin').hidden"))
        await shot("/tmp/m2_admin_usage.png")

        # 新建账号
        newname = f"staff{int(time.time()) % 10000}"
        await ev(
            "(()=>{document.querySelector('#newUserName').value=" + json.dumps(newname) + ";"
            "document.querySelector('#newUserPass').value='staff-pass-123';"
            "document.querySelector('#createUserBtn').click();})()"
        )
        await asyncio.sleep(2)
        rows = await ev("document.querySelectorAll('#userTable .trow').length")
        print(f"新建了 {newname}，账号行数 = {rows}")
        await shot("/tmp/m3_new_user.png")

        # 点开用量明细
        await ev(
            "(()=>{const b=[...document.querySelectorAll('.linkname')]"
            ".find(x=>x.textContent==='admin'); if(b) b.click();})()"
        )
        await asyncio.sleep(1.5)
        print("用量面板可见 =", await ev("!document.querySelector('#usageDetail').hidden"))
        await shot("/tmp/m4_usage_detail.png")


asyncio.run(main())
