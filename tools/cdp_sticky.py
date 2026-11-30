"""快速视觉验证：注入假历史，检查 sticky 汤面是否完全遮住下层内容。"""
import asyncio
import base64
import json
import time
import urllib.request

import websockets

URL = f"http://127.0.0.1:8000/?name=%E6%88%BF%E4%B8%BB&room=vis{int(time.time())}"

INJECT = """
(() => {
  const f = document.querySelector('#feed');
  for (let i = 0; i < 8; i++) {
    const d = document.createElement('div');
    d.className = 'item';
    const q = document.createElement('div');
    q.className = 'q';
    q.textContent = '这是一条用来测试滚动的假问答 ' + (i + 1);
    d.appendChild(q);
    f.appendChild(d);
  }
  document.querySelector('#center').scrollTop = 320;
  const s = document.querySelector('#surface');
  return JSON.stringify({
    position: getComputedStyle(s).position,
    top: Math.round(s.getBoundingClientRect().top),
    centerScroll: document.querySelector('#center').scrollTop
  });
})()
"""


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
            res = r.get("result", {}).get("result", {})
            return res.get("value"), res.get("description")

        await cmd("Page.enable")
        await cmd("Runtime.enable")
        await cmd("Page.navigate", url=URL)
        await asyncio.sleep(4)
        await ev("document.querySelectorAll('.pcard')[0].click()")
        await asyncio.sleep(2)
        val, desc = await ev(INJECT)
        print("sticky 状态:", val or desc)
        r = await cmd("Page.captureScreenshot", format="png")
        open("/tmp/sticky.png", "wb").write(base64.b64decode(r["result"]["data"]))
        print("saved /tmp/sticky.png")


asyncio.run(main())
