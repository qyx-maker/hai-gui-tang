"""Shared runtime for cooperative puzzles with role-playing hosts."""
from __future__ import annotations

import logging
import random
import time
import uuid
from dataclasses import dataclass
from hashlib import sha256

from .causal_chain import CausalChain
from . import host, store
from .awards import RoundAwards, award_events
from .game import QuestionProgress, Room, table_question_key
from .mechanism_cases import BUILTIN_CASES, THIRD_WINDOW, MechanismCase, available_rule

log = logging.getLogger("haiguitang")

MAX_PLAYERS = 5


@dataclass(frozen=True, eq=False)
class HostTurn:
    round_id: str
    pid: str
    role: str | None
    text: str
    submit: bool
    recent: tuple[str, ...]
    actions: frozenset[str]
    message_seq: int
    reply: dict | None
    surface_quote: dict | None
    progress: QuestionProgress | None = None


class MechanismRoom(Room):
    def __init__(self, room_id: str):
        super().__init__(room_id)
        self.roles: dict[str, str] = {}
        self.case = THIRD_WINDOW
        self.evidence: set[str] = set()
        self.private_evidence: dict[str, set[str]] = {}
        self.evidence_credit: dict[str, dict] = {}
        self.timeline_order: list[str] = []
        self.turns: dict[str, HostTurn] = {}
        self.last_request: dict[str, float] = {}
        self.review_turns: dict[int, HostTurn] = {}
        self.reveal_viewers: set[int] = set()
        self.outcome = ""

    def join(self, user_id: int, username: str, as_host: bool = False):
        if f"u{user_id}" not in self.players and len(self.players) >= MAX_PLAYERS:
            raise ValueError("机制房最多 5 名玩家")
        if self.phase == "revealed" and user_id not in self.reveal_viewers:
            self._record_reveal([user_id])
        return super().join(user_id, username, as_host)

    def leave(self, pid: str, hard: bool = False) -> None:
        # 掉线者的牌回墙，避免占住通关所需牌。已发出的主持回执作废。
        role = self.roles.pop(pid, None)
        turn = self.turns.pop(pid, None)
        if turn and turn.progress:
            turn.progress.status = "cancelled"
        self.last_request.pop(pid, None)
        if role and self.phase == "playing":
            self._push("system", f"{self.case.roles[role].label} 已归还。")
        if hard and self.round_id and pid in self.players:
            self.departed[pid] = self.players[pid]
        super().leave(pid, hard)

    def _require_host(self, pid: str) -> None:
        if not self.is_host(pid):
            raise ValueError("请由房主操作")

    def list_cases(self) -> list[dict]:
        return [case.card() for case in BUILTIN_CASES.values()] + store.mechanism_case_cards(self.id)

    def case_history_key(self, case_id: str) -> str:
        scope = "builtin" if case_id in BUILTIN_CASES else self.id
        return "m:" + sha256(f"{scope}:{case_id}".encode()).hexdigest()[:38]

    def begin_scene(self, pid: str, case_id: str = THIRD_WINDOW.id, *, next_round: bool = False) -> None:
        self._require_host(pid)
        if self.phase != ("revealed" if next_round else "lobby"):
            raise ValueError("本局已经开始")
        case = BUILTIN_CASES.get(case_id)
        if case is None:
            draft = store.get_mechanism_case(self.id, case_id)
            if draft is None:
                raise ValueError("没有找到这碗机制汤")
            case = MechanismCase.model_validate(draft)
        if sum(player.online for player in self.players.values()) < case.min_players:
            raise ValueError(f"至少 {case.min_players} 名玩家在线才可开局")
        if next_round:
            self.reset_scene(pid)
        self.case = case
        self.phase = "playing"
        self.round_id = uuid.uuid4().hex
        self.causal_chain = CausalChain(case.title)
        for player in self.players.values():
            player.questions.clear()
        solution = [step.id for step in case.ending.timeline]
        self.timeline_order = solution.copy()
        random.shuffle(self.timeline_order)
        if solution and self.timeline_order == solution:
            self.timeline_order = solution[1:] + solution[:1]
        self._push("system", case.intro)

    def reset_scene(self, pid: str) -> None:
        self._require_host(pid)
        if self.phase != "revealed":
            raise ValueError("请先完成交接，或结束本局并揭底")
        self.archive_round_review(self.case.title, mechanism_truth=self.case.ending.truth)
        self.archive_causal_chain()
        self.phase = "lobby"
        self.round_id = None
        self.history.clear()
        self.vote = None
        self.next_cards.clear()
        self.review_turns.clear()
        self.reveal_viewers.clear()
        self.clue_followers.clear()
        self.departed.clear()
        self.seq = 0
        self.roles.clear()
        self.evidence.clear()
        self.table_members.clear()
        self.private_evidence.clear()
        self.evidence_credit.clear()
        self.timeline_order.clear()
        self.full_review = None
        self.round_awards = None
        self.turns.clear()
        self.last_request.clear()
        self.outcome = ""

    def move_role(self, pid: str, role: str | None) -> None:
        player = self.active_player(pid)
        if role is not None and role not in self.case.roles:
            raise ValueError("请选择场景中的身份凭证")
        old = self.roles.get(pid)
        if role == old:
            return
        if role and role in self.roles.values():
            raise ValueError("凭证被其他玩家持有，可请对方归还后再领取")
        self.roles.pop(pid, None)
        if role:
            self.roles[pid] = role
        action = f"拿起{self.case.roles[role].label}" if role else f"归还{self.case.roles[old].label}"
        self._push("system", f"{player.name} {action}。")

    def inspect(self, pid: str, target: str, *, reply: dict | None = None) -> None:
        self.active_player(pid)
        action = self.case.actions.get(target)
        if action is None:
            raise ValueError("请选择场景中的动作")
        if not available_rule(action, self.evidence, self.roles.get(pid)):
            self._push("mechanism_line", action.locked, name=self.case.host_name, to=pid, reply=reply)
            return
        if target in self.evidence:
            return
        if action.private:
            self.private_evidence.setdefault(pid, set()).add(target)
        else:
            self._publish_evidence(pid, target, reply=reply)

    def share_evidence(self, pid: str, target: str) -> None:
        self.active_player(pid)
        if target not in self.private_evidence.get(pid, set()):
            raise ValueError("请先查看这份证物")
        if target not in self.evidence:
            self._publish_evidence(pid, target)

    def _publish_evidence(self, pid: str, target: str, *, reply: dict | None = None) -> None:
        action = self.case.actions[target]
        player = self.players[pid]
        self.evidence.add(target)
        self.evidence_credit[target] = {"name": player.name, "detail": action.label}
        self._push("mechanism_line", action.text, name=f"场记 · {action.label}", reply=reply,
                   evidence_id=target, finder_pid=pid, finder_name=player.name)

    def submit_timeline(self, pid: str, order: list[str]) -> None:
        self.active_player(pid)
        ending = self.case.ending
        solution = [step.id for step in ending.timeline]
        if not solution or len(order) != len(solution) or set(order) != set(solution):
            raise ValueError("请把这一局的事件卡各放一次")
        if not available_rule(ending, self.evidence, self.roles.get(pid)):
            raise ValueError(ending.blocked)
        if order != solution:
            raise ValueError("事件的先后还有一处没对上，再核对已经共享的证物。")
        self._finish("solved")

    def _room_surface(self) -> list[str]:
        return self.case.surface

    def discuss(self, pid: str, text: str, reply_to: int | None = None, surface_quote: dict | None = None) -> None:
        player = self.active_player(pid)
        if not text.strip() or len(text) > 400:
            raise ValueError("请填写 1–400 字的讨论内容")
        reply = self._message_reference(reply_to) if reply_to is not None else None
        quote = self._surface_reference(surface_quote) if surface_quote is not None else None
        self._push("mechanism_line", text.strip(), pid=pid, name=player.name, activity="讨论", chat_color=player.chat_color,
                   reply=reply, surface_quote=quote)

    def begin_turn(self, pid: str, text: str, *, submit: bool = False,
                   reply_to: int | None = None, surface_quote: dict | None = None,
                   retry_id: str | None = None) -> HostTurn | None:
        player = self.active_player(pid)
        role = self.roles.get(pid)
        ending = self.case.ending
        if submit and ending.timeline:
            raise ValueError("请在场景的时间线里排列事件并提交")
        text = text.strip()
        limit = 650 if submit else 400
        if (not text and (not submit or ending.criteria)) or len(text) > limit:
            raise ValueError(f"请填写 1–{limit} 字")
        if pid in self.turns:
            raise ValueError("角色正在回应你，队友可以继续操作")
        reply = self._message_reference(reply_to) if reply_to is not None else None
        quote = self._surface_reference(surface_quote) if surface_quote is not None else None
        if submit:
            if not available_rule(ending, self.evidence, role):
                self._push("mechanism_line", ending.blocked, name=self.case.host_name, to=pid)
                return None
            if not ending.criteria:
                self._finish("solved")
                return None
        now = time.monotonic()
        if now - self.last_request.get(pid, -2) < 0.8:
            raise ValueError("请稍等片刻再找角色")
        self.last_request[pid] = now
        recent = tuple(item["text"] for item in self.history[-24:] if item.get("asked_by") == pid)[-3:]
        item = self._push(
            "mechanism_line", text, pid=pid, asked_by=None if submit else pid,
            name=player.name, chat_color=player.chat_color,
            activity=ending.button if submit else self.case.roles[role].label if role else "对话",
            reply=reply, surface_quote=quote,
        )
        progress = None if submit else player.track_question(text, reply, quote, retry_id)
        turn = HostTurn(self.round_id, pid, role, text, submit, recent, frozenset(self.evidence),
                        item["seq"], reply, quote, progress)
        self.turns[pid] = turn
        return turn

    async def answer_turn(self, turn: HostTurn) -> None:
        player = self.players.get(turn.pid)
        case = self.case
        try:
            if turn.submit:
                reply = await host.mechanism_solution(turn.text, {key: item.check for key, item in case.ending.criteria.items()})
            else:
                reply = await self._interpret_turn(turn)
            usage = reply.pop("_usage", None)
            if usage and player:
                try:
                    store.log_usage(
                        player.user_id, player.name, self.id, "mechanism",
                        turn.text, "机制交答" if turn.submit else "角色回应", **usage,
                    )
                except Exception:  # noqa: BLE001
                    log.exception("mechanism usage write failed")
            if self._current_turn(turn):
                if turn.submit:
                    self._apply_submission(turn, reply)
                else:
                    self._apply_reply(turn, reply)
                    if turn.progress:
                        turn.progress.status = "answered"
        except Exception:  # noqa: BLE001
            log.warning("mechanism host unavailable in %s", self.id)
            if self._current_turn(turn):
                if turn.progress:
                    turn.progress.status = "failed"
                self._push("mechanism_line", "主持服务暂时没接上，可以重试。场景操作仍可继续。", name="场记",
                           reply=self._message_reference(turn.message_seq))
        finally:
            if self.turns.get(turn.pid) is turn:
                self.turns.pop(turn.pid)

    def _current_turn(self, turn: HostTurn) -> bool:
        return self.phase == "playing" and self.round_id == turn.round_id and self.turns.get(turn.pid) is turn

    async def _interpret_turn(self, turn: HostTurn) -> dict:
        case = self.case
        options = {
            "claim": {key: claim.statement for key, claim in case.claims.items()},
            "inspect": {key: action.intent or action.label for key, action in case.actions.items()},
            "dialogue": {key: dialogue.intent for key, dialogue in case.dialogue.items()},
        }
        references = {}
        if turn.reply:
            references["message"] = {key: turn.reply[key] for key in ("name", "text")}
        if turn.surface_quote:
            references["surface"] = turn.surface_quote["text"]
        return await host.mechanism_intent(turn.text, options, list(turn.recent), case.host_brief, **references)

    async def _recheck(self, item: dict) -> dict:
        turn = self.review_turns[item["seq"]]
        return await self._interpret_turn(turn)

    def _apply_review(self, item: dict, result: dict) -> bool:
        # 复核只校正台词。即使模型改判为场景操作，也不会补执行或公布新物证。
        if result["kind"] == "inspect":
            item["review_note"] = "请在场景中主动执行操作，再核对角色反应。"
            return False
        line = self._reply_line(self.review_turns[item["seq"]], result)
        if line == item["text"]:
            return False
        item["original_answer"] = item["text"]
        item["text"] = line
        return True

    def _apply_reply(self, turn: HostTurn, reply: dict) -> None:
        kind, key = reply["kind"], reply.get("key")
        original = self._message_reference(turn.message_seq)
        if kind == "inspect":
            self.inspect(turn.pid, key, reply=original)
            return
        item = self._push("mechanism_line", self._reply_line(turn, reply), name=self.case.host_name, to=turn.pid,
                          reply=original, reviewable=True)
        self.review_turns[item["seq"]] = turn

    def _reply_line(self, turn: HostTurn, reply: dict) -> str:
        kind, key = reply["kind"], reply.get("key")
        case = self.case
        line = "角色暂时没有可以确认的信息。"
        if kind == "dialogue":
            branch = next((branch for branch in case.dialogue[key].branches
                           if available_rule(branch, turn.actions, turn.role)), None)
            if branch:
                line = branch.lines[min(len(branch.lines) - 1, reply["variant"])]
        elif kind == "claim":
            role = case.roles[turn.role] if turn.role else case.unassigned
            if role.mode == "silent":
                line = role.silence
            else:
                claim = case.claims[key]
                corrected = claim.corrected_by and turn.actions.issuperset(claim.corrected_by)
                fact = claim.truth if claim.belief is None or corrected else claim.belief
                truth = fact != reply["negated"]
                if role.mode == "invert":
                    truth = not truth
                line = "「是。」" if truth else "「不是。」"
                if reply["variant"]:
                    line = f"{case.host_name}停了一下。{line}"
        elif kind == "clarify":
            line = "「你说了几件事。挑一件问，或者说说你要做什么。」"
        return line

    def _apply_submission(self, turn: HostTurn, reply: dict) -> None:
        ending = self.case.ending
        if not available_rule(ending, self.evidence, self.roles.get(turn.pid)):
            line = ending.blocked
        else:
            line = next((item.feedback for key, item in ending.criteria.items() if not reply.get(key)), None)
            if line is None:
                self._finish("solved")
                return
        self._push("mechanism_line", line, name=self.case.host_name, to=turn.pid, reply=self._message_reference(turn.message_seq))

    def abandon_scene(self, pid: str) -> None:
        self._require_host(pid)
        self.active_player(pid)
        self._finish("given_up")

    def _finish(self, outcome: str) -> None:
        self._record_reveal([player.user_id for player in self.players.values() if player.online])
        self.phase = "revealed"
        self.outcome = outcome
        for turn in self.turns.values():
            if turn.progress:
                turn.progress.status = "cancelled"
        self.turns.clear()
        ending = self.case.ending
        relevant = set(ending.requires)
        relevant.update(step.source for step in ending.timeline if step.source)
        pending = list(relevant)
        while pending:
            for dependency in self.case.actions[pending.pop()].requires:
                if dependency not in relevant:
                    relevant.add(dependency)
                    pending.append(dependency)
        events = award_events(self.history, relevant_evidence=relevant)
        self.round_awards = RoundAwards(self.round_id, self.case.title, events,
                                        status="queued" if events else "complete")
        self.full_review = {
            "story": [{"text": step.reveal, **self.evidence_credit.get(step.source, {})} for step in ending.timeline]
                     or [{"text": line} for line in ending.truth.splitlines() if line.strip()],
            "clues": [{"text": self.case.actions[key].text, **credit} for key, credit in self.evidence_credit.items()],
            "exclusions": [],
        }
        if outcome == "solved":
            self._push("mechanism_line", self.case.ending.solved, name="场记")

    def _record_reveal(self, viewers: list[int]) -> None:
        store.record_puzzle_reveals(self.case_history_key(self.case.id), viewers, self.round_id)
        self.reveal_viewers.update(viewers)

    def private_state(self, pid: str) -> dict:
        state = super().private_state(pid)
        state["mechanism_evidence"] = [
            {"id": key, "label": action.label, "text": action.text}
            for key, action in self.case.actions.items()
            if key in self.private_evidence.get(pid, set()) and key not in self.evidence
        ]
        if self.phase == "revealed":
            state["round_review"] = self.full_review
        return state

    def causal_sources(self) -> dict[int, dict]:
        return {
            row["seq"]: {
                "seq": row["seq"], "text": row["text"], "verdict": "共享证物",
                "finder": {"id": row["finder_pid"], "name": row["finder_name"]},
            }
            for row in self.history if row.get("evidence_id") and not row.get("to")
        }

    def table_cards(self) -> dict[str, list[dict]]:
        confirmed, pending = [], {}
        for item in self.history:
            if item.get("evidence_id"):
                confirmed.append({**item, "name": item["finder_name"]})
            elif item.get("asked_by") and (key := table_question_key(item["text"])):
                pending[key] = item
        return {"confirmed": confirmed, "excluded": [], "pending": list(pending.values())}

    def snapshot(self) -> dict:
        state = super().snapshot()
        case = self.case
        labels = {step.id: step.label for step in case.ending.timeline}
        state["mechanism"] = {
            "case_id": case.id,
            "cases": self.list_cases() if self.phase == "lobby" else [],
            "title": case.title,
            "surface": case.surface,
            "host_name": case.host_name,
            "role_label": case.role_label,
            "roles": [{"id": key, "label": role.label} for key, role in case.roles.items()],
            "holders": dict(self.roles),
            "objects": [{"id": key, "label": action.label, "text": action.text if key in self.evidence else ""}
                        for key, action in case.actions.items()],
            "timeline": [{"id": key, "label": labels[key]} for key in self.timeline_order]
                        if self.phase == "playing" else [],
            "ending_button": case.ending.button,
            "explain_ending": bool(case.ending.criteria),
            "pending": list(self.turns),
            "clue_followers": {str(seq): len(followers) for seq, followers in self.clue_followers.items()},
            "outcome": self.outcome,
            "reveal": case.ending.truth if self.phase == "revealed" else "",
        }
        return state
