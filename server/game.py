"""房间状态机（内存态，首版不做持久化）。"""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field

from . import host, puzzles, store

log = logging.getLogger("haiguitang")

# 同一个人的两次提问/猜底之间的最小间隔（秒），防连点把模型打爆
RATE_LIMIT_ASK = 1.0
RATE_LIMIT_GUESS = 2.0
RATE_LIMIT_TALK = 1.5
MAX_TALK_JUDGE = 5       # 每人每局最多主动提交几次讨论判定（省 token）
EFFICIENCY_MAX = 8       # 通关时剩余预算最多换多少效率分
MAX_PLAYERS = 10


@dataclass
class Player:
    id: str            # "u<user_id>"
    user_id: int
    name: str
    score: int = 0
    asks: int = 0
    hits: int = 0        # 钉住关键事实的次数
    best: int = 0        # 单问最高分
    best_q: str = ""     # 得分最高的那一问（排位高光）
    talk_score: int = 0      # 讨论探索分
    talk_count: int = 0      # 已被评估的讨论条数（防刷）
    ask_score: int = 0       # 提问分（不含讨论和效率）
    last_talk_at: float = 0.0
    online: bool = True
    joined: float = field(default_factory=time.time)
    offline_since: float | None = None
    role: str = "player"  # player | host
    watching: bool = False  # 在房间但不在本局里
    last_ask_at: float = 0.0
    last_guess_at: float = 0.0

    def public(self) -> dict:
        avg = round(self.score / self.asks, 2) if self.asks else 0.0
        return {
            "id": self.id,
            "user_id": self.user_id,
            "name": self.name,
            "score": self.score,
            "asks": self.asks,
            "hits": self.hits,
            "best": self.best,
            "talk_score": self.talk_score,
            "ask_score": self.ask_score,
            "avg": avg,
            "online": self.online,
            "watching": self.watching,
        }


