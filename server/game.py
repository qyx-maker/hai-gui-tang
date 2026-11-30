"""房间状态机（内存态，首版不做持久化）。"""
from __future__ import annotations

import asyncio
import logging
import time
from collections import Counter
from uuid import uuid4
from dataclasses import dataclass, field

from . import host, puzzles, store
from .ranks import contribution_score

log = logging.getLogger("haiguitang")

# 同一个人的两次提问/猜底之间的最小间隔（秒），防连点把模型打爆
RATE_LIMIT_ASK = 1.0
RATE_LIMIT_GUESS = 2.0
RATE_LIMIT_TALK = 1.5
MAX_TALK_JUDGE = 5       # 每人每局最多主动提交几次讨论判定（省 token）
EFFICIENCY_MAX = 3
GROUP_ANSWER_TTL = 120
MAX_PLAYERS = 10
VOTE_SECONDS = 30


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
    solved: bool = False
    gave_up: bool = False
    has_progress: bool = False
    replay: bool = False
    personal_facts: set[str] = field(default_factory=set)
    ranked_facts: set[str] = field(default_factory=set)
    question_quality: int = 0
    completion_bonus: int = 0
    guess_feedback: str = ""

    @property
    def finished(self) -> bool:
        return self.solved or self.gave_up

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
            "solved": self.solved,
            "gave_up": self.gave_up,
        }


@dataclass
class GroupAnswer:
    id: str
    author: str
    text: str
    members: tuple[str, ...]
    confirmed: set[str]
    expires_at: float


@dataclass
class SoupVote:
    id: str
    electorate: set[str]
    expires_at: float
    ballots: dict[str, str] = field(default_factory=dict)

    def winners(self) -> list[str]:
        # 同票按候选首次获得当前选票的先后决定。
        return [puzzle_id for puzzle_id, _ in Counter(self.ballots.values()).most_common()]

    def public(self) -> dict:
        return {
            "id": self.id, "expires_at": self.expires_at, "eligible": len(self.electorate),
            "voted": len(self.ballots), "counts": dict(Counter(self.ballots.values())),
        }


