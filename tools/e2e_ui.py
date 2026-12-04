"""端到端验收（全流程）：登录 → 建房 → 房间设置 → 准备 → 选汤开局
→ 提问 → 用方向（打到上限）→ 交答 → 结束 → 第二碗 → 退出。

全程走真实接口，CDP 驱动 headless Chrome，截图落在 /tmp/e2e。
    .venv/bin/python tools/e2e_ui.py
    E2E_WEB=http://127.0.0.1:8000/preview/ .venv/bin/python tools/e2e_ui.py   # 生产构建
"""
import asyncio, base64, json, os, re, subprocess, sys, time, urllib.request, urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = os.environ.get("E2E_BASE", "http://127.0.0.1:8000")
WEB = os.environ.get("E2E_WEB", "http://localhost:5199/preview/")
OUT = Path("/tmp/e2e")
OUT.mkdir(exist_ok=True)
PORT = 9333
results = []


def check(label, cond, detail=""):
    results.append((bool(cond), label, detail))
    print(("  ✅ " if cond else "  ❌ ") + label + (f" — {detail}" if detail else ""))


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
        res = r.get("result", {})
        if res.get("subtype") == "error":
            print("   ! JS 错误:", res.get("description", "")[:200])
        return res.get("value")

    async def shot(self, name):
        r = await self.call("Page.captureScreenshot", format="png")
        (OUT / name).write_bytes(base64.b64decode(r["data"]))
        print("  →", OUT / name)


async def click_text(cdp, selector, text):
    return await cdp.js(
        f"""(() => {{
          const el = [...document.querySelectorAll({json.dumps(selector)})]
            .find(b => (b.textContent || '').includes({json.dumps(text)}));
          if (!el) return 'not-found';
          el.click(); return 'ok';
        }})()"""
    )


async def type_into(cdp, selector, text):
    return await cdp.js(
        f"""(() => {{
          const el = document.querySelector({json.dumps(selector)});
          if (!el) return 'not-found';
          const proto = el.tagName === 'TEXTAREA' ? window.HTMLTextAreaElement : window.HTMLInputElement;
          Object.getOwnPropertyDescriptor(proto.prototype, 'value').set.call(el, {json.dumps(text)});
          el.dispatchEvent(new Event('input', {{ bubbles: true }}));
          return el.value;
        }})()"""
    )