class Room:
    def __init__(self, room_id: str):
        self.id = room_id
        self.players: dict[str, Player] = {}
        self.order: list[str] = []
        self.host_id: str | None = None
        self.puzzle: dict | None = None
        self.phase = "lobby"          # lobby | playing | revealed
        self.turn = 0
        self.asks_used = 0
        self.budget = 0
        self.confirmed: set[str] = set()
        self.history: list[dict] = []
        self.talk_log: list[dict] = []
        self.judged_talk: set[str] = set()
        self.seq = 0
        self.notice = ""
        self.started_at = 0.0
        self.hint_used: list[int] = []
        self._lock = asyncio.Lock()
        self.touched = time.time()
        self.settled = False

    # ---------- 房间管理 ----------

    def join(self, user_id: int, username: str, as_host: bool = False) -> Player:
        self.touched = time.time()
        pid = f"u{user_id}"
        # 同一个账号重连：复用座位，分数不丢
        if pid in self.players:
            p = self.players[pid]
            p.online = True
            p.offline_since = None
            if self.host_id is None or as_host:
                self._make_host(p)
            return p

        if len(self.players) >= MAX_PLAYERS:
            raise ValueError(f"房间满了（最多 {MAX_PLAYERS} 人）")

        p = Player(id=pid, user_id=user_id, name=(username or "无名").strip()[:12] or "无名")
        self.players[pid] = p
        self.order.append(pid)
        # 房主 = 在数据库里创建这个房间的人；管理员建的房也走这里
        if self.host_id is None or as_host:
            self._make_host(p)
        elif self.phase == "playing":
            self.budget += self.puzzle["per_player"]
            self._push("system", f"{p.name} 加入，预算 +{self.puzzle['per_player']} 问")
        return p

    def _make_host(self, p: Player) -> None:
        for other in self.players.values():
            other.role = "player"
        p.role = "host"
        self.host_id = p.id
        # 房主排在 order 首位，轮转从房主开始
        if p.id in self.order:
            self.order.remove(p.id)
            self.order.insert(0, p.id)
            if self.phase == "playing" and self.turn > 0:
                self.turn = 0

    def transfer_host(self, reason: str = "") -> str | None:
        """把房主交给第一个在线的人；没有在线的人则保留原房主。"""
        candidates = [pid for pid in self.order if self.players[pid].online and pid != self.host_id]
        if not candidates:
            return None
        new = self.players[candidates[0]]
        self._make_host(new)
        if reason:
            self._push("system", f"{reason}「{new.name}」现在是房主")
        return new.id

    def leave(self, pid: str, hard: bool = False) -> None:
        """hard=False 只是掉线（保留座位等重连）；hard=True 是主动退出，彻底移除。"""
        p = self.players.get(pid)
        if not p:
            return
        p.online = False
        p.offline_since = time.time()

        if hard:
            self.players.pop(pid, None)
            if pid in self.order:
                self.order.remove(pid)
            if self.phase == "playing":
                self._push("system", f"{p.name} 退出了房间")
            if self.host_id == pid:
                self.host_id = None
                if self.players:
                    self.transfer_host("房主退出，")
            if self.order and self.turn >= len(self.order):
                self.turn = 0
        else:
            if self.phase == "playing":
                self._push("system", f"{p.name} 掉线了，轮到他时自动跳过")
            # 房主掉线会让整个房间卡住，先交出去
            if self.host_id == pid:
                self.transfer_host(f"{p.name} 掉线，")

    def gc_offline(self, ttl: float = 180.0) -> None:
        """清掉长时间掉线的座位。"""
        now = time.time()
        gone = [
            pid for pid, p in self.players.items()
            if (not p.online) and p.offline_since is not None and now - p.offline_since > ttl
        ]
        for pid in gone:
            if pid == self.host_id:
                continue
            self.leave(pid, hard=True)

    def rejoin(self, pid: str) -> bool:
        p = self.players.get(pid)
        if not p:
            return False
        p.online = True
        p.offline_since = None
        return True

    def is_host(self, pid: str) -> bool:
        return self.host_id == pid

    # ---------- 开局 ----------

    def start(self, pid: str, puzzle_id: str) -> dict:
        if not self.is_host(pid):
            raise ValueError("只有房主可以选汤")
        puzzle = store.get_puzzle(puzzle_id)
        if not puzzle:
            raise ValueError("没有这碗汤")
        self.puzzle = puzzle
        self.phase = "playing"
        self.turn = 0
        self.asks_used = 0
        self.confirmed.clear()
        self.history.clear()
        self.seq = 0
        self.hint_used.clear()
        self.talk_log.clear()
        self.judged_talk.clear()
        for p in self.players.values():
            p.score = 0
            p.asks = 0
            p.hits = 0
            p.best = 0
            p.best_q = ""
            p.talk_score = 0
            p.talk_count = 0
            p.ask_score = 0
            p.last_talk_at = 0.0
            p.watching = False
        self.budget = puzzle["per_player"] * max(1, len(self.players))
        self.started_at = time.time()
        self.notice = ""
        self.settled = False
        self._push("system", f"本局《{puzzle['title']}》开始 · {puzzle['difficulty']}汤 · 全场 {self.budget} 问")
        self._push("system", "先在讨论区商量，再派人去问。讨论不花钱，觉得哪句有价值就点它右上角的「值得一判」，判过才计分。")
        return self.snapshot()

    # ---------- 回合 ----------

    def current_player_id(self) -> str | None:
        if self.phase != "playing" or not self.order:
            return None
        for _ in range(len(self.order)):
            pid = self.order[self.turn % len(self.order)]
            p = self.players[pid]
            if p.online and not p.watching:
                return pid
            self.turn += 1
        return None

    def _advance(self) -> None:
        if self.order:
            self.turn = (self.turn + 1) % len(self.order)

    def _push(self, kind: str, text: str, **extra) -> dict:
        self.seq += 1
        item = {"seq": self.seq, "kind": kind, "text": text, **extra}
        self.history.append(item)
        return item

    async def ask(self, pid: str, text: str) -> dict:
        text = (text or "").strip()
        if not text:
            raise ValueError("问题不能为空")
        if self.phase != "playing":
            raise ValueError("这一局还没开始，或者已经结束了")

        async with self._lock:
            p = self.players.get(pid)
            if p is None:
                raise ValueError("你不在这个房间")
            if p.watching:
                raise ValueError("你这一局在旁观，点「回来玩」才能提问")
            cur = self.current_player_id()
            if cur != pid:
                raise ValueError("还没轮到你")
            if self.asks_used >= self.budget:
                raise ValueError("问数已经用完了，可以直接说答案或者看汤底")

            now = time.time()
            if now - p.last_ask_at < RATE_LIMIT_ASK:
                raise ValueError("慢一点，一问一答")

            # 快照：等模型返回期间，房主可能结束本局或换了汤
            puzzle = self.puzzle
            p.last_ask_at = now
            p.asks += 1
            self.asks_used += 1

            ctx = {
                "confirmed_facts": sorted(self.confirmed),
                "recent": [
                    {"name": self._name_of(h.get("pid")), "q": h.get("q", ""), "a": h.get("a", "")}
                    for h in self.history
                    if h.get("kind") == "answer"
                ],
                "asks_used": self.asks_used,
                "budget": self.budget,
                "asker": p.name,
            }

            try:
                result = await host.judge_answer(puzzle, ctx, text)
            except Exception:  # noqa: BLE001
                # 主持人故障：不计次，也不伪装成「无关」——那会让人以为是自己问错了
                p.asks -= 1
                self.asks_used -= 1
                log.warning("judge_answer failed (room=%s, asker=%s)", self.id, p.name)
                self._push("system", "主持人没有响应，这一问不计次。稍等再问。")
                return {"item": None, "snapshot": self.snapshot()}

            if self.puzzle is not puzzle or self.phase != "playing":
                # 等待期间局面已经变了，这一问作废
                p.asks -= 1
                self.asks_used -= 1
                return {"item": None, "snapshot": self.snapshot()}

            usage = result.get("_usage") or {}
            store.log_usage(
                p.user_id,
                p.name,
                self.id,
                "ask",
                text,
                result["answer"],
                usage.get("ptok", 0),
                usage.get("ctok", 0),
            )

            gained = 0
            fresh = [f for f in result["new_facts"] if f not in self.confirmed]
            if fresh:
                self.confirmed.update(fresh)
                gained = len(fresh)
                p.hits += gained

            delta = result["score"] + gained
            p.score += delta
            p.ask_score += delta
            if result["score"] > p.best:
                p.best = result["score"]
                p.best_q = text

            item = self._push(
                "answer",
                result["answer"],
                pid=pid,
                name=p.name,
                n=self.asks_used,
                q=text,
                a=result["answer"],
                split=result["split"],
                score=result["score"],
                delta=delta,
                comment=result["comment"],
                coach=result["coach"],
                new_facts=fresh,
                repeat=result["repeat"],
            )
            self._advance()

            # 通关点齐了就揭底——不用再猜，真相已经拼出来了
            ks = puzzle.get("keystones") or [f["id"] for f in puzzle["facts"]]
            if ks and all(k in self.confirmed for k in ks):
                self._push("system", "通关点全部确认，真相拼出来了")
                self._reveal("关键点确认齐了")
            elif len(self.confirmed) == len(puzzle["facts"]):
                self.notice = "所有关键事实都问出来了，随便谁都可以直接说答案。"
            else:
                self.notice = ""

            return {"item": item, "snapshot": self.snapshot()}

    async def guess(self, pid: str, text: str) -> dict:
        text = (text or "").strip()
        if not text:
            raise ValueError("说出你的推理")
        if self.phase != "playing":
            raise ValueError("现在不能提交答案")

        async with self._lock:
            p = self.players.get(pid)
            if p is None:
                raise ValueError("你不在这个房间")
            now = time.time()
            if now - p.last_guess_at < RATE_LIMIT_GUESS:
                raise ValueError("慢一点，刚提交过")
            puzzle = self.puzzle
            p.last_guess_at = now
            try:
                verdict = await host.judge_guess(puzzle, text)
            except Exception:  # noqa: BLE001
                # 判不了就不判，不能因为主持人故障让人白扣 2 分
                log.warning("judge_guess failed (room=%s, player=%s)", self.id, p.name)
                self._push("system", "主持人没有响应，这次猜测没有计入。")
                return self.snapshot()

            if self.puzzle is not puzzle or self.phase != "playing":
                return self.snapshot()

            usage = verdict.get("_usage") or {}
            store.log_usage(
                p.user_id,
                p.name,
                self.id,
                "guess",
                text,
                "命中" if verdict["correct"] else "没中",
                usage.get("ptok", 0),
                usage.get("ctok", 0),
            )

            if verdict["correct"]:
                # 效率奖励：剩得越多，说明解得越干净
                left = max(0, self.budget - self.asks_used)
                eff = round(left / max(1, self.budget) * EFFICIENCY_MAX)
                p.score += 10 + eff
                p.ask_score += 10 + eff
                self._push(
                    "guess",
                    "命中",
                    pid=pid,
                    name=p.name,
                    guess=text,
                    correct=True,
                    hit=verdict["hit"],
                    comment=verdict["comment"],
                    eff=eff,
                )
                self._reveal("有人把汤底说破了")
            else:
                p.score = max(0, p.score - 2)
                self._push(
                    "guess",
                    "没中",
                    pid=pid,
                    name=p.name,
                    guess=text,
                    correct=False,
                    missing=verdict["missing"],
                    comment=verdict["comment"],
                )
                self._advance()

            return self.snapshot()

    async def talk(self, pid: str, text: str) -> dict:
        """讨论区发言：不占轮次、不耗预算，**也不调模型**。

        token 只花在判定上——玩家觉得某条推理值得一判，再点「提交判定」。
        """
        text = (text or "").strip()
        if not text:
            return self.snapshot()
        if self.phase != "playing":
            raise ValueError("还没开局，没什么可讨论的")
        if len(text) > 200:
            text = text[:200]

        async with self._lock:
            p = self.players.get(pid)
            if p is None:
                raise ValueError("你不在这个房间")
            now = time.time()
            if now - p.last_talk_at < RATE_LIMIT_TALK:
                raise ValueError("慢一点，刚说过一句")
            p.last_talk_at = now

            # 原样重复不拦（不花钱），只是不记入判定历史
            self._push("talk", text, pid=pid, name=p.name)
            self.talk_log.append({"name": p.name, "text": text, "pid": pid, "at": now})
            self.talk_log = self.talk_log[-20:]

        return self.snapshot()

    async def judge_talk(self, pid: str, text: str) -> dict:
        """把某条讨论提交给主持人判定，才花 token。

        每人每局最多 MAX_TALK_JUDGE 次，同一句只能判一次。
        """
        text = (text or "").strip()
        if not text:
            raise ValueError("要判哪一句？")
        if self.phase != "playing":
            raise ValueError("现在不能判定")

        p = self.players.get(pid)
        if p is None:
            raise ValueError("你不在这个房间")
        if p.talk_count >= MAX_TALK_JUDGE:
            raise ValueError(f"这一局你已经提交 {MAX_TALK_JUDGE} 次判定了")
        if text in self.judged_talk:
            raise ValueError("这句已经判过了")
        if not any(t["text"] == text and t["pid"] == pid for t in self.talk_log):
            raise ValueError("只能判自己说过的话")

        puzzle = self.puzzle
        self.judged_talk.add(text)
        ctx = {
            "confirmed_facts": sorted(self.confirmed),
            "recent_talk": [t for t in self.talk_log if t["text"] != text][-6:],
            "recent": self.history[-4:],
        }

        try:
            r = await host.judge_talk(puzzle, ctx, text, p.name)
        except Exception:  # noqa: BLE001
            log.warning("judge_talk failed (room=%s, player=%s)", self.id, p.name)
            self.judged_talk.discard(text)
            raise ValueError("主持人没响应，这次判定没算") from None

        if self.puzzle is not puzzle or self.phase != "playing":
            return self.snapshot()

        p.talk_count += 1
        usage = r.get("_usage") or {}
        store.log_usage(
            p.user_id,
            p.name,
            self.id,
            "talk",
            text,
            f"{r['score']}分",
            usage.get("ptok", 0),
            usage.get("ctok", 0),
        )

        if r["score"] > 0:
            p.talk_score += r["score"]
            p.score += r["score"]
            self._push("score", f"讨论 +{r['score']}", pid=pid, name=p.name)
        if r.get("hint"):
            self._push("coach", r["hint"], name="主持人", to=p.name)

        return self.snapshot()

    def hint(self, pid: str) -> dict:
        """花 2 问买一条方向（不给答案，只给层面）。"""
        if self.phase != "playing":
            raise ValueError("现在不能买提示")
        cost = 2
        if self.asks_used + cost > self.budget:
            raise ValueError(f"预算不够了（提示要 {cost} 问，只剩 {self.budget - self.asks_used}）")
        openers = self.puzzle.get("openers") or []
        if len(self.hint_used) >= len(openers):
            raise ValueError("方向已经全部给过了")
        idx = len(self.hint_used)
        self.hint_used.append(idx)
        self.asks_used += cost
        p = self.players[pid]
        self._push("hint", f"{p.name} 买了方向 {idx + 1}／{len(openers)}：{openers[idx]}", pid=pid, name=p.name)
        return self.snapshot()

    def pass_turn(self, pid: str) -> dict:
        if self.phase != "playing":
            raise ValueError("现在不用跳过")
        if self.current_player_id() != pid:
            raise ValueError("还没轮到你")
        p = self.players[pid]
        self._push("pass", f"{p.name} 让过")
        self._advance()
        return self.snapshot()

    def watch(self, pid: str) -> dict:
        """退出本局但留在房间：不参与轮转，不占座位，能继续看。"""
        if self.phase == "lobby":
            raise ValueError("还没开局，不用退出")
        p = self.players.get(pid)
        if p is None:
            raise ValueError("你不在这个房间")
        if p.watching:
            return self.snapshot()
        p.watching = True
        self._push("system", f"{p.name} 退出本局，留在房间旁观")
        return self.snapshot()

    def unwatch(self, pid: str) -> dict:
        p = self.players.get(pid)
        if p is None:
            raise ValueError("你不在这个房间")
        if not p.watching:
            return self.snapshot()
        if self.phase == "lobby":
            p.watching = False
            return self.snapshot()
        p.watching = False
        self._push("system", f"{p.name} 回到本局")
        return self.snapshot()

    def _settle(self) -> float:
        """本局结束结算一次：场次、总分、最佳单局、高光提问。

        只在真正结束（揭底 / 回大厅）时记一次，重复调用无效。
        中途走的玩家（asks=0 且 score=0）不记账，免得把场均拉低。

        返回本局的难度系数（每人问数 / 5），供 UI 说明折算。
        """
        if self.settled or not self.puzzle:
            return 0.0
        self.settled = True

        pp = int(self.puzzle.get("per_player") or 5)
        weight = max(0.4, min(4.0, pp / 5.0))

        for p in self.players.values():
            if p.asks <= 0 and p.score <= 0:
                continue
            try:
                store.record_round(
                    p.user_id,
                    p.score,
                    p.best_q if p.best >= 2 else "",
                    weight,
                )
            except Exception:  # noqa: BLE001
                log.exception("record_round failed user=%s room=%s", p.user_id, self.id)
        return weight

    def _reveal(self, reason: str) -> None:
        weight = self._settle()
        self.phase = "revealed"
        self.notice = reason
        if weight and abs(weight - 1.0) > 0.01:
            pp = int((self.puzzle or {}).get("per_player") or 5)
            self._push("system", f"本局每人 {pp} 问，按 {weight:.2g} 倍折算排位分")

    def reveal(self, pid: str) -> dict:
        if not self.is_host(pid):
            raise ValueError("只有房主可以揭底")
        if self.phase != "playing":
            return self.snapshot()
        self._reveal("房主揭底")
        return self.snapshot()

    def end_round(self, pid: str) -> dict:
        """房主结束本局，回大厅重新选汤。玩家和房主身份保留，本局分数清零。"""
        if not self.is_host(pid):
            raise ValueError("只有房主可以结束本局")
        if self.phase == "lobby":
            return self.snapshot()
        self._settle()
        self.phase = "lobby"
        self.puzzle = None
        self.confirmed.clear()
        self.hint_used = []
        self.asks_used = 0
        self.budget = 0
        self.turn = 0
        self.notice = ""
        self.history = []
        self.seq = 0
        for p in self.players.values():
            p.score = 0
            p.asks = 0
            p.hits = 0
            p.best = 0
            p.best_q = ""
            p.talk_score = 0
            p.talk_count = 0
            p.ask_score = 0
            p.last_talk_at = 0.0
            p.watching = False
        self._push("system", "回到大厅，重新选一碗汤")
        return self.snapshot()

    # ---------- 视图 ----------

    def _name_of(self, pid: str | None) -> str:
        if not pid:
            return "?"
        p = self.players.get(pid)
        return p.name if p else "?"

    def ranking(self) -> list[dict]:
        rows = [p.public() for p in self.players.values()]
        rows.sort(key=lambda r: (-r["score"], -r["hits"], r["asks"]))
        for i, r in enumerate(rows, 1):
            r["rank"] = i
        return rows

    def snapshot(self) -> dict:
        pz = self.puzzle
        card = puzzles.public_card(pz) if pz else None
        cur = self.current_player_id() if self.phase == "playing" else None
        board = None
        if pz:
            board = {
                "confirmed": [f["id"] for f in pz["facts"] if f["id"] in self.confirmed],
                "total": len(pz["facts"]),
                "openers": pz.get("openers", []),
                "openers_shown": self.hint_used,
            }
        return {
            "room": self.id,
            "phase": self.phase,
            "host": self.host_id,
            "card": card,
            "players": [p.public() for p in self.players.values()],
            "ranking": self.ranking(),
            "turn": cur,
            "turn_name": self._name_of(cur) if cur else None,
            "asks_used": self.asks_used,
            "budget": self.budget,
            "board": board,
            "history": self.history[-40:],
            "notice": self.notice,
            "reveal": (
                {"truth": pz["truth"], "core": pz["core"]} if (pz and self.phase == "revealed") else None
            ),
        }


class RoomRegistry:
    def __init__(self) -> None:
        self.rooms: dict[str, Room] = {}

    def get_or_create(self, room_id: str) -> Room:
        room_id = (room_id or "lobby").strip()[:24] or "lobby"
        self._sweep()
        if room_id not in self.rooms:
            self.rooms[room_id] = Room(room_id)
        return self.rooms[room_id]

    def get(self, room_id: str) -> Room | None:
        return self.rooms.get(room_id)

    def drop_if_empty(self, room_id: str) -> None:
        room = self.rooms.get(room_id)
        if room is not None and not room.players:
            self.rooms.pop(room_id, None)

    def _sweep(self) -> None:
        """清掉没人的房间和长时间没人碰的房间。"""
        now = time.time()
        for rid, room in list(self.rooms.items()):
            room.gc_offline()
            if not room.players:
                self.rooms.pop(rid, None)
            elif all(not p.online for p in room.players.values()) and now - room.touched > 3600:
                self.rooms.pop(rid, None)


registry = RoomRegistry()
