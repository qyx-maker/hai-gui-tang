"""房间状态机（内存态，首版不做持久化）。"""
from __future__ import annotations

import asyncio
import logging
import random
import time
from collections import Counter
from uuid import uuid4
from dataclasses import dataclass, field

from . import film, host, puzzle_quality, puzzles, scene, store
from .awards import RoundAwards, award_events
from .banter import BanterRound
from .causal_chain import CausalChain
from .exploration import exploration_summary, table_question_key
from .library import GUIDED_ROUTE
from .ranks import contribution_breakdown

log = logging.getLogger("haiguitang")

# 同一个人的两次提问/猜底之间的最小间隔（秒），防连点把模型打爆
RATE_LIMIT_ASK = 1.0
RATE_LIMIT_GUESS = 2.0
RATE_LIMIT_TALK = 1.5
RATE_LIMIT_ROOM_TALK = 1.0
ROOM_CHAT_LIMIT = 40
MAX_TALK_JUDGE = 5       # 每人每局最多主动提交几次讨论判定（省 token）
MAX_DISCUSSION_REFS = 3
MAX_ASSIST_SCORE = 2
EFFICIENCY_MAX = 5       # 通关时按剩余问数比例给的效率分上限
BUDGET_GROWTH = 0.3      # 每多一人，全场预算只增加基准的 30%（不随人数线性膨胀）
WASTE_FREE = 2           # 前两次无信息量的提问不扣分
WASTE_PENALTY = 1        # 之后每次扣 1 分
WASTE_MAX = 3            # 单局最多扣 3 分
GROUP_ANSWER_TTL = 120
MAX_PLAYERS = 10
VOTE_SECONDS = 30
MAX_PRANK_THROWS = 3
PRANK_WASH_COST = 3
PRANK_INPUT_LOCK = 60.0
TABLE_SLAP_COOLDOWN = 8.0
TABLE_FLIP_COOLDOWN = 8.0
TABLE_SLAP_PHRASES = {
    "agree": "这逻辑我服了！",
    "speak": "大家静静，我要发言了",
    "reset": "歪了歪了，重新理一理",
    "pause": "先等等，我想捋一下",
}


@dataclass
class QuestionProgress:
    text: str
    reply: dict | None = None
    surface_quote: dict | None = None
    id: str = field(default_factory=lambda: uuid4().hex)
    status: str = "pending"
    answer: str = ""
    discussion_refs: tuple[dict, ...] = ()

    def public(self) -> dict:
        row = {"id": self.id, "text": self.text, "status": self.status, "answer": self.answer}
        if self.status == "failed":
            row.update(reply=self.reply, surface_quote=self.surface_quote, discussion_refs=self.discussion_refs)
        return row


@dataclass(frozen=True)
class TheorySubmission:
    author_id: str
    author_name: str
    text: str
    round_id: str
    version: int
    submitted_at: float
    public: bool
    revises: int | None = None

    def snapshot(self, public_versions: set[int] | None = None) -> dict:
        result = vars(self).copy()
        if self.revises is None or (public_versions is not None and self.revises not in public_versions):
            result.pop("revises")
        return result


@dataclass
class TableFlip:
    until: float
    through_version: int
    card_count: int
    picked_up: bool | None = None

    def private(self) -> dict:
        return {
            "remaining_ms": max(0, round((self.until - time.monotonic()) * 1000)),
            "card_count": self.card_count,
            "picked_up": self.picked_up,
        }


@dataclass
class AnswerFit:
    version: int | None
    status: str = "pending"
    percent: int | None = None
    criteria: list[dict] = field(default_factory=list)

    def private(self) -> dict:
        data = {"version": self.version, "status": self.status}
        if self.percent is not None:
            data["percent"] = self.percent
        if self.criteria:
            data["criteria"] = self.criteria
        return data


@dataclass
class AnswerReview:
    latest_guess: str = ""
    fit: AnswerFit | None = None
    attempts: int = 0

    def can_request(self) -> bool:
        return self.attempts < 2 and (self.fit is None or self.fit.status == "unavailable")

    def private(self, round_id: str, theories: list[TheorySubmission]) -> dict | None:
        if not theories and not self.latest_guess:
            return None
        return {"round_id": round_id, "has_guess": bool(self.latest_guess),
                "can_request": self.can_request(), "result": self.fit.private() if self.fit else None}


@dataclass
class SavedSeatReview:
    reveal: dict
    theories: list[TheorySubmission]
    answer_review: AnswerReview | None = None

    def private(self, round_id: str) -> dict:
        return {"round_id": round_id, "reveal": self.reveal, "theories": [theory.snapshot() for theory in self.theories],
                "answer_fit": self.answer_review.private(round_id, self.theories) if self.answer_review else None}


@dataclass
class PreviousRound:
    round_id: str
    title: str
    puzzle: dict | None
    exploration: dict | None
    chain: dict | None
    awards: RoundAwards | None
    seats: dict[str, SavedSeatReview]

    def public(self) -> dict:
        return {"round_id": self.round_id, "title": self.title, "exploration": self.exploration,
                "chain": self.chain, "awards": self.awards.public() if self.awards else None}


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
    assist_score: int = 0
    talk_count: int = 0      # 已被评估的讨论条数（防刷）
    ask_score: int = 0       # 提问分（不含讨论和效率）
    last_talk_at: float = 0.0
    last_room_talk_at: float = 0.0
    online: bool = True
    joined: float = field(default_factory=time.time)
    offline_since: float | None = None
    role: str = "player"  # player | host
    watching: bool = False  # 在房间但不在本局里
    last_ask_at: float = 0.0
    last_guess_at: float = 0.0
    solved: bool = False
    gave_up: bool = False
    theories: list[TheorySubmission] = field(default_factory=list)
    answer_review: AnswerReview = field(default_factory=AnswerReview)
    has_progress: bool = False
    replay: bool = False
    personal_facts: set[str] = field(default_factory=set)
    ranked_facts: set[str] = field(default_factory=set)
    question_quality: int = 0
    completion_bonus: int = 0
    guess_feedback: str = ""
    ask_error: str = ""
    questions: list[QuestionProgress] = field(default_factory=list)
    play_started: float = 0.0
    play_finished: float = 0.0
    hints_taken: int = 0
    disputes: int = 0
    hint_asks: int = 0
    prank_asks: int = 0
    prank_throws: int = 0
    prank_splats: int = 0
    prank_unlock_at: float = 0.0
    shell_used: bool = False
    last_table_slap: float | None = None
    table_flip: TableFlip | None = None
    wasted: int = 0          # 没有钉住新事实、也没拿到问法分的提问次数
    chat_color: int = 0
    avatar_url: str | None = None

    @property
    def guest(self) -> bool:
        return self.user_id < 0

    @property
    def concluded(self) -> bool:
        return self.gave_up  # 兼容经典客户端及题库的旧字段

    @property
    def finished(self) -> bool:
        return self.solved or self.concluded

    def track_question(self, text: str, reply: dict | None, quote: dict | None,
                       retry_id: str | None = None, *, discussion_refs: tuple[dict, ...] = ()) -> QuestionProgress:
        if retry_id:
            prior = next((q for q in self.questions if q.id == retry_id and q.status == "failed" and q.text == text), None)
            if prior:
                prior.status = "retried"
        progress = QuestionProgress(text, reply, quote, discussion_refs=discussion_refs)
        self.questions = [q for q in self.questions[:-11] if q.status == "pending"] + self.questions[-11:] + [progress]
        return progress

    def public(self) -> dict:
        avg = round(self.score / self.asks, 2) if self.asks else 0.0
        return {
            "id": self.id,
            "user_id": self.user_id,
            "name": self.name,
            "guest": self.guest,
            "avatar_url": self.avatar_url,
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
            "concluded": self.concluded,
            "theory_submitted": any(theory.public for theory in self.theories),
            "chat_color": self.chat_color,
        }


@dataclass(eq=False)
class Question:
    player: Player
    text: str
    progress: QuestionProgress
    reply: dict | None = None
    surface_quote: dict | None = None
    observations: list[str] = field(default_factory=list)
    evidence: set[str] = field(default_factory=set)


