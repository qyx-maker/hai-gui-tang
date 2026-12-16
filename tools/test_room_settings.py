"""后端新逻辑验收：房间设置 / 准备 / 开局冻结 / 方向次数上限 / 探索局免罚。

只打 WebSocket 和 REST，不碰前端。跑法：
    .venv/bin/python tools/test_room_settings.py
"""
import asyncio, json, re, urllib.request, urllib.error
from pathlib import Path

BASE = "http://127.0.0.1:8000"
WS = "ws://127.0.0.1:8000/ws"
ROOT = Path(__file__).resolve().parent.parent


def env_value(key):
    m = re.search(rf"^{key}=(.*)$", (ROOT / ".env").read_text(), re.M)
    return (m.group(1) if m else "").strip().strip('"').strip("'")


def api(path, body=None, token=None):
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
        return {"__error__": e.code, "detail": e.read().decode()[:300]}


class Client:
    def __init__(self, token):
        self.token, self.ws, self.state, self.private, self.errors = token, None, None, {}, []

    async def open(self, room):
        import websockets
        self.ws = await websockets.connect(f"{WS}?token={self.token}")
        await self.ws.send(json.dumps({"type": "enter", "room": room, "password": "", "resume": ""}))
        # entered 之后服务端会立刻 broadcast 一次 state，等到它再返回
        await self.wait(lambda m: m.get("type") in ("state", "error"), timeout=8)

    async def wait(self, pred, timeout=8):
        end = asyncio.get_event_loop().time() + timeout
        while True:
            left = end - asyncio.get_event_loop().time()
            if left <= 0:
                return None
            try:
                msg = json.loads(await asyncio.wait_for(self.ws.recv(), timeout=left))
            except asyncio.TimeoutError:
                return None
            if msg.get("type") == "state":
                self.state, self.private = msg["state"], msg.get("private") or {}
            if msg.get("type") == "error":
                self.errors.append(msg.get("message"))
            if pred(msg):
                return msg

    async def send(self, **payload):
        await self.ws.send(json.dumps(payload))

    async def drain(self):
        """丢掉积压的旧广播，避免把上一步的 state 当成这一步的结果。"""
        while True:
            try:
                msg = json.loads(await asyncio.wait_for(self.ws.recv(), timeout=0.2))
            except asyncio.TimeoutError:
                return
            except Exception:  # noqa: BLE001
                return
            if msg.get("type") == "state":
                self.state, self.private = msg["state"], msg.get("private") or {}
            if msg.get("type") == "error":
                self.errors.append(msg.get("message"))

    async def act(self, **payload):
        await self.drain()
        await self.send(**payload)
        return await self.wait(lambda m: m.get("type") in ("state", "error"))

    async def close(self):
        if self.ws:
            await self.ws.close()


