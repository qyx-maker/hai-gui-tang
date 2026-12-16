"""核心玩法回归：丢大便 / 缩壳 / 清洗 / 拍桌 / 引用提问 / 值得一判 / 组队作答 / 旁观。

两个真实账号、两条 WS 连接，打真实后端。
    .venv/bin/python tools/test_play_loop.py
"""
import asyncio, json, re, urllib.request, urllib.error
from pathlib import Path

BASE = "http://127.0.0.1:8000"
WS = "ws://127.0.0.1:8000/ws"
ROOT = Path(__file__).resolve().parent.parent
ok, bad = [], []


def env(k):
    m = re.search(rf"^{k}=(.*)$", (ROOT / ".env").read_text(), re.M)
    return (m.group(1) if m else "").strip().strip('"').strip("'")


def api(path, body=None, token=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method="POST" if body is not None else "GET")
    if body is not None:
        req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        return {"__error__": e.code, "detail": e.read().decode()[:200]}


def check(label, cond, detail=""):
    (ok if cond else bad).append((label, detail))
    print(("  PASS " if cond else "  FAIL ") + label + (f" — {detail}" if detail else ""))


class P:
    def __init__(self, token, name):
        self.token, self.name, self.state, self.priv, self.errors, self.ws = token, name, None, {}, [], None
        self.defense = {}

    async def open(self, room):
        import websockets
        self.ws = await websockets.connect(f"{WS}?token={self.token}")
        await self.ws.send(json.dumps({"type": "enter", "room": room, "password": "", "resume": ""}))
        await self.wait(lambda m: m.get("type") in ("state", "error"), 10)

    async def wait(self, pred, timeout=10):
        end = asyncio.get_event_loop().time() + timeout
        while True:
            left = end - asyncio.get_event_loop().time()
            if left <= 0:
                return None
            try:
                msg = json.loads(await asyncio.wait_for(self.ws.recv(), timeout=left))
            except asyncio.TimeoutError:
                return None
            self._absorb(msg)
            if pred(msg):
                return msg

    def _absorb(self, msg):
        if msg.get("type") == "state":
            self.state, self.priv = msg["state"], msg.get("private") or {}
        elif msg.get("type") == "prank_defense":
            self.defense = msg
        elif msg.get("type") == "error":
            self.errors.append(msg.get("message"))

    async def drain(self):
        while True:
            try:
                msg = json.loads(await asyncio.wait_for(self.ws.recv(), timeout=0.2))
            except asyncio.TimeoutError:
                return
            except Exception:  # noqa: BLE001
                return
            self._absorb(msg)

    async def act(self, **payload):
        await self.drain()
        await self.ws.send(json.dumps(payload))
        return await self.wait(lambda m: m.get("type") in ("state", "error"), 15)

    async def resync(self):
        return await self.act(type="resync")

    async def idle(self, seconds):
        """精确等待，期间照常吸收广播（不能用 1 秒一档，会超时滑出缩壳窗口）。"""
        loop = asyncio.get_event_loop()
        end = loop.time() + seconds
        while (left := end - loop.time()) > 0:
            try:
                raw = await asyncio.wait_for(self.ws.recv(), timeout=left)
            except asyncio.TimeoutError:
                return
            try:
                self._absorb(json.loads(raw))
            except Exception:  # noqa: BLE001
                pass

    async def close(self):
        if self.ws:
            await self.ws.close()