@dataclass(eq=False)
class PrankFlight:
    id: str
    thrower: Player
    target: Player
    power: int
    duration: float
    deadline: float
    opens_at: float
    closes_at: float
    reflected: bool = False
    reflected_at: float | None = None

    def public(self) -> dict:
        launch = self.deadline - self.duration
        return {
            "id": self.id, "thrower": self.thrower.name, "target": self.target.name,
            "thrower_id": self.thrower.id, "target_id": self.target.id, "power": self.power,
            "duration_ms": round(self.duration * 1000),
            "remaining_ms": max(0, round((self.deadline - time.monotonic()) * 1000)),
            "opens_ms": round((self.opens_at - launch) * 1000),
            "window_ms": round((self.closes_at - self.opens_at) * 1000),
            "reflected_ms": round((self.reflected_at - launch) * 1000) if self.reflected_at is not None else None,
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
        self.next_cards: list[dict] = []
        self.answer_evidence: dict[int, set[str]] = {}
        self.updated_answers: set[int] = set()
        self.players: dict[str, Player] = {}
        self.order: list[str] = []
        self.host_id: str | None = None
        self.puzzle: dict | None = None
        self.round_id: str | None = None
        self.phase = "lobby"          # lobby | playing | revealed
        self.asks_used = 0
        self.budget = 0
        self.cap = 0                  # 单人提问上限，随人数和总预算重算
        self.pranks_enabled = False
        self.prank_asks = 0
        self.prank_flights: dict[str, PrankFlight] = {}
        self.pending_questions: set[Question] = set()
        self.confirmed: set[str] = set()
        self.history: list[dict] = []
        self.room_chat: list[dict] = []
        self.chat_colors: dict[str, int] = {}
        self.clue_followers: dict[int, set[str]] = {}
        self.talk_log: list[dict] = []
        self.judged_talk: set[str] = set()
        self.seq = 0
        self.notice = ""
        self.started_at = 0.0
        self.hint_used: list[int] = []
        self._lock = asyncio.Lock()
        self.broadcast_lock = asyncio.Lock()
        self.touched = time.time()
        self.settled = False
        self.guest_round = False
        self.round_results: dict[str, dict] = {}
        self.round_awards: RoundAwards | None = None
        self.full_review: dict | None = None
        self.previous_round: PreviousRound | None = None
        self.group_answer: GroupAnswer | None = None
        self.table_members: set[str] = set()
        self.consent: dict | None = None
        self.admitted: set[str] = set()
        self.visual: set[str] = set()
        self.scene: scene.Scene | None = None
        self.playback: film.Playback | None = None
        self.causal_chain: CausalChain | None = None
        self.causal_review: dict | None = None
        self.exploration_review: dict | None = None
        self.ranked_keys: set[str] = set()
        self.assist_facts: set[str] = set()
        self.credited_discussions: set[int] = set()
        self.departed: dict[str, Player] = {}
        # 房间设置（房主可改，开局冻结到 frozen）
        self.settings: dict = store.room_settings({})
        self.frozen: dict = dict(self.settings)
        self.banter_round: BanterRound | None = None
        self.round_index = 0
        self.ready: set[str] = set()
        self.free_hints_used = 0

    # ---------- 房间管理 ----------

    def apply_settings(self, settings: dict) -> None:
        """进场时把库里的设置同步进来；进行中的一局不受影响（看 frozen）。"""
        self.settings = store.room_settings(settings)

    def update_settings(self, settings: dict, pid: str) -> None:
        if not self.is_host(pid):
            raise ValueError("只有房主可以改房间设置")
        self.apply_settings(settings)
        self.touched = time.time()

    def set_ready(self, pid: str, value: bool) -> None:
        if pid not in self.players:
            raise ValueError("你不在这个房间")
        if self.phase == "playing":
            raise ValueError("已经开局了")
        if value:
            self.ready.add(pid)
        else:
            self.ready.discard(pid)
        self.touched = time.time()

    def join(self, user_id: int, username: str, as_host: bool = False) -> Player:
        self.touched = time.time()
        pid = f"u{user_id}"
        if puzzles.adult(self.puzzle) and pid not in self.admitted:
            raise ValueError("本局需提前确认强烈内容，请在下一局加入")
        # 同一个账号重连：复用座位，分数不丢
        if pid in self.players:
            p = self.players[pid]
            p.online = True
            p.offline_since = None
            if p.guest and self.phase == "playing":
                self.guest_round = True
            if not p.guest and (self.host_id is None or as_host):
                self._make_host(p)
            return p

        if len(self.players) >= MAX_PLAYERS:
            raise ValueError(f"房间满了（最多 {MAX_PLAYERS} 人）")

        previous = self.departed.pop(pid, None)
        p = previous or Player(id=pid, user_id=user_id, name=(username or "无名").strip()[:12] or "无名")
        p.chat_color = self.chat_colors.setdefault(pid, len(self.chat_colors))
        p.online = True
        p.offline_since = None
        if previous:
            p.watching = False
        self.players[pid] = p
        self.order.append(pid)
        self.ready.discard(pid)
        # 房主 = 在数据库里创建这个房间的人；管理员建的房也走这里
        if not p.guest and (self.host_id is None or as_host):
            self._make_host(p)
        if self.phase == "playing" and p.guest:
            self.guest_round = True
        if self.phase == "playing" and self.puzzle and not previous:
            p.replay = self._already_knows(p)
            p.play_started = time.time()
            self._recalc_budget()
            self._push("system", f"{p.name} 加入，全场预算调整为 {self.budget} 问，每人最多 {self.cap} 问")
        return p

    def _make_host(self, p: Player) -> None:
        for other in self.players.values():
            other.role = "player"
        p.role = "host"
        self.host_id = p.id
        # 房主排在首位，其余座位仍按加入顺序交接房主。
        if p.id in self.order:
            self.order.remove(p.id)
            self.order.insert(0, p.id)

    def transfer_host(self, reason: str = "") -> str | None:
        """把房主交给第一个在线的人；没有在线的人则保留原房主。"""
        candidates = [pid for pid in self.order if self.players[pid].online and not self.players[pid].guest and pid != self.host_id]
        if not candidates:
            return None
        new = self.players[candidates[0]]
        self._make_host(new)
        if reason:
            self._push("system", f"{reason}「{new.name}」现在是房主")
        return new.id

    def _leave_ward(self, pid: str) -> None:
        if self.scene and self.scene.ward:
            self.scene.ward.visitors.pop(pid, None)

    def leave(self, pid: str, hard: bool = False) -> None:
        """hard=False 只是掉线（保留座位等重连）；hard=True 是主动退出，彻底移除。"""
        self._leave_ward(pid)
        self.table_members.discard(pid)
        self.ready.discard(pid)
        p = self.players.get(pid)
        if not p:
            return
        p.online = False
        p.offline_since = time.time()
        self._cancel_group_for(pid)

        if hard:
            self._cancel_questions(p)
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
            self._reveal_if_finished()
        else:
            if self.phase == "playing":
                self._push("system", f"{p.name} 掉线了")
            # 在线玩家可以继续管理房间。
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

    def cast_vote(self, pid: str, puzzle_id: str, *, next_round: bool = False) -> tuple[SoupVote, bool]:
        player = self.players.get(pid)
        if self.practice or self.phase != ("revealed" if next_round else "lobby") or player is None or not player.online:
            raise ValueError("当前不能投票选汤")
        if next_round:
            candidate = next((card for card in self.next_cards if card["id"] == puzzle_id), None)
            if candidate is None:
                raise ValueError("请从本轮推荐里选一碗")
            if candidate.get("min_players", 0) > sum(p.online for p in self.players.values()):
                raise ValueError("在线人数不足，选一碗现在能开局的汤")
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

    def clear_adult_round(self):
        if puzzles.adult(self.puzzle):
            self.full_review = None
            self.previous_round = self.causal_review = self.puzzle = None
            self.exploration_review = self.round_awards = None
            self.admitted.clear()
            self.visual.clear()

    def start(self, pid: str, puzzle_id: str, *, consent=None) -> dict:
        if not self.is_host(pid):
            raise ValueError("只有房主可以选汤")
        if self.phase == "playing":
            raise ValueError("先结束当前这一局")
        if self.vote:
            raise ValueError("投票结束后会自动开局")
        puzzle = store.get_puzzle(puzzle_id)
        if not puzzle:
            raise ValueError("没有这碗汤")
        if self.consent or "复核未完成" in (puzzle.get("warnings") or []):
            raise ValueError("等待全员确认或内容复核")
        if puzzles.adult(puzzle) and (not consent or consent["yes"] != set(self.players)):
            raise ValueError("需要全员确认强烈内容")
        if self.puzzle:
            self.archive_round_review(self.puzzle["title"])
        self.archive_causal_chain()
        self.clear_adult_round()
        if puzzles.adult(puzzle):
            self.admitted = consent["yes"].copy()
            self.visual = consent["visual"].copy()
        self.puzzle = puzzle
        self.scene = scene.Scene(puzzle_id) if scene.available(puzzle) and not self.practice else None
        self.playback = film.Playback(film.REELS[puzzle_id]) if film.available(puzzle) and not self.practice else None
        self.round_id = uuid4().hex
        if not self.practice:
            self.causal_chain = CausalChain(puzzle["title"])
        self.phase = "playing"
        # 开局冻结：改设置只影响下一碗
        self.frozen = dict(self.settings)
        self._reset_banter()
        self.round_index += 1
        self.free_hints_used = 0
        self.ready.clear()
        self.guest_round = any(p.guest for p in self.players.values())
        self.asks_used = 0
        self.prank_asks = 0
        self.prank_flights.clear()
        self.pending_questions.clear()
        self.confirmed.clear()
        self.history.clear()
        self.next_cards.clear()
        self.answer_evidence.clear()
        self.updated_answers.clear()
        self.clue_followers.clear()
        self.seq = 0
        self.hint_used.clear()
        self.talk_log.clear()
        self.judged_talk.clear()
        self.group_answer = None
        self.table_members.clear()
        self.ranked_keys.clear()
        self.assist_facts.clear()
        self.credited_discussions.clear()
        self.departed.clear()
        self.started_at = time.time()
        for p in self.players.values():
            p.play_started = self.started_at
            p.play_finished = 0.0
            p.hints_taken = p.disputes = 0
            p.score = 0
            p.asks = 0
            p.hits = 0
            p.best = 0
            p.best_q = ""
            p.talk_score = 0
            p.assist_score = 0
            p.talk_count = 0
            p.ask_score = 0
            p.last_talk_at = 0.0
            p.watching = False
            p.solved = False
            p.gave_up = p.has_progress = False
            p.theories.clear()
            p.answer_review = AnswerReview()
            p.replay = self._already_knows(p)
            p.personal_facts.clear()
            p.ranked_facts.clear()
            p.question_quality = 0
            p.completion_bonus = 0
            p.guess_feedback = ""
            p.ask_error = ""
            p.questions.clear()
            p.last_ask_at = p.last_guess_at = 0.0
            p.hint_asks = p.prank_asks = p.prank_throws = p.prank_splats = 0
            p.prank_unlock_at = 0.0
            p.shell_used = False
            p.last_table_slap = None
            p.table_flip = None
            p.wasted = 0
        self.budget = 0
        self.cap = 0
        self._recalc_budget()
        self.started_at = time.time()
        self.notice = ""
        self.settled = False
        self.round_results.clear()
        self.round_awards = None
        self.full_review = None
        self.exploration_review = None
        self._push("system", f"本局《{puzzle['title']}》开始 · {puzzle['difficulty']}汤 · 全场 {self.budget} 问，每人最多 {self.cap} 问")
        self._push("system", "团队探索模式。可以一起确认线索、分享假设，随时结束个人推理。" if self.team_exploration
                   else "所有玩家都可以随时提问，主持人分别作答与记分。也可以在讨论区商量，点「值得一判」再计讨论分。")
        return self.snapshot()

    # ---------- 对局 ----------

    @property
    def asks_available(self) -> int:
        return self.budget - self.asks_used - len(self.pending_questions)

    def _pending_for(self, player: Player) -> int:
        return sum(q.player is player for q in self.pending_questions)

    def _active_count(self) -> int:
        return max(1, sum(1 for p in self.players.values() if not p.watching))

    def _recalc_budget(self) -> None:
        """按当前在场人数重算全场预算和单人上限。

        基准问数给单人用；每多一个人只增加 30% 基准，避免人一多就靠提问数量
        把答案堆出来。中途有人退出不回收已经给出的预算，只保证不再下降。
        """
        if not self.puzzle or self.phase != "playing":
            return
        n = self._active_count()
        base = max(3, int(self.puzzle.get("per_player") or 8))
        bonus = max(1, round(base * BUDGET_GROWTH))
        total = base + bonus * (n - 1)
        self.budget = max(self.budget, total)
        # 单人最多比平均多一问，防止一个人把全场问数问光。
        self.cap = max(1, -(-self.budget // n) + 1)

    def asks_available_for(self, player: Player) -> int:
        personal = self.cap - player.asks - self._pending_for(player) - player.hint_asks - player.prank_asks
        return max(0, min(self.asks_available, personal))

    def set_pranks_enabled(self, enabled: bool) -> None:
        self.pranks_enabled = enabled
        if not enabled:
            self.prank_flights.clear()
            for player in (*self.players.values(), *self.departed.values()):
                player.prank_splats = 0
                player.prank_unlock_at = 0.0

    def _prank_player(self, pid: str) -> Player:
        player = self.active_player(pid)
        if not self.pranks_enabled:
            raise ValueError("房主尚未开启丢大便")
        return player

    def _require_clean_input(self, player: Player) -> None:
        if self.phase == "playing" and self.pranks_enabled and player.prank_unlock_at > time.monotonic() and not player.finished:
            raise ValueError("输入框被糊住了，等它自动恢复或立即清洗")

    def expire_prank_input(self, player: Player, deadline: float) -> bool:
        if player.prank_unlock_at != deadline or not deadline or time.monotonic() < deadline:
            return False
        player.prank_splats = 0
        player.prank_unlock_at = 0.0
        return True

    def _spend_prank_asks(self, player: Player, cost: int) -> None:
        player.prank_asks += cost
        self.prank_asks += cost
        self.asks_used += cost

    def throw_prank(self, pid: str, target_id: str, expected_cost: int | None = None, *, power: int = 0) -> PrankFlight:
        player = self._prank_player(pid)
        if target_id == pid:
            raise ValueError("请选择其他玩家")
        target = self.active_player(target_id, allow_cooling=True)
        if target_id in self.prank_flights:
            raise ValueError("对方已有一颗来袭，等它落地或换个目标")
        if type(power) is not int or not 0 <= power <= 100:
            raise ValueError("投掷力度须在 0 至 100 之间")
        cost = player.prank_throws + 1
        if cost > MAX_PRANK_THROWS:
            raise ValueError("每局最多丢 3 次")
        if expected_cost is not None and cost != expected_cost:
            raise ValueError("投掷费用已变化，请重新确认")
        if self.asks_available_for(player) < cost:
            raise ValueError(f"这次投掷需要 {cost} 次个人问数")
        self._spend_prank_asks(player, cost)
        player.prank_throws += 1
        duration = (3400 - 10 * power) / 1000
        window = random.uniform(0.80, 1.20)
        launch = time.monotonic()
        opens = launch + random.uniform(0.90, duration - window - 0.22)
        flight = PrankFlight(uuid4().hex, player, target, power, duration, launch + duration, opens, opens + window)
        self.prank_flights[target_id] = flight
        return flight

    def reflect_prank(self, pid: str, flight_id: str) -> str:
        player = self._prank_player(pid)
        flight = self.prank_flights.get(pid)
        now = time.monotonic()
        if not flight or flight.id != flight_id or flight.target is not player or now >= flight.deadline:
            raise ValueError("这次缩壳时机已过")
        if player.shell_used:
            raise ValueError("本局已经用过缩壳")
        player.shell_used = True
        flight.reflected = flight.opens_at <= now < flight.closes_at
        if flight.reflected:
            flight.reflected_at = now
        return "reflected" if flight.reflected else "early" if now < flight.opens_at else "late"

    def land_prank(self, flight: PrankFlight) -> dict | None:
        if self.prank_flights.get(flight.target.id) is not flight or time.monotonic() < flight.deadline:
            return None
        del self.prank_flights[flight.target.id]
        source, target = (flight.target, flight.thrower) if flight.reflected else (flight.thrower, flight.target)
        if self.players.get(target.id) is not target or target.finished or target.watching:
            self._push("prank", "这次投掷落空了。")
            return None
        store.record_prank_hit(target.user_id)
        self.expire_prank_input(target, target.prank_unlock_at)
        if not target.prank_splats:
            target.prank_unlock_at = time.monotonic() + PRANK_INPUT_LOCK
        target.prank_splats += 1
        if flight.reflected:
            text = f"{source.name} 缩壳反弹，命中了 {target.name}！"
        else:
            text = f"{source.name} 丢中了 {target.name}！"
        return self._push("prank", text, pid=source.id, name=source.name, target_name=target.name, target_id=target.id,
                          action="reflect" if flight.reflected else "hit")

    def slap_table(self, pid: str, cue: object = "agree") -> dict:
        player = self.active_player(pid)
        if self.practice:
            raise ValueError("拍桌只在好友房间可用")
        if not isinstance(cue, str) or cue not in TABLE_SLAP_PHRASES:
            raise ValueError("请选择一句拍桌短语")
        now = time.monotonic()
        if player.last_table_slap is not None and now - player.last_table_slap < TABLE_SLAP_COOLDOWN:
            raise ValueError("桌子还在晃，稍等再拍")
        player.last_table_slap = now
        phrase = TABLE_SLAP_PHRASES[cue]
        return self._push("prank", f"{player.name} 拍了一下桌：「{phrase}」",
                          name=player.name, action="slap", phrase=phrase)

    def wash_prank(self, pid: str) -> dict:
        player = self._prank_player(pid)
        self.expire_prank_input(player, player.prank_unlock_at)
        if not player.prank_splats:
            raise ValueError("聊天框现在是干净的")
        if self.asks_available_for(player) < PRANK_WASH_COST:
            raise ValueError(f"清水清洗需要 {PRANK_WASH_COST} 次个人问数")
        self._spend_prank_asks(player, PRANK_WASH_COST)
        player.prank_splats = 0
        player.prank_unlock_at = 0.0
        return self._push("prank", f"{player.name} 冲干净了聊天框。", name=player.name, action="wash")

    def flip_table(self, pid: str, round_id: str | None) -> TableFlip:
        if self.practice or not self.puzzle or not self.round_id or round_id != self.round_id:
            raise ValueError("当前对局不能掀桌")
        player = self.active_player(pid)
        if player.table_flip:
            raise ValueError("每局只能掀一次自己的桌")
        count = sum(not theory.public for theory in player.theories)
        player.table_flip = TableFlip(
            time.monotonic() + TABLE_FLIP_COOLDOWN, len(player.theories), count,
            picked_up=None if count else True,
        )
        self._push("system", f"{player.name}急了，把自己的桌掀了", action="flip", pid=pid, created_at=time.time())
        return player.table_flip

    def recover_table(self, pid: str, round_id: str | None, pick_up: object) -> None:
        if not self.round_id or round_id != self.round_id or type(pick_up) is not bool:
            raise ValueError("请选择是否捡回本局的思考卡片")
        player = self.active_player(pid)
        if not player.table_flip or player.table_flip.picked_up is not None:
            raise ValueError("当前没有待捡回的卡片")
        player.table_flip.picked_up = pick_up

    def _cancel_questions(self, player: Player) -> None:
        for progress in player.questions:
            if progress.status == "pending":
                progress.status = "cancelled"
        self.pending_questions.difference_update([q for q in self.pending_questions if q.player is player])
        player.ask_error = ""

    def _push(self, kind: str, text: str, **extra) -> dict:
        self.seq += 1
        item = {"seq": self.seq, "kind": kind, "text": text, **extra}
        self.history.append(item)
        if self.banter_round and self.phase == "playing" and kind in ("talk", "answer") and not item.get("to"):
            self.banter_round.turns += 1
        return item

    def _reset_banter(self) -> None:
        enabled = self.phase == "playing" and self.frozen["banter_enabled"] and not self.practice
        self.banter_round = BanterRound() if enabled and not getattr(self, "guided_active", False) else None

    def active_player(self, pid: str, *, allow_cooling: bool = False) -> Player:
        player = self.players.get(pid)
        if self.phase != "playing" or player is None or not player.online:
            raise ValueError("现在不在对局中")
        if player.finished:
            raise ValueError("你已通关，可以旁观剩余对局" if player.solved else "你已结束个人推理，只能旁观本局")
        if player.watching:
            raise ValueError("你正在旁观，点「回来玩」后才能参与")
        if not allow_cooling and player.table_flip and time.monotonic() < player.table_flip.until:
            raise ValueError("桌子刚掀倒，先冷静一下")
        return player

    def _credit_keys(self, player: Player, keys: set[str]) -> None:
        if self.team_exploration or player.replay or player.guest:
            return
        fresh = keys.intersection(puzzles.completion_keys(self.puzzle)) - self.ranked_keys
        player.ranked_facts.update(fresh)
        self.ranked_keys.update(fresh)

    def _finish_players(self, players: list[Player]) -> None:
        store.record_puzzle_reveals(self.puzzle["id"], [p.user_id for p in players], self.round_id)
        left = max(0, self.budget - self.asks_used + self.prank_asks)
        efficiency = round(left / max(1, self.budget) * EFFICIENCY_MAX)
        for player in players:
            self._cancel_questions(player)
            self._leave_ward(player.id)
            player.solved = True
            player.play_finished = time.time()
            if not self.team_exploration:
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
            self._reveal("本桌推理已结束")

    def _message_reference(self, seq: int, *, only_answer: bool = False) -> dict:
        if self.practice or type(seq) is not int:
            raise ValueError("这条消息不能引用")
        for item in reversed(self.history):
            if item["seq"] != seq:
                continue
            if item["kind"] == "answer":
                return {key: item[key] for key in ("seq", "name", "q", "a", "split")} | {"chat_color": item.get("chat_color")}
            if item["kind"] in ("talk", "mechanism_line") and not only_answer:
                return {key: item[key] for key in ("seq", "name", "text")} | {"chat_color": item.get("chat_color")}
            break
        raise ValueError("找不到本局可引用的公开消息")

    def _discussion_references(self, reply: dict | None, requested: object) -> tuple[dict, ...]:
        if requested is None:
            requested = []
        if not isinstance(requested, list) or len(requested) > MAX_DISCUSSION_REFS or any(
            type(seq) is not int for seq in requested
        ):
            raise ValueError("每问最多引用三条讨论")
        selected = set(requested)
        if reply and "text" in reply:
            selected.add(reply["seq"])
        if not selected:
            return ()
        if self.practice or len(selected) > MAX_DISCUSSION_REFS:
            raise ValueError("当前不能引用这些讨论")

        originals = {}
        references = {}
        for item in self.history:
            if item["kind"] != "talk":
                continue
            key = table_question_key(item["text"]) or item["text"]
            original = originals.setdefault(key, item)
            if item["seq"] in selected:
                references[item["seq"]] = original
        if references.keys() != selected:
            raise ValueError("只能引用本局的公开讨论")
        return tuple(
            {key: item[key] for key in ("seq", "pid", "name", "text", "chat_color")}
            for item in {original["seq"]: original for original in references.values()}.values()
        )

    def _credit_discussion(self, question: Question, matched: set[str], repeat: bool) -> list[dict]:
        fresh = matched - self.assist_facts - self.confirmed
        self.assist_facts.update(matched)
        if not fresh or repeat or question.player.replay:
            return []
        credits = {}
        for reference in question.progress.discussion_refs:
            pid, seq = reference["pid"], reference["seq"]
            if pid == question.player.id or pid in credits or seq in self.credited_discussions:
                continue
            author = self.players.get(pid) or self.departed.get(pid)
            if not author or author.replay or author.gave_up or author.assist_score >= MAX_ASSIST_SCORE:
                continue
            author.assist_score += 1
            author.score += 1
            self.credited_discussions.add(seq)
            credits[pid] = {"pid": pid, "seq": seq, "name": author.name}
        return list(credits.values())

    def _surface_reference(self, quote: dict) -> dict:
        if self.practice or not isinstance(quote, dict):
            raise ValueError("这段汤面不能引用")
        line, text = quote.get("line"), quote.get("text")
        lines = self._room_surface()
        if type(line) is not int or not 0 <= line < len(lines) or not isinstance(text, str):
            raise ValueError("请重新选择本局的汤面段落")
        if not text.strip() or text not in lines[line]:
            raise ValueError("引用须来自本局汤面原文")
        return {"line": line, "text": text}

    def _room_surface(self) -> list[str]:
        surface = self.puzzle["surface"] if self.puzzle else []
        return surface.split("\n") if isinstance(surface, str) else surface

    def follow_clue(self, pid: str, seq: int, follow: bool, *, only_answer: bool = True) -> None:
        self.active_player(pid)
        if type(follow) is not bool:
            raise ValueError("请选择关注或取消关注")
        self._message_reference(seq, only_answer=only_answer)
        followers = self.clue_followers.setdefault(seq, set())
        if follow:
            followers.add(pid)
        else:
            followers.discard(pid)
        if not followers:
            self.clue_followers.pop(seq, None)

    def begin_question(self, pid: str, text: str, reply_to: int | None = None, surface_quote: dict | None = None,
                       retry_id: str | None = None, *, discussion_refs: object = None) -> Question:
        text = text.strip()
        if not text:
            raise ValueError("问题不能为空")
        if len(text) > 400:
            raise ValueError("问题最多 400 字")
        player = self.active_player(pid)
        self._require_clean_input(player)
        reply = self._message_reference(reply_to) if reply_to is not None else None
        discussions = self._discussion_references(reply, discussion_refs)
        quote = self._surface_reference(surface_quote) if surface_quote is not None else None
        if self.asks_available <= 0:
            if self.pending_questions:
                raise ValueError("剩余问数正在判定中，可以先讨论或交答案")
            raise ValueError("问数已经用完了，可以直接交答案")
        if self.asks_available_for(player) <= 0:
            raise ValueError("你的可用问数已用完或正在判定，可以先讨论或交答案")
        now = time.monotonic()
        if now - player.last_ask_at < RATE_LIMIT_ASK:
            raise ValueError("慢一点，两次提问至少间隔一秒")
        player.last_ask_at = now
        player.ask_error = ""
        progress = player.track_question(text, reply, quote, retry_id, discussion_refs=discussions)
        question = Question(player, text, progress, reply, quote, self._observations(),
                            set(self.scene.found) if self.scene else set())
        self.pending_questions.add(question)
        return question

    async def ask(self, pid: str, text: str) -> dict:
        item = await self.answer_question(self.begin_question(pid, text))
        return {"item": item, "snapshot": self.snapshot()}

    async def answer_question(self, question: Question) -> dict | None:
        if question not in self.pending_questions:
            return None
        puzzle = self.puzzle
        player, text = question.player, question.text
        known_at_submit = self.confirmed.copy()
        ctx = {
            "confirmed_facts": sorted(known_at_submit),
            "film_notes": question.observations,
            "persona": self.frozen.get("persona"),
            "recent": [
                {"name": h["name"], "q": h["q"], "a": h["a"], "own": h["pid"] == player.id}
                for h in self.history if h["kind"] == "answer"
            ][-8:],
            "asks_used": self.asks_used + 1,
            "budget": self.budget,
            "asker": player.name,
            "reply": question.reply,
            "discussion_refs": question.progress.discussion_refs,
            "surface_quote": question.surface_quote,
        }

        try:
            result = await host.judge_answer(puzzle, ctx, text)
        except Exception:  # noqa: BLE001
            log.warning("judge_answer failed (room=%s, asker=%s)", self.id, player.name)
            result = None
        finally:
            current = question in self.pending_questions
            self.pending_questions.discard(question)

        # 期间可能结束对局、离座、切换旁观状态，或由其他问题先通关。
        # 问题凭证在这些操作中撤销，随后返回的模型结果直接丢弃。
        if not current:
            return None
        if result is None:
            question.progress.status = "failed"
            preview = text[:35] + ("…" if len(text) > 35 else "")
            player.ask_error = f"「{preview}」暂未收到回答，不计次，可以重试。"
            return None

        matched = set(result["new_facts"]).intersection(f["id"] for f in puzzle["facts"])
        keys = puzzles.completion_keys(puzzle)
        personal = player.personal_facts | matched
        solved = bool(keys) and keys <= personal
        usage = result.get("_usage") or {}
        store.log_usage(
            player.user_id,
            player.name,
            self.id,
            "ask",
            "（通关提问已隐藏）" if solved or self.admitted else text,
            result["answer"],
            usage.get("ptok", 0),
            usage.get("ctok", 0),
        )

        player.personal_facts.update(matched)
        player.asks += 1
        self.asks_used += 1
        fresh = matched - self.confirmed
        concurrent_repeat = bool(matched - known_at_submit) and not fresh
        repeat = result["repeat"] or concurrent_repeat
        credits = self._credit_discussion(question, matched, repeat) if result["answer"] in ("是", "一半对") else []
        player.has_progress |= bool(matched) or (not repeat and result["answer"] != "无关")
        if not solved:
            self.confirmed.update(fresh)
            player.hits += len(fresh)
        self._credit_keys(player, matched)
        quality = result["score"] if not repeat else 0
        player.question_quality += quality
        delta = quality + len(fresh) if not solved else quality
        # 问不到东西要付代价：前两次免罚，之后每次 -1，单局最多扣 3。
        if not solved and not repeat and quality == 0 and not fresh:
            if self.frozen.get("ruleset") != "explore":
                player.wasted += 1
            if WASTE_FREE < player.wasted <= WASTE_FREE + WASTE_MAX:
                delta -= WASTE_PENALTY
        player.score += delta
        player.ask_score += delta
        if not solved and quality > player.best:
            player.best = quality
            player.best_q = text

        question.progress.status = "answered"
        question.progress.answer = result["answer"]
        if solved:
            self._finish_players([player])
            return None

        item = self._push(
            "answer",
            result["answer"],
            pid=player.id,
            name=player.name,
            n=player.asks,
            q=text,
            a=result["answer"],
            split=result["split"],
            aside=scene.aside(puzzle["id"], question.evidence, text, result["answer"]),
            observations=question.observations,
            score=quality,
            delta=delta,
            comment=result["comment"],
            coach=result["coach"],
            new_facts=sorted(fresh),
            repeat=repeat,
            reply=question.reply,
            discussion_refs=question.progress.discussion_refs,
            discussion_credits=credits,
            surface_quote=question.surface_quote,
            chat_color=player.chat_color,
        )
        self.answer_evidence[item["seq"]] = matched
        return item

    def begin_review(self, pid: str, seq: int) -> dict:
        player = self.active_player(pid)
        item = next((item for item in self.history if item["seq"] == seq), None)
        if self.practice or type(seq) is not int or not item or not (item["kind"] == "answer" or item.get("reviewable")):
            raise ValueError("这条消息不能复核")
        if item.get("review") not in (None, "failed"):
            raise ValueError("这条消息已经提交过复核")
        if any(other.get("review") == "pending" for other in self.history):
            raise ValueError("主持人正在复核另一条消息")
        item["review"] = "pending"
        player.disputes += 1
        return item

    async def _recheck(self, item: dict) -> dict:
        prior = [h for h in self.history if h["kind"] == "answer" and h["seq"] < item["seq"]][-8:]
        context = {"asker": item["name"], "recent": prior,
                   "film_notes": item.get("observations", []), "reply": item.get("reply"),
                   "persona": self.frozen.get("persona"),
                   "discussion_refs": item.get("discussion_refs"),
                   "surface_quote": item.get("surface_quote"), "budget": self.budget}
        return await host.judge_answer(self.puzzle, context, item["q"])

    async def review_answer(self, item: dict, pid: str, round_id: str) -> None:
        if self.round_id != round_id:
            return
        player = self.players.get(pid) or self.departed.get(pid)
        try:
            if self.phase != "playing":
                return
            result = await self._recheck(item)
            if (usage := result.get("_usage")) and player:
                store.log_usage(player.user_id, player.name, self.id, "review", "复核公开问答", "已复核", **usage)
            if self.round_id == round_id and self.phase == "playing":
                if self._apply_review(item, result):
                    item["review"] = "corrected"
                    reply = self._message_reference(item["seq"])
                    for message in self.history:
                        if (message.get("reply") or {}).get("seq") == item["seq"]:
                            message["reply"] = reply
                            self.updated_answers.add(message["seq"])
                else:
                    item["review"] = "confirmed"
        except Exception:  # noqa: BLE001
            log.warning("answer review failed (room=%s)", self.id)
            if self.round_id == round_id:
                item["review"] = "failed"
        finally:
            if self.round_id == round_id and item.get("review") == "pending":
                item["review"] = "closed"

    def _apply_review(self, item: dict, result: dict) -> bool:
        matched = set(result["new_facts"]).intersection(f["id"] for f in self.puzzle["facts"])
        old = (item["a"], item["split"], self.answer_evidence.get(item["seq"], set()))
        if old == (result["answer"], result["split"], matched):
            return False
        item["original_answer"] = item["a"]
        item.update(a=result["answer"], text=result["answer"], aside="", split=result["split"], score=result["score"],
                    comment=result["comment"], coach=result["coach"], repeat=False)
        self.answer_evidence[item["seq"]] = matched
        self.assist_facts.update(matched)
        self._refresh_public_facts()
        return True

    def _refresh_public_facts(self) -> None:
        self.confirmed.clear()
        for player in (*self.players.values(), *self.departed.values()):
            if not player.finished:
                player.personal_facts.clear()
        for item in self.history:
            if item["kind"] != "answer":
                continue
            facts = self.answer_evidence.get(item["seq"], set(item.get("new_facts", [])))
            fresh = sorted(facts - self.confirmed)
            if item.get("new_facts") != fresh:
                item["new_facts"] = fresh
                self.updated_answers.add(item["seq"])
            self.confirmed.update(facts)
            player = self.players.get(item["pid"]) or self.departed.get(item["pid"])
            if player and not player.finished:
                player.personal_facts.update(facts)
    def _pending_group(self) -> GroupAnswer | None:
        proposal = self.group_answer
        if proposal and proposal.expires_at <= time.time():
            self.group_answer = None
        return self.group_answer

    def _public_clues(self) -> list[dict]:
        clues = []
        for item in self.history:
            if item["kind"] != "answer":
                continue
            label = ""
            if item.get("new_facts"):
                label = "已确认关键线索" if item["a"] != "否" else "关键排除线索"
            elif item["score"] >= 2:
                label = {"是": "高分确认线索", "否": "高分排除线索"}.get(item["a"], "")
            clues.append({key: item[key] for key in ("seq", "pid", "name", "q", "a", "split", "score")} | {
                "chat_color": item.get("chat_color"),
                "label": label,
                "priority": 0 if item.get("new_facts") else 1 if label else 2,
                "repeat": item.get("repeat", False),
            })
        return clues

    def set_table_presence(self, pid: str, round_id: str, present: bool) -> None:
        player = self.players.get(pid)
        if self.practice or not player or not player.online or not self.round_id or self.round_id != round_id:
            raise ValueError("只能在当前多人对局进入推理桌")
        if present:
            self.table_members.add(pid)
        else:
            self.table_members.discard(pid)

    def causal_sources(self) -> dict[int, dict]:
        return {
            clue["seq"]: {
                "seq": clue["seq"], "text": clue["q"], "verdict": clue["a"],
                "finder": {"id": clue["pid"], "name": clue["name"]},
            }
            for clue in self._public_clues()
            if clue["a"] == "是" and clue["label"] and not clue["repeat"]
        }

    def inspect_scene(self, pid: str, message: dict):
        if self.admitted and pid not in self.visual:
            raise ValueError("本局选择了仅文字")
        if not self.scene or message.get("round_id") != self.round_id:
            raise ValueError("本局没有这个现场")
        player = self.active_player(pid)
        self._require_clean_input(player)
        self.scene.act(player.name, message, pid)

    def _observations(self):
        if self.scene:
            return [row["note"] for row in self.scene.found.values()]
        return [row["note"] for row in self.playback.found] if self.playback else []

    def inspect_film(self, pid: str, message: dict) -> bool:
        if not self.playback or message.get("round_id") != self.round_id:
            raise ValueError("本局没有这段回放")
        player = self.active_player(pid)
        self._require_clean_input(player)
        return self.playback.act(player.name, message)

    def edit_causal_chain(self, pid: str, message: dict) -> bool:
        if self.causal_chain is None or message.get("round_id") != self.round_id:
            raise ValueError("对局已切换，请重新打开推理桌")
        player = self.active_player(pid)
        if pid not in self.table_members:
            raise ValueError("请先进入推理桌")
        return self.causal_chain.edit(
            message, {"id": pid, "name": player.name}, self.causal_sources(),
        )

    def archive_causal_chain(self) -> None:
        if self.causal_chain and self.causal_chain.revision:
            self.causal_review = self.causal_chain.public(self.causal_sources())
        else:
            self.causal_review = None
        self.causal_chain = None

    def table_cards(self) -> dict[str, list[dict]]:
        cards = {"confirmed": [], "excluded": [], "pending": []}
        by_question = {}
        for clue in self._public_clues():
            answer = clue["a"]
            if answer not in ("是", "否", "一半对") or clue["repeat"]:
                continue
            section = "pending"
            if clue["label"] and answer != "一半对":
                section = "confirmed" if answer == "是" else "excluded"
            question = table_question_key(clue["q"])
            if not question:
                continue
            previous = by_question.get(question)
            if previous is None or section != "pending" or previous[0] == "pending":
                by_question[question] = (section, clue)
        for section, clue in sorted(by_question.values(), key=lambda entry: entry[1]["seq"]):
            cards[section].append(clue)
        return cards

    def _cancel_group_for(self, pid: str) -> None:
        if self.group_answer and pid in self.group_answer.members:
            self.group_answer = None

    def propose_group_answer(self, pid: str, text: str, teammates: list[str]) -> None:
        self._require_clean_input(self.active_player(pid))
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
            if len(players) == 1:
                self._require_clean_input(author)
            now = time.monotonic()
            if now - author.last_guess_at < RATE_LIMIT_GUESS:
                raise ValueError("慢一点，刚提交过")
            author.last_guess_at = now
            author.answer_review.latest_guess = text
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
                        f"本次覆盖 {len(matched)}/{len(keys)} 个通关点。可以继续探索，或结束个人推理。"
                    )

    async def talk(self, pid: str, text: str, reply_to: int | None = None, surface_quote: dict | None = None) -> dict:
        """讨论区发言：不耗预算，**也不调模型**。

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
            self._require_clean_input(p)
            reply = self._message_reference(reply_to) if reply_to is not None else None
            quote = self._surface_reference(surface_quote) if surface_quote is not None else None
            now = time.time()
            if now - p.last_talk_at < RATE_LIMIT_TALK:
                raise ValueError("慢一点，刚说过一句")
            p.last_talk_at = now

            # 原样重复不拦（不花钱），只是不记入判定历史
            self._push("talk", text, pid=pid, name=p.name, reply=reply, surface_quote=quote, chat_color=p.chat_color)
            self.talk_log.append({"name": p.name, "text": text, "pid": pid, "at": now})
            self.talk_log = self.talk_log[-20:]

        return self.snapshot()

    def talk_in_lobby(self, pid: str, content: object) -> None:
        player = self.players.get(pid)
        if self.phase != "lobby" or self.practice or not player or not player.online:
            raise ValueError("房间聊天只在选汤时可用")
        if not isinstance(content, str) or not 1 <= len(text := content.strip()) <= 200:
            raise ValueError("请填写 1–200 字的房间消息")
        try:
            text.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise ValueError("房间消息包含无效字符") from exc
        now = time.monotonic()
        if now - player.last_room_talk_at < RATE_LIMIT_ROOM_TALK:
            raise ValueError("慢一点，刚发过一条房间消息")
        player.last_room_talk_at = now
        self.touched = time.time()
        sequence = self.room_chat[-1]["seq"] + 1 if self.room_chat else 1
        self.room_chat.append({"seq": sequence, "kind": "room_talk", "pid": pid, "name": player.name,
                               "text": text, "chat_color": player.chat_color})
        self.room_chat = self.room_chat[-ROOM_CHAT_LIMIT:]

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
            "（强烈内容已隐藏）" if self.admitted else text,
            f"{r['score']}分",
            usage.get("ptok", 0),
            usage.get("ctok", 0),
        )

        if r["score"] > 0:
            p.has_progress = True
            p.talk_score += r["score"]
            p.score += r["score"]
            self._push("score", "这段思路有助于探索" if self.team_exploration else f"讨论 +{r['score']}", pid=pid, name=p.name,
                       evaluated_text=text, evaluated_score=r["score"])
        if r.get("hint"):
            self._push("coach", r["hint"], name="主持人", to=p.name)

        return self.snapshot()

    @property
    def hint_cost(self) -> int:
        return store.get_hint_cost()

    def next_hint_cost(self) -> int:
        """下一次买方向实际要花几问：探索局前两次免费。"""
        if self.frozen.get("ruleset") == "explore" and self.free_hints_used < 2:
            return 0
        return self.hint_cost

    def hint(self, pid: str, expected_cost: int | None = None) -> dict:
        """按当前价格买一条方向。"""
        p = self.active_player(pid)
        limit = int(self.frozen.get("hints_per_round", 3))
        if len(self.hint_used) >= limit:
            raise ValueError(f"本轮方向已领满（{limit} 次），可以在设置里调高")
        free = self.frozen.get("ruleset") == "explore" and self.free_hints_used < 2
        cost = self.next_hint_cost()
        if expected_cost is not None and (type(expected_cost) is not int or expected_cost != cost):
            raise ValueError(f"方向费用已变更为 {cost} 问，请重新确认")
        available = self.asks_available_for(p)
        if available < cost:
            raise ValueError(f"预算不够了（提示要 {cost} 问，可用 {available} 问）")
        openers = self.puzzle.get("openers") or []
        if len(self.hint_used) >= len(openers):
            raise ValueError("方向已经全部给过了")
        idx = len(self.hint_used)
        self.hint_used.append(idx)
        if free:
            self.free_hints_used += 1
        self.asks_used += cost
        p.hint_asks += cost
        p.hints_taken += 1
        verb = "买了" if cost else "领取了"
        self._push("hint", f"{p.name} {verb}方向 {idx + 1}／{len(openers)}：{openers[idx]}", pid=pid, name=p.name)
        return self.snapshot()

    def watch(self, pid: str) -> dict:
        """退出本局但留在房间：暂停参与，保留座位并继续观看。"""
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
        self._cancel_questions(p)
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
        if player.guest:
            return False
        first = store.first_puzzle_reveal(player.user_id, self.puzzle["id"])
        return self.puzzle.get("owner_id") == player.user_id or (first is not None and first != self.round_id)

    def _record_puzzle_plays(self) -> None:
        if not self.puzzle or self.practice or not self.round_id:
            return
        now = time.time()
        digest = puzzle_quality.fingerprint(self.puzzle)
        try:
            store.record_puzzle_plays([
                {"round_id": self.round_id, "user_id": p.user_id, "puzzle_id": self.puzzle["id"], "digest": digest,
                 "solved": int(p.solved), "asks": p.asks, "hinted": int(bool(p.hints_taken)),
                 "seconds": max(0, round(min(p.play_finished or now, p.offline_since or now) - p.play_started)),
                 "gave_up": int(p.gave_up), "disputes": p.disputes}
                for p in (*self.players.values(), *self.departed.values())
                if not p.guest and not p.replay and p.play_started and
                (p.asks or p.last_guess_at or p.hints_taken or p.disputes or p.has_progress or p.finished)
            ])
        except Exception:
            log.exception("puzzle statistics failed room=%s", self.id)

    @property
    def team_exploration(self) -> bool:
        return self.puzzle is not None and self.frozen.get("ruleset") == store.DEFAULT_RULESET

    def _public_chain(self) -> dict | None:
        if self.causal_chain is None:
            return None
        return self.causal_chain.public(self.causal_sources() if self.causal_chain.cards else {})

    def _settle(self, ranked: bool = False) -> None:
        """结算未知答案时的有效参与，提前回大厅时已通关者仍正常结算。"""
        if self.settled or not self.puzzle:
            return
        if self.team_exploration:
            review = exploration_summary(self, self._public_chain(), closed=True)
            self.exploration_review = review
            self.settled = True
            if not self.practice:
                self._record_puzzle_plays()
                players = {**self.players, **self.departed}
                try:
                    store.record_exploration(self.round_id, {
                        players[row["id"]].user_id: row["counts"] for row in review["people"]
                        if not players[row["id"]].guest and not players[row["id"]].replay
                        and any(row["counts"].values())
                    })
                except Exception:
                    log.exception("exploration statistics failed room=%s round=%s", self.id, self.round_id)
            return
        if self.practice:
            return
        self.settled = True
        self._record_puzzle_plays()
        events = [] if self.admitted else award_events(self.history)
        self.round_awards = RoundAwards(self.round_id, self.puzzle["title"], events,
                                        status="queued" if events else "complete")

        pp = int(self.puzzle.get("per_player") or 8)
        weight = max(0.4, min(4.0, pp / 8.0))

        keys = puzzles.completion_keys(self.puzzle)
        for p in (*self.players.values(), *self.departed.values()):
            result = {
                "round_id": self.round_id, "title": self.puzzle["title"], "score": p.score,
                "solved": p.solved, "concluded": p.concluded, "status": "unavailable",
                "assist_score": p.assist_score,
            }
            self.round_results[p.id] = result
            try:
                if p.guest:
                    result["status"] = "guest"
                    continue
                if p.replay or self._already_knows(p):
                    result["status"] = "replay"
                    continue
                if p.asks <= 0 and p.score <= 0 and not p.ranked_facts:
                    result["status"] = "no_contribution"
                    continue
                breakdown = contribution_breakdown(
                    len(p.ranked_facts), len(keys), p.question_quality, p.talk_score + p.assist_score, p.completion_bonus,
                ) if not self.guest_round and (ranked or p.finished) else None
                rank_score = sum(breakdown.values()) if breakdown is not None else None
                saved = store.record_round(
                    p.user_id, p.score, p.best_q if p.best >= 2 and not self.admitted else "", weight, rank_score=rank_score,
                )
                if saved.get("rank"):
                    result.update(status="ranked", breakdown=breakdown, total=rank_score, rank=saved["rank"])
                elif saved:
                    result["status"] = "guest_round" if self.guest_round else "ended_early"
            except Exception:  # noqa: BLE001
                log.exception("record_round failed user=%s room=%s", p.user_id, self.id)

    def _reveal(self, reason: str) -> None:
        self._settle(ranked=True)
        if not self.practice:
            if self.team_exploration:
                events = [] if self.admitted else award_events(self.history, exploration=self.exploration_review, chain=self._public_chain())
                self.round_awards = RoundAwards(self.round_id, self.puzzle["title"], events,
                                                status="queued" if events else "complete")
            first_hits = {}
            exclusions = []
            for item in self.history:
                if item["kind"] != "answer":
                    continue
                credit = {"name": item["name"], "detail": f"{item['q']} · {item['a']}"}
                for key in self.answer_evidence.get(item["seq"], set()):
                    first_hits.setdefault(key, credit)
                if item["a"] == "否" and item["score"] >= 2 and len(exclusions) < 4:
                    exclusions.append(credit)
            self.full_review = {
                "story": [{"text": line} for line in self.puzzle["truth"].splitlines() if line.strip()],
                "clues": [{"text": fact["text"], **first_hits[fact["id"]]} for fact in self.puzzle["facts"]
                          if fact["id"] in first_hits],
                "exclusions": exclusions,
            }
        self.phase = "revealed"
        self.prank_flights.clear()
        for player in self.players.values():
            self._cancel_questions(player)
        self.notice = reason
        self.group_answer = None

    def _can_submit_theory(self, player: Player) -> bool:
        return bool(self.round_id and self.puzzle and self.phase == "playing" and
                    player.online and not player.finished and not player.watching and
                    (not player.table_flip or time.monotonic() >= player.table_flip.until))

    def _visible_theories(self, player: Player) -> list[TheorySubmission]:
        flip = player.table_flip
        return [theory for theory in player.theories if not flip or flip.picked_up is True
                or theory.public or theory.version > flip.through_version]

    def _can_review_answer_fit(self, player: Player) -> bool:
        return bool(self.round_id and self.puzzle and player.finished and self.phase in ("playing", "revealed"))

    def answer_fit_context(self, pid: str, round_id: str) -> tuple[dict, AnswerReview, list[TheorySubmission]] | None:
        player = self.players.get(pid)
        if player and round_id == self.round_id and self._can_review_answer_fit(player):
            return self.puzzle, player.answer_review, self._visible_theories(player)
        prior = self.previous_round
        if player and prior and prior.puzzle and prior.round_id == round_id:
            seat = prior.seats.get(pid)
            if seat and seat.answer_review:
                return prior.puzzle, seat.answer_review, seat.theories
        return None

    def begin_answer_fit(self, pid: str, round_id: str, version: object) -> tuple[AnswerFit, str, dict]:
        context = self.answer_fit_context(pid, round_id)
        if not context:
            raise ValueError("查看本局汤底后才能分析贴合度")
        puzzle, review, theories = context
        if not review.can_request():
            raise ValueError("本局的贴合度分析已提交")
        if version is None:
            text = review.latest_guess
        elif type(version) is int:
            text = next((theory.text for theory in theories if theory.version == version), "")
        else:
            text = ""
        if not text:
            raise ValueError("请选择自己本局的一份推理")
        fit = AnswerFit(version)
        review.fit = fit
        review.attempts += 1
        return fit, text, puzzle

    def archive_round_review(self, title: str, *, mechanism_truth: str | None = None) -> None:
        revealed = self.phase == "revealed"
        if self.practice or not self.round_id or not (revealed or self.settled):
            return
        if mechanism_truth is not None:
            seats = {pid: SavedSeatReview({"truth": mechanism_truth}, []) for pid in self.players}
        else:
            seats = {pid: SavedSeatReview({"truth": self.puzzle["truth"], "core": self.puzzle["core"]},
                                          self._visible_theories(player), player.answer_review)
                     for pid, player in (self.departed | self.players).items() if player.finished}
        self.previous_round = PreviousRound(self.round_id, title, self.puzzle, self.exploration_review,
                                           self._public_chain(), self.round_awards if revealed else None, seats)

    def _prepare_theory(
        self, pid: str, round_id: str | None, text: object, public: object, revises: object, *, optional: bool = False,
    ) -> tuple[Player, TheorySubmission | None]:
        if not self.round_id or round_id != self.round_id:
            raise ValueError("对局已更新，请重新提交")
        player = self.active_player(pid)
        if not self.puzzle:
            raise ValueError("当前对局不支持提交想法")
        if not isinstance(text, str) or not isinstance(public, bool):
            raise ValueError("请检查想法正文与公开设置")
        text = text.strip()
        if not text and optional:
            return player, None
        if not 1 <= len(text) <= 1000:
            raise ValueError("请填写 1–1000 字的想法")
        if revises is not None and (type(revises) is not int or not 1 <= revises <= len(player.theories)):
            raise ValueError("请选择本局自己的想法版本")
        try:
            text.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise ValueError("想法包含无效字符") from exc
        return player, TheorySubmission(
            player.id, player.name, text, self.round_id, len(player.theories) + 1, time.time(), public, revises,
        )

    def submit_theory(
        self, pid: str, round_id: str | None, text: object, public: object = False, revises: object = None,
    ) -> None:
        player, theory = self._prepare_theory(pid, round_id, text, public, revises)
        if theory is not None:
            player.theories.append(theory)

    def conclude(
        self, pid: str, round_id: str | None, text: object = "", public: object = False, revises: object = None,
    ) -> None:
        player, theory = self._prepare_theory(pid, round_id, text, public, revises, optional=True)
        self._conclude_player(player, theory)

    def give_up(self, pid: str) -> dict:
        """经典界面的个人结束操作。"""
        player = self.players.get(pid)
        if self.phase != "playing" or not self.puzzle or not player or not player.online:
            raise ValueError("现在不在对局中")
        if player.finished:
            return self.snapshot()
        self._conclude_player(self.active_player(pid))
        return self.snapshot()

    def _conclude_player(self, player: Player, theory: TheorySubmission | None = None) -> None:
        store.record_puzzle_reveals(self.puzzle["id"], [player.user_id], self.round_id)
        if theory is not None:
            player.theories.append(theory)
        self._leave_ward(player.id)
        player.gave_up = True
        player.play_finished = time.time()
        self._cancel_questions(player)
        player.guess_feedback = ""
        self._cancel_group_for(player.id)
        self._push("system", f"{player.name} 已结束个人推理，留在房间旁观")
        self._reveal_if_finished()

    def end_round(self, pid: str) -> dict:
        """房主结束本局，回大厅重新选汤。玩家和房主身份保留，本局分数清零。"""
        if not self.is_host(pid):
            raise ValueError("只有房主可以结束本局")
        if self.phase == "lobby":
            return self.snapshot()
        self._settle()
        if self.puzzle:
            self.archive_round_review(self.puzzle["title"])
        self.archive_causal_chain()
        self.clear_adult_round()
        self.consent = None
        self.phase = "lobby"
        self.banter_round = None
        self.guest_round = False
        self.vote = None
        self.next_cards.clear()
        self.answer_evidence.clear()
        self.updated_answers.clear()
        # 保留 self.puzzle：回到大厅仍显示上一碗，房主可以原样再开或换汤
        self.round_id = None
        self.scene = None
        self.playback = None
        self.group_answer = None
        self.table_members.clear()
        self.departed.clear()
        self.confirmed.clear()
        self.hint_used = []
        self.asks_used = 0
        self.prank_asks = 0
        self.prank_flights.clear()
        self.budget = 0
        self.pending_questions.clear()
        self.notice = ""
        self.history = []
        self.clue_followers.clear()
        self.seq = 0
        for p in self.players.values():
            p.score = 0
            p.asks = 0
            p.hits = 0
            p.best = 0
            p.best_q = ""
            p.talk_score = 0
            p.assist_score = 0
            p.talk_count = 0
            p.ask_score = 0
            p.last_talk_at = 0.0
            p.watching = False
            p.solved = False
            p.gave_up = p.has_progress = p.replay = False
            p.theories.clear()
            p.answer_review = AnswerReview()
            p.table_flip = None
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
        can_submit_theory = self._can_submit_theory(player)
        flip = player.table_flip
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
        theories = self._visible_theories(player)
        answer_fit = (player.answer_review.private(self.round_id, theories)
                      if self._can_review_answer_fit(player) else None)
        prior = self.previous_round
        previous_seat = prior.seats.get(pid) if prior else None
        return {"guess_feedback": player.guess_feedback, "group_answer": group,
                "assist_score": player.assist_score,
                "reveal": reveal, "replay": player.replay, "round_result": self.round_results.get(pid),
                "round_review": self.full_review if reveal and self.phase == "revealed" else None,
                "pending_asks": self._pending_for(player),
                "asks_available": self.asks_available_for(player),
                "pranks": {
                    "splats": player.prank_splats if player.prank_unlock_at > time.monotonic() else 0,
                    "unlock_ms": max(0, round((player.prank_unlock_at - time.monotonic()) * 1000)),
                    "throw_cost": player.prank_throws + 1 if player.prank_throws < MAX_PRANK_THROWS else None,
                    "wash_cost": PRANK_WASH_COST,
                    "shell_used": player.shell_used,
                } if self.pranks_enabled and self.phase == "playing" and not player.finished else None,
                "ask_error": player.ask_error if self.phase == "playing" else "",
                "questions": [question.public() for question in player.questions] if self.round_id else [],
                "can_give_up": can_submit_theory,
                "can_submit_theory": can_submit_theory,
                "can_conclude": can_submit_theory,
                "theory_submitted": bool(player.theories),
                "table_flip": flip.private() if flip else None,
                "theories": [theory.snapshot() for theory in theories],
                "answer_fit": answer_fit,
                "previous_round": previous_seat.private(prior.round_id) if previous_seat else None,
                "can_rate": self.phase == "revealed" and not self.practice and self.puzzle is not None
                and not player.guest and not player.replay and bool(
                    player.asks or player.last_guess_at or player.hints_taken or player.disputes
                    or player.has_progress or player.finished),
                "voted_for": self.vote.ballots.get(pid) if self.vote else None,
                "followed_clues": [seq for seq, followers in self.clue_followers.items() if pid in followers]}

    def snapshot(self) -> dict:
        pz = self.puzzle
        chain = self._public_chain()
        exploration = self.exploration_review
        if self.team_exploration and self.phase == "playing" and not self.settled:
            exploration = exploration_summary(self, chain, closed=False)
        theories = []
        for player in (*self.players.values(), *self.departed.values()):
            shared = {theory.version for theory in player.theories if theory.public}
            theories.extend(theory.snapshot(shared) for theory in player.theories if theory.public)
        card = puzzles.public_card(pz, unlocked=bool(self.admitted)) if pz else None
        ambience = puzzles.ROUND_AMBIENCE.get(pz["id"]) if pz and pz.get("source") == "builtin" and self.phase == "playing" else None
        board = None
        if pz:
            board = {
                "confirmed": [f["id"] for f in pz["facts"] if f["id"] in self.confirmed],
                "total": len(pz["facts"]),
                "openers": [
                    opener if i in self.hint_used else "" for i, opener in enumerate(pz.get("openers") or [])
                ],
                "openers_shown": self.hint_used,
                "clues": [clue for clue in self._public_clues() if clue["label"] and clue["a"] in ("是", "否", "一半对")],
                "clue_followers": {str(seq): len(followers) for seq, followers in self.clue_followers.items()},
            }
        return {
            "room": self.id,
            "round_id": self.round_id,
            "phase": self.phase,
            "guest_round": self.guest_round,
            "host": self.host_id,
            "card": card,
            "ambience": ambience[0] if ambience else None,
            "ambience_cue": bool(ambience and ambience[1] & self.confirmed),
            "players": [p.public() for p in self.players.values()],
            "ranking": [] if self.team_exploration else self.ranking(),
            "asks_used": self.asks_used,
            "asks_pending": len(self.pending_questions),
            "budget": self.budget,
            "cap": self.cap,
            "hint_cost": self.next_hint_cost(),
            "pranks_enabled": self.pranks_enabled,
            "prank_flights": [flight.public() for flight in self.prank_flights.values()],
            "round_awards": self.round_awards.public() if self.round_awards else None,
            "previous_round": self.previous_round.public() if self.previous_round else None,
            "settings": dict(self.frozen if self.phase != "lobby" else self.settings),
            "round_index": self.round_index,
            "ready": sorted(pid for pid in self.ready if pid in self.players),
            "board": board,
            "scene": self.scene.public() if self.scene else None,
            "film": self.playback.public() if self.playback else None,
            "table": {"members": [pid for pid in self.order if pid in self.table_members],
                      "cards": self.table_cards()} if self.table_members else None,
            # 发言不应挤掉本轮的早期判答。只补回公开问答的显示字段。
            "earlier_answers": [
                {k: item[k] for k in ("seq", "pid", "name", "q", "a", "split", "comment",
                                      "aside", "review", "original_answer", "chat_color") if k in item}
                for item in self.history[:-40] if item["kind"] == "answer" and not item.get("to")
            ],
            "history": self.history[-40:],
            "room_chat": self.room_chat.copy() if self.phase == "lobby" else [],
            "theories": sorted(theories, key=lambda theory: theory["submitted_at"]),
            "exploration": exploration,
            "causal_chain": chain,
            "causal_review": self.causal_review if self.phase == "lobby" else None,
            "notice": self.notice,
            "vote": self.vote.public() if self.vote else None,
            "next_cards": self.next_cards,
            "reviews": [item for item in self.history if item.get("review") or item["seq"] in self.updated_answers],
        }


class GuidedRoom(Room):
    """全桌按固定顺序试玩，方向免费，正确交答后一起揭底。"""

    def __init__(self, room_id: str):
        super().__init__(room_id)
        self.step = -1
        self.guided_active = True
        self.recommendation: dict | None = None
        self.recommendation_viewers: tuple[int, ...] | None = None

    @property
    def team_exploration(self) -> bool:
        return not self.guided_active and super().team_exploration

    @property
    def hint_cost(self) -> int:
        return 0 if self.guided_active else super().hint_cost

    def advance(self, pid: str, round_id: str | None) -> None:
        if not self.is_host(pid):
            raise ValueError("请等房主继续")
        if self.round_id != round_id or self.phase not in ("lobby", "revealed"):
            raise ValueError("请先结束当前这碗")
        step = self.step + 1
        if step >= len(GUIDED_ROUTE):
            raise ValueError("新人路线已经结束")
        puzzle_id, _ = GUIDED_ROUTE[step]
        puzzle = store.get_puzzle(puzzle_id)
        if not puzzle or puzzle["status"] != "active":
            raise ValueError("这一碗暂时下架，请联系管理员")
        self.start(pid, puzzle_id)
        self.step = step

    def show_solution(self, pid: str, round_id: str | None) -> None:
        if not self.is_host(pid):
            raise ValueError("请等房主揭底")
        if self.phase != "playing" or self.round_id != round_id:
            raise ValueError("当前这碗已经结束")
        viewers = [p for p in self.players.values() if not p.finished and p.online]
        store.record_puzzle_reveals(self.puzzle["id"], [p.user_id for p in viewers], self.round_id)
        for player in viewers:
            player.gave_up = True
        self._reveal("本桌查看了汤底")

    def _finish_players(self, players: list[Player]) -> None:
        if not self.guided_active:
            super()._finish_players(players)
            return
        team = {p.id: p for p in players}
        team.update((p.id, p) for p in self.players.values() if p.online and not p.finished)
        super()._finish_players(list(team.values()))
        if self.phase == "playing":
            self._reveal("本桌已解开这碗汤")

    def _settle(self, ranked: bool = False) -> None:
        if self.guided_active:
            if not self.settled:
                self._record_puzzle_plays()
            self.settled = True
        else:
            super()._settle(ranked)

    def _recommend_medium(self) -> dict | None:
        viewers = tuple(sorted(p.user_id for p in self.players.values() if p.online))
        if viewers == self.recommendation_viewers:
            return self.recommendation
        route_ids = {puzzle_id for puzzle_id, _ in GUIDED_ROUTE}
        candidates = [p for p in store.list_puzzles() if p["source"] == "builtin" and
                      not puzzles.adult(p) and p["difficulty"] == "中" and p["id"] not in route_ids and not puzzles.is_tutorial(p)]
        seen = store.puzzle_seen_counts(list(viewers), [p["id"] for p in candidates])
        least_seen = min((seen.get(p["id"], 0) for p in candidates), default=0)
        pool = [p for p in candidates if seen.get(p["id"], 0) == least_seen]
        self.recommendation = None
        if pool:
            chosen = random.choice(pool)
            self.recommendation = {"id": chosen["id"], "title": chosen["title"],
                                   "seen": least_seen, "mature": bool(chosen.get("warnings"))}
        self.recommendation_viewers = viewers
        return self.recommendation

    def enter_classic(self, pid: str, round_id: str | None, puzzle_id: str | None) -> None:
        if not self.is_host(pid):
            raise ValueError("请等房主继续")
        if (not self.guided_active or self.round_id != round_id or
                self.phase != "revealed" or self.step != len(GUIDED_ROUTE) - 1):
            raise ValueError("完成新人路线后才能继续")
        recommendation = self._recommend_medium()
        if puzzle_id != (recommendation["id"] if recommendation else None):
            raise ValueError("推荐已更新，请重新确认")
        if puzzle_id:
            puzzle = store.get_puzzle(puzzle_id)
            if not puzzle or puzzle["status"] != "active":
                self.recommendation_viewers = None
                raise ValueError("推荐汤已下架，请重新确认")
            self.start(pid, puzzle_id)
        else:
            self.end_round(pid)
        self.guided_active = False
        self._reset_banter()

    def snapshot(self) -> dict:
        state = super().snapshot()
        if not self.guided_active:
            return state
        state["guided"] = {
            "step": self.step + 1,
            "total": len(GUIDED_ROUTE),
            "opening": GUIDED_ROUTE[self.step][1] if self.step >= 0 else "",
        }
        if self.step == len(GUIDED_ROUTE) - 1 and self.phase == "revealed":
            state["guided"]["recommendation"] = self._recommend_medium()
        return state


class RoomRegistry:
    def __init__(self) -> None:
        self.rooms: dict[str, Room] = {}

    def get_or_create(self, room_id: str, room_class: type[Room] = Room) -> Room:
        room_id = (room_id or "lobby").strip()[:24] or "lobby"
        self._sweep()
        if room_id not in self.rooms:
            self.rooms[room_id] = room_class(room_id)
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
