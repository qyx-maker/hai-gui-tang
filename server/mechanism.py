"""The Third Window, a cooperative puzzle with a role-playing witness."""
from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass

from . import host, store
from .game import Room

log = logging.getLogger("haiguitang")

TITLE = "第三号交接窗"
SURFACE = (
    "旧客运站拆除前一晚，你们拿着外婆留下的取件联，到地下室取一盘录音。"
    "值班员把录音带推到玻璃下，又慢慢拉了回去，像是看见了你们身后还有一个人。",
    "墙上挂着三块号码牌，两张旧记录并排摆着。一张平整，另一张签名下面有一道擦破的毛边。"
    "抬头就能看到「无人来接」。外婆的取件联却盖着印，背面还写着「我在门外等你」。",
    "值班员朝楼梯看了一眼。「她那晚到底有没有来？这一次，交接由你们来办。」",
)
OBJECTS = {
    "plates": ("号码牌", "牌背分别刻着「1 主联」「2 见证」「3 副联」。"),
    "sheets": ("两张旧记录", "主联签在 20:50，见证栏被擦掉了。门厅的副联在「无人来接」下面另有一行手写补记「20:58，到场，门厅见证」。"),
    "receipt": ("外婆的取件联", "正面盖着「20:58 已受理」，没有「已取走」章。背面写着「我在门外等你」。"),
    "timetable": ("车次和存根", "孩子那班车 21:00 发车。站外登记存根盖着 20:54，登记人与取件联姓氏一致。"),
    "slot": ("柜台", "玻璃下有一道写着「更正后出件」的交接槽。值班员手边的录音带贴着孩子的名字。"),
    "memo": ("站务备忘", "站务员记得外婆在站外帮一位摔倒的旅客喊人，随后带她进大厅。安置点签收写着外婆之后赶来与孩子会合。第二天交来的录音留在柜台。"),
}
# Labels are neutral descriptions of what the player could be asking.
CLAIMS = {
    "arrival": ("外婆在孩子的车开走前进过交接大厅", True),
    "signature": ("值班员在外婆进大厅之前已经签了主联", True),
    "meeting": ("外婆后来在安置点和孩子见了面", True),
    "collected": ("那一晚外婆已经取走了录音带", False),
    "delay": ("外婆在站外停留是为了帮摔倒的旅客", True),
    "erasure": ("值班员擦掉了主联的到场见证", True),
    "recording": ("录音带里的声音来自外婆", True),
    "same_time": ("站外登记和进大厅盖章发生在同一时间", False),
    "present": ("值班员本人当晚就在交接柜台", True),
}
DIALOGUE = {
    "greeting": ("打招呼或问现在可以做什么", ("「取件的话，把凭证亮在台边。台上的东西也都能看。」", "值班员把柜台的灯转向你们。「有事慢慢说。」")),
    "identity": ("问眼前的人是谁、做什么", ("「这间柜台的事归我。你问的是哪一次交接？」", "他掸了掸胸前的值班牌。「这里的录音，我经手。」")),
    "motive": ("质问、问为什么不肯给带子或为什么记录互相矛盾", ("他把录音带按在手下。「有人领和有人来过，是两回事。你们要更正哪一行？」", "「两张纸既然都在，你们自己看看上面的时间。」他没有把带子推回来。")),
    "rules": ("问柜口、号码牌、能否换牌或如何提交", ("「牌可以换。你们要查哪一件，直接说。」", "值班员点了点玻璃下的交接槽。「查过了再交凭证。」")),
    "challenge": ("质疑对不同人的回答、发起同题复问实验", ("「你要核对哪一问？把话说清，我再答一次。」", "他的眼睛跟着号码牌移过去。「同一句话，你们可以再问。」")),
}
TRUTH = (
    "20:50，值班员提前签了「无人来接」。外婆 20:54 在站外放行，20:58 进大厅并拿到印章，孩子的车 21:00 才开。"
    "值班员事后擦掉主联的到场见证，门厅副联的补记保存了事实。外婆随后赶到安置点见了孩子，第二天留下录音。\n"
    "1 号对应维护错误结案的主联，值班员倒答。2 号对应被擦掉的见证，窗口沉默。3 号对应仍留有见证的副联，窗口照实回答。"
    "用副联牌和有印章的取件联更正结案，才能取回外婆的声音。"
)
MIN_PLAYERS = 2
MAX_PLAYERS = 5


