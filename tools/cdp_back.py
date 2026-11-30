"""验证「回房间（留在房间）」与「离开房间」两条路径。"""
import asyncio
import base64
import json
import time
import urllib.request

import websockets

URL = f"http://127.0.0.1:8000/?name=%E6%88%BF%E4%B8%BB&room=back{int(time.time())}"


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
        print("局内按钮 =", await ev("document.querySelector('#leaveBtn').textContent"))

        # 点一次 → 变成确认
        await ev("document.querySelector('#leaveBtn').click()")
        await asyncio.sleep(0.3)
        print("第一次点击后 =", await ev("document.querySelector('#leaveBtn').textContent"))
        await shot("/tmp/back_1_confirm.png")

        # 再点一次 → 回房间（不是登录页）
        await ev("document.querySelector('#leaveBtn').click()")
        await asyncio.sleep(2)
        in_lobby = not await ev("document.querySelector('#lobby').hidden")
        at_gate = not await ev("document.querySelector('#gate').hidden")
        print(f"回到大厅 = {in_lobby} / 回到登录页 = {at_gate}")
        print("大厅按钮 =", await ev("document.querySelector('#leaveBtn').textContent"))
        await shot("/tmp/back_2_lobby.png")

        # 大厅里再离开房间
        await ev("document.querySelector('#leaveBtn').click()")
        await asyncio.sleep(0.3)
        print("第二次确认文案 =", await ev("document.querySelector('#leaveBtn').textContent"))
        await ev("document.querySelector('#leaveBtn').click()")
        await asyncio.sleep(1.5)
        print("现在回登录页 =", not await ev("document.querySelector('#gate').hidden"))
        await shot("/tmp/back_3_gate.png")


asyncio.run(main())