async def main():
    token = api("/api/login", {"username": env("HAIGUITANG_ADMIN_USER"),
                               "password": env("HAIGUITANG_ADMIN_PASSWORD")}).get("token")
    assert token, "管理员登录失败"

    partner, pwd = "pploop", "loop-test-2026"
    created = api("/api/admin/user", {"username": partner, "password": pwd, "role": "player"}, token)
    t2 = api("/api/login", {"username": partner, "password": pwd}).get("token")
    assert t2, f"第二个号登录失败 {created}"

    made = api("/api/rooms", {"name": "玩法回归", "password": None, "mode": "classic"}, token)
    code = made["room"]["code"] if "__error__" not in made else None
    assert code, made
    print(f"· 房间 {code}")

    a, b = P(token, "admin"), P(t2, partner)
    try:
        await a.open(code)
        await b.open(code)
        await a.resync()
        await asyncio.sleep(0.4)
        await a.resync()
        names = [p["name"] for p in a.state["players"]]
        check("两人进房", len(names) == 2, f"{names}")
        aid = next(p["id"] for p in a.state["players"] if p["name"] != partner)
        bid = next(p["id"] for p in a.state["players"] if p["name"] == partner)

        await a.act(type="prank_toggle", enabled=True)
        check("房主开启丢大便", a.state["pranks_enabled"] is True)

        pz = api(f"/api/rooms/{code}/puzzles", None, token)["puzzles"][0]
        await a.act(type="start", puzzle_id=pz["id"])
        await asyncio.sleep(0.8)
        await b.resync()
        check("开局", a.state["phase"] == "playing", a.state["phase"])
        pa, pb = a.priv.get("pranks"), b.priv.get("pranks")
        check("双方有丢大便额度", bool(pa) and bool(pb),
              f"A cost={pa and pa.get('throw_cost')} B cost={pb and pb.get('throw_cost')}")

        # ---------- 1. 丢 & 落地被糊 ----------
        cost = (pa or {}).get("throw_cost") or 1
        await a.act(type="prank_throw", target=bid, cost=cost, power=50)
        await b.resync()
        flights = b.state.get("prank_flights") or []
        check("飞来的大便对 B 可见", len(flights) == 1 and flights[0]["target_id"] == bid,
              f"{len(flights)} 条" + (f" duration={flights[0]['duration_ms']}ms" if flights else ""))
        duration = flights[0]["duration_ms"] if flights else 3000
        await b.idle(duration / 1000 + 1.5)
        await b.resync()
        splats = (b.priv.get("pranks") or {}).get("splats")
        check("没缩壳 → B 被糊", splats == 1, f"splats={splats}")

        # ---------- 2. 清洗 ----------
        await b.act(type="prank_wash")
        await b.resync()
        check("清水清洗清掉污渍", (b.priv.get("pranks") or {}).get("splats") == 0,
              f"splats={(b.priv.get('pranks') or {}).get('splats')}")

        # ---------- 3. 缩壳反弹 ----------
        cost = (a.priv.get("pranks") or {}).get("throw_cost") or 1
        await a.act(type="prank_throw", target=bid, cost=cost, power=30)
        await b.resync()
        f2 = (b.state.get("prank_flights") or [])
        if f2:
            # opens_ms 是相对「投掷时刻」的偏移，剩余秒 = duration - remaining
            elapsed = f2[0]["duration_ms"] - f2[0]["remaining_ms"]
            opens_in = (f2[0]["opens_ms"] - elapsed) / 1000
            await b.idle(max(0.02, opens_in + f2[0]["window_ms"] / 2000))
            await b.act(type="prank_reflect", flight_id=f2[0]["id"])
            await b.idle(0.3)
            result = b.defense.get("result")
            check("缩壳有判定", result in ("reflected", "early", "late"), f"result={result}")
        else:
            check("缩壳有判定", False, "没有可见的来袭")

        # 缩壳成功会反弹回 A：两边都可能被糊，都等落地 + 冲干净
        await b.idle(3.8)
        await b.act(type="prank_wash")
        await a.idle(0.4)
        await a.act(type="prank_wash")
        await a.resync()
        await b.resync()

        # ---------- 4. 拍桌 ----------
        await b.act(type="table_slap")
        check("拍桌不报错", not any("拍" in e or "桌" in e for e in b.errors[-1:]), b.errors[-1] if b.errors else "ok")

        # ---------- 5. 提问 + 引用 ----------
        await a.act(type="ask", text="死者是中毒死的吗？", round_id=a.state["round_id"])
        for _ in range(30):
            if [h for h in (a.state.get("history") or []) if h.get("kind") == "answer"]:
                break
            await a.idle(1)
        answers = [h for h in (a.state.get("history") or []) if h.get("kind") == "answer"]
        check("提问拿到裁决", bool(answers), answers[-1]["a"] if answers else "无")
        assert answers
        seq = answers[-1]["seq"]

        await b.resync()
        await b.act(type="ask", text="和房门反锁有关吗？", round_id=b.state["round_id"], reply_to=seq)
        for _ in range(30):
            if len([h for h in (b.state.get("history") or []) if h.get("kind") == "answer"]) >= 2:
                break
            await b.idle(1)
        answers2 = [h for h in (b.state.get("history") or []) if h.get("kind") == "answer"]
        last = answers2[-1] if answers2 else {}
        check("引用提问带上原线索", (last.get("reply") or {}).get("seq") == seq,
              f"reply.seq={(last.get('reply') or {}).get('seq')} 原 seq={seq}")

        # ---------- 6. 值得一判 ----------
        await b.act(type="review_answer", seq=seq, round_id=b.state["round_id"])
        item = next((h for h in (b.state.get("history") or []) if h.get("seq") == seq), {})
        check("复核被受理", item.get("review") in ("pending", "confirmed", "corrected", "failed"),
              f"review={item.get('review')}")
        for _ in range(45):
            item = next((h for h in (b.state.get("history") or []) if h.get("seq") == seq), {})
            if item.get("review") in ("confirmed", "corrected", "failed"):
                break
            await b.idle(1)
        item = next((h for h in (b.state.get("history") or []) if h.get("seq") == seq), {})
        check("复核给出结论", item.get("review") in ("confirmed", "corrected"),
              f"review={item.get('review')} 原判={item.get('original_answer')}")

        # ---------- 7. 旁观 ----------
        await b.act(type="watch")
        me_b = next(p for p in b.state["players"] if p["id"] == bid)
        check("可以旁观", me_b.get("watching") is True)
        await b.act(type="unwatch")
        me_b = next(p for p in b.state["players"] if p["id"] == bid)
        check("可以回到牌桌", me_b.get("watching") is False)

        # ---------- 8. 组队作答 ----------
        await a.act(type="group_answer", text="死者是自己在浴缸边滑倒摔死的。", teammates=[bid])
        group = a.priv.get("group_answer")
        check("共同答案已发起", bool(group), json.dumps(group, ensure_ascii=False)[:90] if group else "无")
        gid = (group or {}).get("id")
        if gid:
            await b.resync()
            await b.act(type="group_answer_reply", id=gid, accept=True)
            await a.resync()
            after = a.priv.get("group_answer")
            check("队友能接受共同作答", after != group,
                  f"reply 前={json.dumps(group, ensure_ascii=False)[:50]} 后={json.dumps(after, ensure_ascii=False)[:60]}")
    finally:
        await a.close()
        await b.close()
        api(f"/api/admin/room/{code}/close", {}, token)

    print(f"\n{len(ok)} 项通过，{len(bad)} 项失败")
    for label, detail in bad:
        print("  失败：", label, detail)
    if bad:
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
