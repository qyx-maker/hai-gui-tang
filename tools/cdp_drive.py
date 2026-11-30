"""用 CDP 驱动 headless Chrome 走一遍真实对局并截图。"""
import asyncio
import base64
import json
import time
import urllib.request

import websockets

URL = f"http://127.0.0.1:8000/?name=%E8%A7%82%E5%AF%9F%E5%91%98&room=cdp{int(time.time())}"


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

        async def shot(path):
            r = await cmd("Page.captureScreenshot", format="png")
            with open(path, "wb") as f:
                f.write(base64.b64decode(r["result"]["data"]))
            print("saved", path)

        async def ev(expr):
            r = await cmd("Runtime.evaluate", expression=expr, returnByValue=True)
            return r.get("result", {}).get("result", {}).get("value")

        await cmd("Page.enable")
        await cmd("Runtime.enable")
        await cmd("Page.navigate", url=URL)
        await asyncio.sleep(4)
        print("phase elem:", await ev("document.querySelector('#lobby') && !document.querySelector('#lobby').hidden"))

        await ev("document.querySelectorAll('.pcard')[0].click()")
        await asyncio.sleep(2)
        await shot("/tmp/hgt_play.png")

        await ev(
            "(()=>{const i=document.querySelector('#askInput');i.value='对面那间屋子是空的吗？';"
            "document.querySelector('#askBtn').click();})()"
        )
        await asyncio.sleep(10)
        await shot("/tmp/hgt_answer1.png")

        await ev(
            "(()=>{const i=document.querySelector('#askInput');i.value='为什么那盏灯每天晚上都亮？';"
            "document.querySelector('#askBtn').click();})()"
        )
        await asyncio.sleep(10)
        await shot("/tmp/hgt_answer2.png")

        print("history:", await ev("document.querySelectorAll('.item').length"))

        # 用内联答案模式提交正确汤底
        await ev("document.querySelector('#guessBtn').click()")
        await asyncio.sleep(0.6)
        await ev(
            "(()=>{const i=document.querySelector('#askInput');"
            "i.value='对面是空房，灯其实是街对面广告屏映在窗玻璃上的反光，七分钟是广告循环';"
            "document.querySelector('#askBtn').click();})()"
        )
        await asyncio.sleep(14)
        await shot("/tmp/hgt_reveal.png")
        print("phase:", await ev("document.querySelector('#revealBox').hidden"))


asyncio.run(main())