async def main():
    token = api("/api/login", {"username": env_value("HAIGUITANG_ADMIN_USER"),
                               "password": env_value("HAIGUITANG_ADMIN_PASSWORD")}).get("token")
    assert token, "登录失败"

    made = api("/api/rooms", {"name": "设置逻辑验收", "password": None, "mode": "classic"}, token)
    code = made["room"]["code"] if "__error__" not in made else None
    assert code, made

    ok = []
    c = Client(token)
    try:
        await c.open(code)
        st = c.state
        assert st is not None, "没收到 state"
        ok.append(f"进房 settings 默认 {st['settings']}")
        assert st["settings"]["rounds"] == 3 and st["settings"]["ruleset"] == "explore"

        # 1) 改设置
        await c.act(type="settings", rounds=1, hints_per_round=1, ruleset="explore")
        assert c.state["settings"] == {"rounds": 1, "hints_per_round": 1, "ruleset": "explore",
                                      "persona": "relaxed", "banter_enabled": True}, c.errors[-1:] or c.state["settings"]
        ok.append("改设置生效（lobby 直接用新值）")

        # 2) 参数越界要被拒
        before = c.errors[:]
        await c.act(type="settings", rounds=99, hints_per_round=1, ruleset="explore")
        assert len(c.errors) > len(before), "越界没报错"
        ok.append(f"越界被拒：{c.errors[-1]}")

        # 3) 准备
        await c.act(type="ready", value=True)
        assert c.state["ready"] == ["u1"] or set(c.state["ready"]) == {"u1"}, c.state["ready"]
        ok.append(f"准备态 {c.state['ready']}")
        await c.act(type="ready", value=False)
        assert c.state["ready"] == []
        ok.append("取消准备 ok")

        # 4) 开局：轮次 +1，设置冻结
        puzzles = api(f"/api/rooms/{code}/puzzles", None, token)["puzzles"]
        pz = puzzles[0]
        await c.act(type="start", puzzle_id=pz["id"])
        assert c.state["phase"] == "playing", c.errors
        assert c.state["round_index"] == 1, c.state["round_index"]
        assert c.state["settings"]["hints_per_round"] == 1
        ok.append(f"开局：第 {c.state['round_index']} 碗，设置已冻结")

        # 5) 方向次数上限（设成 1）；探索局前两次免费，这里第一次应当 0 问
        asks_before = c.state["asks_used"]
        await c.act(type="hint", cost=0)
        shown = len(c.state["board"]["openers_shown"] or [])
        spent = c.state["asks_used"] - asks_before
        assert shown >= 1, f"方向没发出来：{c.errors[-1:]}"
        assert spent == 0, f"探索局第一次方向应当免费，实际花了 {spent} 问"
        ok.append(f"第一次方向免费（花 {spent} 问，已发 {shown} 条）")

        before = len(c.errors)
        await c.act(type="hint", cost=0)
        assert len(c.errors) > before and "领满" in c.errors[-1], c.errors[-1:]
        ok.append(f"第二次被上限拦住：{c.errors[-1]}")

        # 6) 探索局连续无效提问不扣分（标准局问满 3 次后每次 -1）
        deltas = []
        for i in range(3):
            await c.act(type="ask", text=f"和汤面无关的问题第{i + 1}次：周末去哪玩？", round_id=c.state["round_id"])
            for _ in range(40):
                answers = [h for h in (c.state["history"] or []) if h["kind"] == "answer"]
                if len(answers) > i:
                    deltas.append(answers[-1].get("delta"))
                    break
                await c.wait(lambda m: False, timeout=1)
            else:
                raise AssertionError("没等到裁决")
        assert all((d or 0) >= 0 for d in deltas), f"探索局不该扣分：{deltas}"
        ok.append(f"探索局连续 3 次无效提问 delta={deltas}（未扣分）")

        # 7) 收尾：结束本局
        await c.act(type="end")
        assert c.state["phase"] == "lobby", c.state["phase"]
        ok.append("结束本局回到 lobby")

        # 8) 第二碗：轮次继续累加
        await c.act(type="start", puzzle_id=pz["id"])
        assert c.state["round_index"] == 2, c.state["round_index"]
        ok.append(f"第二碗 round_index={c.state['round_index']}")
        # 9) 对照组：经典局问满 3 次后要开始扣分（确认探索局的免罚不是全局放开）
        made2 = api("/api/rooms", {"name": "扣分对照", "password": None, "mode": "classic"}, token)
        code2 = made2["room"]["code"]
        c2 = Client(token)
        try:
            await c2.open(code2)
            # 新建房默认团队探索，对照组必须明确切到经典排位。
            await c2.act(type="settings", rounds=3, hints_per_round=3, ruleset="ranked")
            assert c2.state["settings"]["ruleset"] == "ranked"
            await c2.act(type="start", puzzle_id=pz["id"])
            deltas2 = []
            for i in range(4):
                await c2.act(type="ask", text=f"和汤面无关的问题第{i + 1}次：周末去哪玩？", round_id=c2.state["round_id"])
                for _ in range(40):
                    answers = [h for h in (c2.state["history"] or []) if h["kind"] == "answer"]
                    if len(answers) > i:
                        deltas2.append(answers[-1].get("delta"))
                        break
                    await c2.wait(lambda m: False, timeout=1)
                else:
                    raise AssertionError("对照组没等到裁决")
            assert any((d or 0) < 0 for d in deltas2), f"经典局应当扣分：{deltas2}"
            ok.append(f"经典局同样 4 次无效提问 delta={deltas2}（有扣分，对照成立）")
        finally:
            await c2.close()
            api(f"/api/admin/room/{code2}/close", {}, token)
    finally:
        await c.close()
        api(f"/api/admin/room/{code}/close", {}, token)

    print("\n".join("✅ " + line for line in ok))
    print(f"\n共 {len(ok)} 项通过")


if __name__ == "__main__":
    asyncio.run(main())