class Room:
    def __init__(self, room_id: str, *, practice: bool = False):
        self.id = room_id
        self.practice = practice
        self.vote: SoupVote | None = None
        self.players: dict[str, Player] = {}
        self.order: list[str] = []
        self.host_id: str | None = None
        self.puzzle: dict | None = None
        self.round_id: str | None = None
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
        self.group_answer: GroupAnswer | None = None
        self.ranked_keys: set[str] = set()
        self.departed: dict[str, Player] = {}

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

        previous = self.departed.pop(pid, None)
        p = previous or Player(id=pid, user_id=user_id, name=(username or "无名").strip()[:12] or "无名")
        p.online = True
        p.offline_since = None
        if previous:
            p.watching = False
        self.players[pid] = p
        self.order.append(pid)
        # 房主 = 在数据库里创建这个房间的人；管理员建的房也走这里
        if self.host_id is None or as_host:
            self._make_host(p)
        if self.phase == "playing" and not previous:
            p.replay = self._already_knows(p)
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
        self._cancel_group_for(pid)

        if hard:
            self.players.pop(pid, None)
            if pid in self.order:
                self.order.remove(pid)
            if self.puzzle:
                self.departed[pid] = p
            if self.phase == "playing":
                self._push("system", f"{p.name} 退出了房间")
            if self.host_id == pid:
                self.host_id = None
                if self.players:
                    self.transfer_host("房主退出，")
            if self.order and self.turn >= len(self.order):
                self.turn = 0
            self._reveal_if_finished()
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

    def cast_vote(self, pid: str, puzzle_id: str) -> tuple[SoupVote, bool]:
        player = self.players.get(pid)
        if self.practice or self.phase != "lobby" or player is None or not player.online:
            raise ValueError("进房后才能在大厅投票")
        created = self.vote is None
        if created:
            self.vote = SoupVote(
                uuid4().hex, {p.id for p in self.players.values() if p.online}, time.time() + VOTE_SECONDS,
            )
            self.notice = ""
        vote = self.vote
        if time.time() >= vote.expires_at:
            raise ValueError("这轮投票已截止")
        if pid not in vote.electorate:
            raise ValueError("你在投票开始后进房，可以参加下一轮")
        if vote.ballots.get(pid) != puzzle_id:
            vote.ballots.pop(pid, None)
            vote.ballots[pid] = puzzle_id
        return vote, created

    def start(self, pid: str, puzzle_id: str) -> dict:
        if not self.is_host(pid):
            raise ValueError("只有房主可以选汤")
        if self.phase == "playing":
            raise ValueError("先结束当前这一局")
        if self.vote:
            raise ValueError("投票结束后会自动开局")
        puzzle = store.get_puzzle(puzzle_id)
        if not puzzle:
            raise ValueError("没有这碗汤")
        self.puzzle = puzzle
        self.round_id = uuid4().hex
        self.phase = "playing"
        self.turn = 0
        self.asks_used = 0
        self.confirmed.clear()
        self.history.clear()
        self.seq = 0
        self.hint_used.clear()
        self.talk_log.clear()
        self.judged_talk.clear()
        self.group_answer = None
        self.ranked_keys.clear()
        self.departed.clear()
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
            p.solved = False
            p.gave_up = p.has_progress = False
            p.replay = self._already_knows(p)
            p.personal_facts.clear()
            p.ranked_facts.clear()
            p.question_quality = 0
            p.completion_bonus = 0
            p.guess_feedback = ""
            p.last_ask_at = p.last_guess_at = 0.0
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
            if p.online and not p.watching and not p.finished:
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

    def active_player(self, pid: str) -> Player:
        player = self.players.get(pid)
        if self.phase != "playing" or player is None or not player.online:
            raise ValueError("现在不在对局中")
        if player.finished:
            raise ValueError("你已通关，可以旁观剩余对局" if player.solved else "你已放弃，只能旁观本局")
        if player.watching:
            raise ValueError("你正在旁观，点「回来玩」后才能参与")
        return player

    def _credit_keys(self, player: Player, keys: set[str]) -> None:
        if player.replay:
            return
        fresh = keys.intersection(puzzles.completion_keys(self.puzzle)) - self.ranked_keys
        player.ranked_facts.update(fresh)
        self.ranked_keys.update(fresh)

    def _finish_players(self, players: list[Player]) -> None:
        store.record_puzzle_reveals(self.puzzle["id"], [p.user_id for p in players], self.round_id)
        left = max(0, self.budget - self.asks_used)
        efficiency = round(left / max(1, self.budget) * EFFICIENCY_MAX)
        for player in players:
            player.solved = True
            player.completion_bonus = 2 + min(2, efficiency)
            player.score += 5 + efficiency
            player.guess_feedback = ""
            self._cancel_group_for(player.id)
        self._push("system", f"{'、'.join(p.name for p in players)} 完成该汤")
        self._reveal_if_finished()

    def _reveal_if_finished(self) -> None:
        if self.phase != "playing":
            return
        if any(p.finished for p in (*self.players.values(), *self.departed.values())) and all(
            p.finished or p.watching for p in self.players.values()
        ):
            self._reveal("本局解谜结束")

    async def ask(self, pid: str, text: str) -> dict:
        text = (text or "").strip()
        if not text:
            raise ValueError("问题不能为空")
        if len(text) > 400:
            raise ValueError("问题最多 400 字")
        if self.phase != "playing":
            raise ValueError("这一局还没开始，或者已经结束了")

        puzzle = self.puzzle
        async with self._lock:
            if self.puzzle is not puzzle:
                raise ValueError("这一局已经换汤，请重新提问")
            p = self.active_player(pid)
            cur = self.current_player_id()
            if cur != pid:
                raise ValueError("还没轮到你")
            if self.asks_used >= self.budget:
                raise ValueError("问数已经用完了，可以直接说答案或者看汤底")

            now = time.time()
            if now - p.last_ask_at < RATE_LIMIT_ASK:
                raise ValueError("慢一点，一问一答")

            # 快照：等模型返回期间，房主可能结束本局或换了汤
            p.last_ask_at = now

            ctx = {
                "confirmed_facts": sorted(self.confirmed),
                "recent": [
                    {"name": self._name_of(h.get("pid")), "q": h.get("q", ""), "a": h.get("a", "")}
                    for h in self.history
                    if h.get("kind") == "answer"
                ][-8:],
                "asks_used": self.asks_used + 1,
                "budget": self.budget,
                "asker": p.name,
            }

            try:
                result = await host.judge_answer(puzzle, ctx, text)
            except Exception:  # noqa: BLE001
                # 主持人故障：不计次，也不伪装成「无关」——那会让人以为是自己问错了
                log.warning("judge_answer failed (room=%s, asker=%s)", self.id, p.name)
                if self.puzzle is puzzle and self.phase == "playing":
                    self._push("system", "主持人没有响应，这一问不计次。稍等再问。")
                return {"item": None, "snapshot": self.snapshot()}

            if self.puzzle is not puzzle or self.phase != "playing" or self.players.get(pid) is not p or p.watching or p.finished:
                return {"item": None, "snapshot": self.snapshot()}

            matched = set(result["new_facts"]).intersection(f["id"] for f in puzzle["facts"])
            keys = puzzles.completion_keys(puzzle)
            p.personal_facts.update(matched)
            solved = bool(keys) and keys.issubset(p.personal_facts)
            usage = result.get("_usage") or {}
            store.log_usage(
                p.user_id,
                p.name,
                self.id,
                "ask",
                "（通关提问已隐藏）" if solved else text,
                result["answer"],
                usage.get("ptok", 0),
                usage.get("ctok", 0),
            )

            p.asks += 1
            p.has_progress |= bool(matched) or (not result["repeat"] and result["answer"] != "无关")
            self.asks_used += 1
            fresh = matched - self.confirmed
            if not solved:
                self.confirmed.update(fresh)
                p.hits += len(fresh)
            self._credit_keys(p, matched)
            quality = result["score"] if not result["repeat"] else 0
            p.question_quality += quality
            delta = quality + len(fresh) if not solved else quality
            p.score += delta
            p.ask_score += delta
            if not solved and quality > p.best:
                p.best = quality
                p.best_q = text

            if self.current_player_id() == pid:
                self._advance()
            if solved:
                self._finish_players([p])
                return {"item": None, "snapshot": self.snapshot()}

            item = self._push(
                "answer",
                result["answer"],
                pid=pid,
                name=p.name,
                n=self.asks_used,
                q=text,
                a=result["answer"],
                split=result["split"],
                score=quality,
                delta=delta,
                comment=result["comment"],
                coach=result["coach"],
                new_facts=sorted(fresh),
                repeat=result["repeat"],
            )
            return {"item": item, "snapshot": self.snapshot()}

    def _pending_group(self) -> GroupAnswer | None:
        proposal = self.group_answer
        if proposal and proposal.expires_at <= time.time():
            self.group_answer = None
        return self.group_answer

    def _cancel_group_for(self, pid: str) -> None:
        if self.group_answer and pid in self.group_answer.members:
            self.group_answer = None

    def propose_group_answer(self, pid: str, text: str, teammates: list[str]) -> None:
        self.active_player(pid)
        text = text.strip()
        if not text or len(text) > 1000:
            raise ValueError("请填写 1–1000 字的共同答案")
        if self._pending_group():
            raise ValueError("已有共同答案在等待确认")
        others = tuple(dict.fromkeys(member for member in teammates if member != pid))
        if not others:
            raise ValueError("至少选择一位队友")
        for member in others:
            self.active_player(member)
        self.group_answer = GroupAnswer(
            uuid4().hex, pid, text, (pid, *others), {pid},
            time.time() + GROUP_ANSWER_TTL,
        )

    async def reply_group_answer(self, pid: str, proposal_id: str, accept: bool) -> None:
        self.active_player(pid)
        proposal = self._pending_group()
        if not proposal or proposal.id != proposal_id or pid not in proposal.members:
            raise ValueError("这份共同答案已失效")
        if not accept:
            self.group_answer = None
            return
        proposal.confirmed.add(pid)
        if len(proposal.confirmed) == len(proposal.members):
            self.group_answer = None
            await self._judge_submission(proposal.text, proposal.members)

    async def guess(self, pid: str, text: str) -> dict:
        text = text.strip()
        if not text or len(text) > 1000:
            raise ValueError("请填写 1–1000 字的答案")
        await self._judge_submission(text, (pid,))
        return self.snapshot()

    async def _judge_submission(self, text: str, members: tuple[str, ...]) -> None:
        puzzle = self.puzzle
        async with self._lock:
            if self.puzzle is not puzzle:
                raise ValueError("这一局已经换汤，请重新交答")
            players = [self.active_player(member) for member in members]
            author = players[0]
            now = time.monotonic()
            if now - author.last_guess_at < RATE_LIMIT_GUESS:
                raise ValueError("慢一点，刚提交过")
            author.last_guess_at = now
            try:
                verdict = await host.judge_guess(puzzle, text)
            except Exception:  # noqa: BLE001
                log.warning("judge_guess failed (room=%s, player=%s)", self.id, author.name)
                if self.puzzle is puzzle and self.phase == "playing":
                    for player in players:
                        if not player.finished:
                            player.guess_feedback = "主持人暂时没响应，这次不计分，可以重试。"
                return

            if self.puzzle is not puzzle or self.phase != "playing" or any(
                self.players.get(p.id) is not p or p.watching or p.finished for p in players
            ):
                return

            usage = verdict.get("_usage") or {}
            keys = puzzles.completion_keys(puzzle)
            matched = set(verdict["matched"]).intersection(keys)
            correct = bool(keys) and keys <= matched
            store.log_usage(
                author.user_id, author.name, self.id, "guess", "（提交答案已隐藏）",
                "命中" if correct else "尚未通过", usage.get("ptok", 0), usage.get("ctok", 0),
            )
            if len(players) == 1:
                self._credit_keys(author, matched)
            if correct:
                self._finish_players(players)
            else:
                for player in players:
                    player.has_progress |= bool(matched)
                    player.guess_feedback = (
                        f"命中 {len(matched)}/{len(keys)} 个通关点，梳理一下因果再试。"
                    )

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
            p = self.active_player(pid)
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

        p = self.active_player(pid)
        if p.talk_count >= MAX_TALK_JUDGE:
            raise ValueError(f"这一局你已经提交 {MAX_TALK_JUDGE} 次判定了")
        if text in self.judged_talk:
            raise ValueError("这句已经判过了")
        if not any(t["text"] == text and t["pid"] == pid for t in self.talk_log):
            raise ValueError("只能判自己说过的话")

        puzzle = self.puzzle
        self.judged_talk.add(text)
        ctx = {
            "recent_talk": [t for t in self.talk_log if t["text"] != text][-6:],
            "recent": [h for h in self.history if h["kind"] == "answer"][-4:],
        }

        try:
            r = await host.judge_talk(puzzle, ctx, text, p.name)
        except Exception:  # noqa: BLE001
            log.warning("judge_talk failed (room=%s, player=%s)", self.id, p.name)
            if self.puzzle is puzzle and self.phase == "playing":
                self.judged_talk.discard(text)
            raise ValueError("主持人没响应，这次判定没算") from None

        if self.puzzle is not puzzle or self.phase != "playing" or p.finished or p.watching or self.players.get(pid) is not p:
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
            p.has_progress = True
            p.talk_score += r["score"]
            p.score += r["score"]
            self._push("score", f"讨论 +{r['score']}", pid=pid, name=p.name)
        if r.get("hint"):
            self._push("coach", r["hint"], name="主持人", to=p.name)

        return self.snapshot()

    def hint(self, pid: str) -> dict:
        """花 2 问买一条方向（不给答案，只给层面）。"""
        p = self.active_player(pid)
        if self._lock.locked():
            raise ValueError("等主持人判完再买方向")
        cost = 2
        if self.asks_used + cost > self.budget:
            raise ValueError(f"预算不够了（提示要 {cost} 问，只剩 {self.budget - self.asks_used}）")
        openers = self.puzzle.get("openers") or []
        if len(self.hint_used) >= len(openers):
            raise ValueError("方向已经全部给过了")
        idx = len(self.hint_used)
        self.hint_used.append(idx)
        self.asks_used += cost
        self._push("hint", f"{p.name} 买了方向 {idx + 1}／{len(openers)}：{openers[idx]}", pid=pid, name=p.name)
        return self.snapshot()

    def pass_turn(self, pid: str) -> dict:
        self.active_player(pid)
        if self._lock.locked():
            raise ValueError("等主持人判完再跳过")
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
        if p.finished:
            raise ValueError("你已结束本局，可以继续旁观")
        if p.watching:
            return self.snapshot()
        p.watching = True
        self._cancel_group_for(pid)
        self._push("system", f"{p.name} 退出本局，留在房间旁观")
        self._reveal_if_finished()
        return self.snapshot()

    def unwatch(self, pid: str) -> dict:
        p = self.players.get(pid)
        if p is None:
            raise ValueError("你不在这个房间")
        if p.finished:
            raise ValueError("你已结束本局，可以继续旁观")
        if not p.watching:
            return self.snapshot()
        if self.phase == "lobby":
            p.watching = False
            return self.snapshot()
        p.watching = False
        self._push("system", f"{p.name} 回到本局")
        return self.snapshot()

    def _already_knows(self, player: Player) -> bool:
        first = store.first_puzzle_reveal(player.user_id, self.puzzle["id"])
        return self.puzzle.get("owner_id") == player.user_id or (first is not None and first != self.round_id)

    def _settle(self, ranked: bool = False) -> None:
        """结算未知答案时的有效参与，提前回大厅时已通关者仍正常结算。"""
        if self.settled or not self.puzzle or self.practice:
            return
        self.settled = True

        pp = int(self.puzzle.get("per_player") or 5)
        weight = max(0.4, min(4.0, pp / 5.0))

        keys = puzzles.completion_keys(self.puzzle)
        for p in (*self.players.values(), *self.departed.values()):
            if p.asks <= 0 and p.score <= 0 and not p.ranked_facts:
                continue
            try:
                if p.gave_up or p.replay or self._already_knows(p):
                    continue
                store.record_round(
                    p.user_id,
                    p.score,
                    p.best_q if p.best >= 2 else "",
                    weight,
                    rank_score=contribution_score(
                        len(p.ranked_facts), len(keys), p.question_quality, p.talk_score, p.completion_bonus,
                    ) if ranked or p.solved else None,
                )
            except Exception:  # noqa: BLE001
                log.exception("record_round failed user=%s room=%s", p.user_id, self.id)

    def _reveal(self, reason: str) -> None:
        self._settle(ranked=True)
        self.phase = "revealed"
        self.notice = reason
        self.group_answer = None

    def give_up(self, pid: str) -> dict:
        player = self.players.get(pid)
        if self.phase != "playing" or not self.puzzle or not player or not player.online:
            raise ValueError("现在不在对局中")
        if player.finished:
            return self.snapshot()
        if not player.has_progress:
            raise ValueError("先完成一次有效推理，再放弃并查看汤底")
        store.record_puzzle_reveals(self.puzzle["id"], [player.user_id], self.round_id)
        player.gave_up = True
        player.guess_feedback = ""
        self._cancel_group_for(pid)
        self._push("system", f"{player.name} 放弃本局，留在房间旁观")
        self._reveal_if_finished()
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
        self.round_id = None
        self.group_answer = None
        self.departed.clear()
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
            p.solved = False
            p.gave_up = p.has_progress = p.replay = False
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

    def private_state(self, pid: str) -> dict:
        player = self.players[pid]
        proposal = self._pending_group()
        group = None
        if proposal and pid in proposal.members:
            group = {
                "id": proposal.id,
                "text": proposal.text,
                "author": self._name_of(proposal.author),
                "members": [self._name_of(member) for member in proposal.members],
                "confirmed": len(proposal.confirmed),
                "accepted": pid in proposal.confirmed,
                "expires_at": proposal.expires_at,
            }
        reveal = None
        if self.puzzle and player.finished:
            reveal = {"truth": self.puzzle["truth"], "core": self.puzzle["core"]}
        return {"guess_feedback": player.guess_feedback, "group_answer": group,
                "reveal": reveal, "replay": player.replay,
                "can_give_up": self.phase == "playing" and player.has_progress and not player.finished,
                "voted_for": self.vote.ballots.get(pid) if self.vote else None}

    def snapshot(self) -> dict:
        pz = self.puzzle
        card = puzzles.public_card(pz) if pz else None
        cur = self.current_player_id() if self.phase == "playing" else None
        board = None
        if pz:
            board = {
                "confirmed": [f["id"] for f in pz["facts"] if f["id"] in self.confirmed],
                "total": len(pz["facts"]),
                "openers": [
                    opener if i in self.hint_used else "" for i, opener in enumerate(pz.get("openers") or [])
                ],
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
            "vote": self.vote.public() if self.vote else None,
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
