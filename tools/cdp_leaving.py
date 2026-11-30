"""验证「结束本局 / 退出房间」两个前端出口。"""
import asyncio
import base64
import json
import time
import urllib.request

import websockets

URL = f"http://127.0.0.1:8000/?name=%E6%88%BF%E4%B8%BB&room=exit{int(time.time())}"


async def main():
    targets = json.loads(urllib.request.urlopen("http://127.0.0.1:9222/json").read())
    page = [t for t in targets if t["type"] == "page"][0]
    async with websockets.connect(page["webSocketDebuggerUrl"], max_size=20_000_000) as ws:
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
            return r.get("result", {}).get("result", {}).get("value")

        async def shot(path):
            r = await cmd("Page.captureScreenshot", format="png")
            open(path, "wb").write(base64.b64decode(r["result"]["data"]))
            print("saved", path)

        await cmd("Page.enable")
        await cmd("Runtime.enable")
        await cmd("Page.navigate", url=URL)
        await asyncio.sleep(4)

        await ev("document.querySelectorAll('.pcard')[0].click()")
        await asyncio.sleep(2)
        print("开局后 phase lobby 隐藏 =", await ev("document.querySelector('#lobby').hidden"))
        await shot("/tmp/exit_1_playing.png")

        # 1) 结束本局 · 回大厅
        clicked = await ev(
            "(()=>{const b=[...document.querySelectorAll('#actions button')]"
            ".find(x=>x.textContent.includes('结束本局')); if(!b) return 'no-btn'; b.click(); return 'ok';})()"
        )
        print("点『结束本局』:", clicked)
        await asyncio.sleep(2)
        print("回到大厅 =", not await ev("document.querySelector('#lobby').hidden"))
        await shot("/tmp/exit_2_lobby.png")

        # 2) 退出房间：第一次变确认，第二次退出
        await ev("document.querySelector('#leaveBtn').click()")
        await asyncio.sleep(0.4)
        print("按钮文案 =", await ev("document.querySelector('#leaveBtn').textContent"))
        await ev("document.querySelector('#leaveBtn').click()")
        await asyncio.sleep(1.5)
        print("回到登录页 =", not await ev("document.querySelector('#gate').hidden"))
        await shot("/tmp/exit_3_gate.png")


asyncio.run(main())