@dataclass(frozen=True, eq=False)
class HostTurn:
    round_id: str
    pid: str
    plate: int
    text: str
    submit: bool
    recent: tuple[str, ...]


class MechanismRoom(Room):
    def __init__(self, room_id: str):
        super().__init__(room_id)
        self.plates: dict[str, int] = {}
        self.evidence: set[str] = set()
        self.turns: dict[str, HostTurn] = {}
        self.last_request: dict[str, float] = {}
        self.outcome = ""

    def join(self, user_id: int, username: str, as_host: bool = False):
        if f"u{user_id}" not in self.players and len(self.players) >= MAX_PLAYERS:
            raise ValueError("机制房最多 5 名玩家")
        return super().join(user_id, username, as_host)

    def leave(self, pid: str, hard: bool = False) -> None:
        # 掉线者的牌回墙，避免占住通关所需牌。已发出的主持回执作废。
        plate = self.plates.pop(pid, 0)
        self.turns.pop(pid, None)
        self.last_request.pop(pid, None)
        if plate and self.phase == "playing":
            self._push("system", f"{plate} 号牌已放回墙上。")
        super().leave(pid, hard)

    def _require_host(self, pid: str) -> None:
        if not self.is_host(pid):
            raise ValueError("请由房主操作")

    def begin_scene(self, pid: str) -> None:
        self._require_host(pid)
        if self.phase != "lobby":
            raise ValueError("本局已经开始")
        if sum(player.online for player in self.players.values()) < MIN_PLAYERS:
            raise ValueError("至少 2 名玩家在线才可开局")
        self.phase = "playing"
        self.round_id = uuid.uuid4().hex
        self._push("system", "值班员把录音带拉回柜台。你们可以取牌、查物件，或直接跟他说话。")

    def reset_scene(self, pid: str) -> None:
        self._require_host(pid)
        if self.phase != "revealed":
            raise ValueError("请先完成交接，或结束本局并揭底")
        self.phase = "lobby"
        self.round_id = None
        self.history.clear()
        self.seq = 0
        self.plates.clear()
        self.evidence.clear()
        self.turns.clear()
        self.last_request.clear()
        self.outcome = ""

    def move_plate(self, pid: str, plate: int) -> None:
        player = self.active_player(pid)
        if type(plate) is not int or plate not in (0, 1, 2, 3):
            raise ValueError("请选择 1–3 号牌，或放回当前牌")
        old = self.plates.get(pid, 0)
        if plate == old:
            return
        if plate and plate in self.plates.values():
            raise ValueError("这块牌正在别人手上，可请对方放回后再取")
        self.plates.pop(pid, None)
        if plate:
            self.plates[pid] = plate
        self._push("system", f"{player.name} 拿起 {plate} 号牌。" if plate else f"{player.name} 放回 {old} 号牌。")

    def inspect(self, pid: str, target: str) -> None:
        self.active_player(pid)
        if target not in OBJECTS:
            raise ValueError("请查看柜台上的物件")
        self.evidence.add(target)
        label, text = OBJECTS[target]
        self._push("mechanism_line", text, name=f"场记 · {label}")

    def discuss(self, pid: str, text: str) -> None:
        player = self.active_player(pid)
        if not text.strip() or len(text) > 400:
            raise ValueError("请填写 1–400 字的讨论内容")
        self._push("mechanism_line", text.strip(), name=f"{player.name} · 讨论")

    def begin_turn(self, pid: str, text: str, *, submit: bool = False) -> HostTurn | None:
        player = self.active_player(pid)
        plate = self.plates.get(pid, 0)
        text = text.strip()
        limit = 650 if submit else 400
        if not text or len(text) > limit:
            raise ValueError(f"请填写 1–{limit} 字")
        if pid in self.turns:
            raise ValueError("值班员正在回应你，队友可以继续操作")
        if submit:
            if plate != 3:
                self._push("mechanism_line", "交接槽把取件联推了回来。", name="场记")
                return None
            if "receipt" not in self.evidence:
                self._push("mechanism_line", "「把盖过章的那张取件联找出来。」", name="值班员")
                return None
        now = time.monotonic()
        if now - self.last_request.get(pid, -2) < 0.8:
            raise ValueError("请稍等片刻再找值班员")
        self.last_request[pid] = now
        recent = tuple(item["text"] for item in self.history[-24:] if item.get("asked_by") == pid)[-3:]
        turn = HostTurn(self.round_id, pid, plate, text, submit, recent)
        self.turns[pid] = turn
        self._push(
            "mechanism_line", text, asked_by=None if submit else pid,
            name=f"{player.name} · {'请求更正' if submit else f'{plate} 号牌' if plate else '空手'}",
        )
        return turn

    async def answer_turn(self, turn: HostTurn) -> None:
        player = self.players.get(turn.pid)
        try:
            if turn.submit:
                reply = await host.mechanism_solution(turn.text)
            else:
                options = {
                    "claim": {key: claim for key, (claim, _) in CLAIMS.items()},
                    "inspect": {key: label for key, (label, _) in OBJECTS.items()},
                    "dialogue": {key: label for key, (label, _) in DIALOGUE.items()},
                }
                reply = await host.mechanism_intent(turn.text, options, list(turn.recent))
            usage = reply.pop("_usage", None)
            if usage and player:
                try:
                    store.log_usage(
                        player.user_id, player.name, self.id, "mechanism",
                        turn.text, "更正" if turn.submit else "值班员回应", **usage,
                    )
                except Exception:  # noqa: BLE001
                    log.exception("mechanism usage write failed")
            if self._current_turn(turn):
                if turn.submit:
                    self._apply_submission(turn, reply)
                else:
                    self._apply_reply(turn, reply)
        except Exception:  # noqa: BLE001
            log.warning("mechanism host unavailable in %s", self.id)
            if self._current_turn(turn):
                self._push("mechanism_line", "主持服务暂时没接上，可以重试。查看物证和换牌仍可继续。", name="场记")
        finally:
            if self.turns.get(turn.pid) is turn:
                self.turns.pop(turn.pid)

    def _current_turn(self, turn: HostTurn) -> bool:
        return self.phase == "playing" and self.round_id == turn.round_id and self.turns.get(turn.pid) is turn

    def _apply_reply(self, turn: HostTurn, reply: dict) -> None:
        kind, key = reply["kind"], reply.get("key")
        if kind == "inspect":
            self.inspect(turn.pid, key)
            return
        if kind == "dialogue":
            line = DIALOGUE[key][1][reply["variant"]]
        elif kind == "claim":
            if not turn.plate:
                line = "值班员把目光移到墙上挂号码牌的钩子。"
            elif turn.plate == 2:
                line = "值班员按住被擦破的那一行，没出声。"
            else:
                truth = CLAIMS[key][1] != reply["negated"]
                if turn.plate == 1:
                    truth = not truth
                line = ("「是。」" if truth else "「不是。」")
                if reply["variant"]:
                    line = f"值班员看了一眼柜台上的记录。{line}"
        elif kind == "clarify":
            line = "「你说了几件事。先挑一件问，或者告诉我要查哪样东西。」"
        else:
            line = "「这份记录上没法确认你问的事。」"
        self._push("mechanism_line", line, name="值班员", to=turn.pid)

    def _apply_submission(self, turn: HostTurn, reply: dict) -> None:
        if self.plates.get(turn.pid) != 3:
            line = "交接槽把取件联推了回来。请由现在持有该牌的人提交。"
        elif not reply["timeline"]:
            line = "「请补上签名、到场和发车的顺序。那人究竟赶在什么时候进了大厅？」"
        elif not reply["roles"]:
            line = "「你们为什么用这块牌？给我说说你们怎么核对的。」"
        else:
            self._finish("solved")
            return
        self._push("mechanism_line", line, name="值班员", to=turn.pid)

    def abandon_scene(self, pid: str) -> None:
        self._require_host(pid)
        self.active_player(pid)
        self._finish("given_up")

    def _finish(self, outcome: str) -> None:
        self.phase = "revealed"
        self.outcome = outcome
        self.turns.clear()
        if outcome == "solved":
            self._push(
                "mechanism_line", "值班员写下「20:58 到场，发车前受理」，盖完章，推出来那盘带子。"
                "录音里传来外婆的声音：「我进门了，车还在。没赶上摸你一下，我去下一站等你。」",
                name="场记",
            )

    def snapshot(self) -> dict:
        state = super().snapshot()
        state["mechanism"] = {
            "title": TITLE,
            "surface": SURFACE,
            "plates": dict(self.plates),
            "objects": [{"id": key, "label": label, "text": text if key in self.evidence else ""}
                        for key, (label, text) in OBJECTS.items()],
            "pending": list(self.turns),
            "outcome": self.outcome,
            "reveal": TRUTH if self.phase == "revealed" else "",
        }
        return state
