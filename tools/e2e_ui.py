"""端到端验收：真登录 → 建房 → 新前端进入房间 → 选汤开局 → 提问。

用 CDP 驱动 headless Chrome（截图 + 点 DOM），全程走真实接口，
不 mock 任何数据。运行前需后端在 127.0.0.1:8000、vite 在 5199。
"""
import asyncio, json, os, re, subprocess, sys, time, urllib.request, urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = "http://127.0.0.1:8000"
WEB = os.environ.get("E2E_WEB", "http://localhost:5199/preview/")
OUT = Path("/tmp/e2e")
OUT.mkdir(exist_ok=True)
PORT = 9333


def env_value(key: str) -> str:
    text = (ROOT / ".env").read_text() if (ROOT / ".env").exists() else ""
    m = re.search(rf"^{key}=(.*)$", text, re.M)
    return (m.group(1) if m else "").strip().strip('"').strip("'")


def api(path: str, body=None, token=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method="POST" if body is not None else "GET")
    if body is not None:
        req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        return {"__error__": e.code, "detail": e.read().decode()[:200]}


class CDP:
    def __init__(self, url):
        self.url, self.ws, self.id = url, None, 0

    async def open(self):
        import websockets
        self.ws = await websockets.connect(self.url, max_size=64 * 1024 * 1024)
        return self

    async def call(self, method, **params):
        self.id += 1
        await self.ws.send(json.dumps({"id": self.id, "method": method, "params": params}))
        while True:
            msg = json.loads(await self.ws.recv())
            if msg.get("id") == self.id:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg.get("result", {})

    async def js(self, expr):
        r = await self.call("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
        return r.get("result", {}).get("value")

    async def shot(self, name):
        r = await self.call("Page.captureScreenshot", format="png")
        import base64
        path = OUT / name
        path.write_bytes(base64.b64decode(r["data"]))
        print("  →", path)
        return path


async def main():
    user, pwd = env_value("HAIGUITANG_ADMIN_USER"), env_value("HAIGUITANG_ADMIN_PASSWORD")
    if not user or not pwd:
        sys.exit("缺少管理员账号，无法验收")
    auth = api("/api/login", {"username": user, "password": pwd})
    token = auth.get("token")
    if not token:
        sys.exit(f"登录失败 {auth}")
    print("· 管理员登录 ok")

    room = api("/api/rooms", {"name": "新版界面验收", "password": None, "mode": "classic"}, token)
    if "__error__" in room:
        rooms = api("/api/rooms", None, token)["rooms"]
        code = rooms[0]["code"] if rooms else None
        if not code:
            sys.exit(f"建房失败 {room}")
    else:
        code = room["room"]["code"]
    print("· 房间", code, room.get("message", ""))

    chrome = subprocess.Popen([
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "--headless=new", f"--remote-debugging-port={PORT}",
        "--user-data-dir=/tmp/cdp-e2e", "--window-size=1440,900",
        "--hide-scrollbars", "--no-first-run", "about:blank",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    try:
        for _ in range(40):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/version", timeout=1):
                    break
            except Exception:
                time.sleep(0.25)

        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/list") as r:
            targets = json.loads(r.read())
        page = next(t for t in targets if t["type"] == "page")
        cdp = await CDP(page["webSocketDebuggerUrl"]).open()
        await cdp.call("Page.enable")
        await cdp.call("Runtime.enable")

        await cdp.call("Page.navigate", url=WEB)
        await asyncio.sleep(2.0)
        await cdp.js(f"localStorage.setItem('hgt.token', {json.dumps(token)})")
        await cdp.call("Page.navigate", url=f"{WEB}?room={code}")
        await asyncio.sleep(3.5)

        errors = await cdp.js("JSON.stringify(window.__vueErrors || [])")
        print("· 控制台错误", errors)
        print("· 当前视图", await cdp.js("document.body.className + ' | ' + (document.querySelector('h2')?.textContent ?? '')"))
        await cdp.shot("01-room.png")

        # 选汤：打开抽取弹层 → 点第一碗
        await cdp.js("""(() => {
          const btn = [...document.querySelectorAll('button')].find(b => b.textContent.includes('抽取汤题'));
          btn?.click(); return !!btn;
        })()""")
        await asyncio.sleep(1.2)
        picked = await cdp.js("""(() => {
          const li = document.querySelector('.picklist li:not(.pick-empty)');
          if (!li) return 'none'; li.click(); return li.querySelector('b')?.textContent ?? 'ok';
          })()""")
        print("· 选中的汤", picked)
        await asyncio.sleep(0.6)
        await cdp.shot("02-picked.png")

        started = await cdp.js("""(() => {
          const btn = [...document.querySelectorAll('button')].find(b => b.textContent.includes('开始游戏'));
          if (!btn || btn.disabled) return 'disabled'; btn.click(); return 'ok';
        })()""")
        print("· 开始游戏", started)
        await asyncio.sleep(3.0)
        await cdp.shot("03-table.png")

        # 提问
        typed = await cdp.js("""(() => {
          const input = document.querySelector('.ask-bar input');
          if (!input) return 'no-input';
          const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
          setter.call(input, '死者的房门是反锁的吗？');
          input.dispatchEvent(new Event('input', { bubbles: true }));
          return input.value;
        })()""")
        print("· 输入问题", typed)
        await cdp.js("""(() => {
          const btn = [...document.querySelectorAll('.ask-actions button')].find(b => b.textContent.includes('提问'));
          btn?.click(); return !!btn;
        })()""")
        await asyncio.sleep(1.0)
        await cdp.shot("04-asking.png")
        await asyncio.sleep(9.0)
        qa = await cdp.js("document.querySelectorAll('.qalist li').length")
        print("· 问答条目数", qa)
        await cdp.shot("05-answered.png")

        # 交答：验证 guess 通道
        await cdp.js("""(() => {
          const input = document.querySelector('.ask-bar input');
          const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
          setter.call(input, '管理员举起湿纸，把两条鱼拼成了一条。');
          input.dispatchEvent(new Event('input', { bubbles: true }));
          return input.value;
        })()""")
        await cdp.js("[...document.querySelectorAll('.ask-actions button')].find(b => b.textContent.includes('提交推理'))?.click()")
        await asyncio.sleep(3.0)
        await cdp.shot("06-guess.png")
        print("· 交答后阶段", await cdp.js("document.body.innerText.match(/已揭底|进行中/g)?.join(',') ?? ''"))

        # 退出房间回大厅
        await cdp.js("[...document.querySelectorAll('button')].find(b => b.textContent.includes('退出房间'))?.click()")
        await asyncio.sleep(2.5)
        await cdp.shot("07-lobby.png")
        print("· 退出后页面", await cdp.js("document.querySelector('.title h2')?.textContent ?? document.querySelector('h2')?.textContent ?? '?'"))
        print("· 大厅房间数", await cdp.js("document.querySelectorAll('.rooms li').length"))
    finally:
        chrome.terminate()
        try:
            api(f"/api/admin/room/{code}/close", {}, token)
            print("· 已关闭测试房", code)
        except Exception as e:  # noqa: BLE001
            print("! 测试房未关闭", code, e)


asyncio.run(main())