async def main():
    token = api("/api/login", {"username": env_value("HAIGUITANG_ADMIN_USER"),
                               "password": env_value("HAIGUITANG_ADMIN_PASSWORD")}).get("token")
    if not token:
        sys.exit("登录失败")
    print("· 管理员登录 ok")

    made = api("/api/rooms", {"name": "全流程验收", "password": None, "mode": "classic"}, token)
    code = made["room"]["code"] if "__error__" not in made else None
    if not code:
        sys.exit(f"建房失败 {made}")
    print("· 房间", code)

    # 每次用独立的 profile：复用同一个会残留旧页面，旧连接把新连接踢成 4002
    profile = f"/tmp/cdp-e2e-{os.getpid()}-{int(time.time())}"
    chrome = subprocess.Popen([
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "--headless=new", f"--remote-debugging-port={PORT}",
        f"--user-data-dir={profile}", "--window-size=1440,900",
        "--hide-scrollbars", "--no-first-run", "about:blank",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    try:
        for _ in range(40):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/version", timeout=1)
                break
            except Exception:
                time.sleep(0.25)

        targets = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/list").read())
        page = next(t for t in targets if t["type"] == "page")
        cdp = await CDP(page["webSocketDebuggerUrl"]).open()
        await cdp.call("Page.enable")
        await cdp.call("Runtime.enable")

        # ---------- 1. 登录态注入 + 进房 ----------
        await cdp.call("Page.navigate", url=WEB)
        await asyncio.sleep(2.0)
        await cdp.js(f"localStorage.setItem('hgt.token', {json.dumps(token)})")
        await cdp.call("Page.navigate", url=f"{WEB}?room={code}")
        await asyncio.sleep(3.5)
        title = await cdp.js("document.querySelector('.room-head h2')?.textContent ?? ''")
        check("进入房间内", title == "全流程验收", title)
        await cdp.shot("01-room.png")

        # ---------- 2. 改房间设置 ----------
        await cdp.js("""(() => {
          const sels = [...document.querySelectorAll('.controls select')];
          sels[0].value = '1'; sels[0].dispatchEvent(new Event('change', {bubbles:true}));
          sels[1].value = '1'; sels[1].dispatchEvent(new Event('change', {bubbles:true}));
          sels[2].value = 'explore'; sels[2].dispatchEvent(new Event('change', {bubbles:true}));
          return sels.length;
        })()""")
        await asyncio.sleep(1.5)
        nums = await cdp.js("""(() => {
          const sels = [...document.querySelectorAll('.controls select')];
          return sels.map(s => s.value).join(',') + '|' + document.querySelector('.setting-note')?.textContent.trim();
        })()""")
        check("设置写入并回显", nums.startswith("1,1,explore") and "第 0/1 碗" in nums, nums)
        await cdp.shot("02-settings.png")

        # ---------- 3. 准备 ----------
        await click_text(cdp, "button", "准备")
        await asyncio.sleep(1.2)
        ready_txt = await cdp.js("document.querySelector('.seat-foot .tag')?.textContent.trim() ?? ''")
        btn_txt = await cdp.js("""[...document.querySelectorAll('.control .btn')].map(b=>b.textContent.trim()).join('|')""")
        note = await cdp.js("document.querySelector('.setting-note')?.textContent.trim() ?? ''")
        check("准备态生效", "已准备" in btn_txt and "全员已准备" in note, f"{btn_txt} / {note}")

        # ---------- 4. 私密开关 ----------
        before = await cdp.js("document.querySelector('.privacy .switch')?.className ?? ''")
        await cdp.js("document.querySelector('.privacy .switch')?.click()")
        await asyncio.sleep(1.5)
        after = await cdp.js("document.querySelector('.privacy .switch')?.className ?? ''")
        check("私密开关可切换", before != after, f"{before} → {after}")

        # ---------- 4b. 开启丢大便 ----------
        opened = await cdp.js("""(() => {
          const row = [...document.querySelectorAll('.privacy')].find(r => r.textContent.includes('丢大便'));
          const sw = row?.querySelector('.switch');
          if (!sw) return 'not-found';
          if (!sw.classList.contains('on')) sw.click();
          return 'ok';
        })()""")
        await asyncio.sleep(1.2)
        prank_on = await cdp.js("""[...document.querySelectorAll('.privacy')].find(r=>r.textContent.includes('丢大便'))?.querySelector('.switch')?.classList.contains('on')""")
        check("房主开启丢大便", prank_on is True, str(opened))

        # ---------- 5. 选汤开局 ----------
        await click_text(cdp, "button", "抽取汤题")
        await asyncio.sleep(1.5)
        # 悬停第一篇，右侧应出现详细汤面
        await cdp.js("""(() => {
          const li = document.querySelector('.picklist li:not(.pick-empty)');
          if (!li) return 'none';
          li.dispatchEvent(new MouseEvent('mouseenter', { bubbles: false }));
          return 'ok';
        })()""")
        await asyncio.sleep(0.8)
        detail = await cdp.js("""(() => ({
          title: document.querySelector('.pick-detail h4')?.textContent ?? '',
          lines: document.querySelectorAll('.d-surface p').length,
          tags: document.querySelectorAll('.d-tags .tag').length,
        }))()""")
        check("选汤悬停显示详情", detail["lines"] > 0 and "《" in (detail["title"] or ""),
              f'{detail["title"]} / {detail["lines"]} 段 / {detail["tags"]} 个标签')
        await cdp.shot("03a-picker-detail.png")
        picked = await cdp.js("""(() => {
          const li = document.querySelector('.picklist li:not(.pick-empty)');
          if (!li) return 'none'; li.click(); return li.querySelector('b')?.textContent ?? 'ok';
        })()""")
        check("选中汤题", picked not in ("none", None), picked)
        await asyncio.sleep(0.8)
        await cdp.shot("03-picked.png")

        await click_text(cdp, "button", "开始游戏")
        await asyncio.sleep(3.0)
        table = await cdp.js("""(() => ({
          round: [...document.querySelectorAll('.meta .tag')].map(t=>t.textContent.trim()).join('|'),
          qa: document.querySelectorAll('.qalist li:not(.qa-empty)').length,
          hintBtn: [...document.querySelectorAll('.ask-actions button')].map(b=>b.textContent.trim()).join('|'),
        }))()""")
        check("进入推理桌", "第 1/1 碗" in (table["round"] or ""), table["round"])
        actions = await cdp.js("""[...document.querySelectorAll('.side-actions .mini-act')].map(b=>b.textContent.trim()).join(' | ')""")
        check("推理桌出现互动按钮", "丢大便" in (actions or "") and "拍桌" in (actions or ""), actions)
        await cdp.shot("04-table.png")

        # ---------- 6. 提问 ----------
        await type_into(cdp, ".ask-bar input", "死者是被人杀死的吗？")
        await click_text(cdp, ".ask-actions button", "提问")
        await asyncio.sleep(1.0)
        for _ in range(20):
            n = await cdp.js("document.querySelectorAll('.qalist li:not(.qa-empty)').length")
            if n:
                break
            await asyncio.sleep(1.0)
        qa_text = await cdp.js("document.querySelector('.qalist li:last-child .q')?.textContent.trim() ?? ''")
        check("提问进入问答记录", "被人杀死" in qa_text, qa_text)
        await cdp.shot("05-answered.png")

        # ---------- 7. 方向次数上限（设成 1） ----------
        hint_label = await cdp.js(
            """[...document.querySelectorAll('.ask-actions button')].find(b => b.textContent.includes('提示'))?.textContent.trim() ?? ''"""
        )
        asks_before = await cdp.js(
            """[...document.querySelectorAll('.meta .tag')].find(t => t.textContent.includes('问'))?.textContent.trim() ?? ''"""
        )
        await click_text(cdp, ".ask-actions button", "提示")
        await asyncio.sleep(2.0)
        first = await cdp.js("(document.querySelector('.hints li')?.textContent || '').trim().length > 4")
        asks_after = await cdp.js(
            """[...document.querySelectorAll('.meta .tag')].find(t => t.textContent.includes('问'))?.textContent.trim() ?? ''"""
        )
        check("探索局第一次方向免费",
              "免费" in (hint_label or "") and first is True and asks_before == asks_after,
              f"按钮={hint_label} 问数 {asks_before} → {asks_after}")
        await click_text(cdp, ".ask-actions button", "提示")
        await asyncio.sleep(1.5)
        toast_txt = await cdp.js("document.querySelector('.toast')?.textContent.trim() ?? ''")
        check("方向第二次被上限拦住", "领满" in (toast_txt or ""), toast_txt or "（没有 toast）")
        await cdp.shot("06-hint-limit.png")

        # ---------- 8. 交答 ----------
        await click_text(cdp, ".compose-modes button", "尝试完整通关")
        await type_into(cdp, ".ask-bar input", "管理员把两条鱼拼成了一条。")
        await click_text(cdp, ".ask-actions button", "提交完整答案")
        await asyncio.sleep(5.0)
        fb = await cdp.js("document.querySelector('.feedback')?.textContent.trim() ?? ''")
        check("交答有主持人反馈", bool(fb), fb)
        await cdp.shot("07-guess.png")

        # ---------- 9. 结束本局 → 再开一碗 ----------
        await click_text(cdp, "button", "结束本轮")
        await asyncio.sleep(2.5)
        back = await cdp.js("document.querySelector('.room-head h2')?.textContent ?? ''")
        check("结束本局回到房间", back == "全流程验收", back)

        await click_text(cdp, "button", "开始游戏")
        await asyncio.sleep(3.0)
        round2 = await cdp.js("""[...document.querySelectorAll('.meta .tag')].map(t=>t.textContent.trim()).join('|')""")
        check("第二碗轮次递增", "第 2/1 碗" in (round2 or ""), round2)
        await cdp.shot("08-round2.png")

        # ---------- 10. 退出回大厅 ----------
        await click_text(cdp, "button", "退出房间")
        await asyncio.sleep(2.5)
        lobby = await cdp.js("document.querySelector('.title h2')?.textContent ?? ''")
        check("退出后回到大厅", lobby == "房间大厅", lobby)
        await cdp.shot("09-lobby.png")
    finally:
        chrome.terminate()
        try:
            chrome.wait(timeout=8)
        except Exception:  # noqa: BLE001
            chrome.kill()
        try:
            api(f"/api/admin/room/{code}/close", {}, token)
            print("· 已关闭测试房", code)
        except Exception as e:  # noqa: BLE001
            print("! 测试房未关闭", code, e)

    passed = sum(1 for ok, _, _ in results if ok)
    print(f"\n{passed}/{len(results)} 项通过")
    if passed != len(results):
        for ok, label, detail in results:
            if not ok:
                print("  失败：", label, detail)
        sys.exit(1)


asyncio.run(main())
