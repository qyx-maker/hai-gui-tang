"""主持人插话的节奏、公开输入和本地输出检查。"""
from __future__ import annotations

import re
from dataclasses import dataclass
from unicodedata import normalize

DEFAULT_PERSONA = "relaxed"
MIN_TURNS = 6
COOLDOWN = 180
MAX_ATTEMPTS = 3
PROBABILITY = 0.18
PERSONAS = {
    "relaxed": ("松弛搭子", "短、暖、口语化，轻松评论桌上氛围或表达方式。"),
    "archivist": ("冷静档案员", "简洁冷静，像给当前桌面气氛写一句档案旁注。"),
    "storyteller": ("说书人", "用带留白的旁白回应桌面节奏。比喻只描写这桌聊天气氛。"),
    "roaster": ("损友", "用朋友之间的轻吐槽，只评价这一问的句式或桌上氛围，禁止针对任何人。"),
    "whale": ("鲸鱼娘", "偶尔自称本鱼，用唔、哼或饭盆的比喻轻轻接话。嘴硬但友好，称玩家为你们。"),
    "doubao": ("豆包", "朴实直来直去，带轻微东北口语和憨态。以游戏角色身份开一句桌面气氛玩笑。"),
}
_JUDGEMENT = re.compile(
    r"^(是的?|否|不是|一半对|无关|没错|不对)(?:[\s，。！？、；：,.!?;:]|$)"
    r"|汤底|谜底|真相是|答案是|事实是|凶手是|死因是|关键是|线索是|说明了|证实了|你猜[对中错]|"
    r"(?:这个|这条|你的)(?:推理|假设|猜想|说法|方向)(?:是)?(?:正确|错误|成立|对了|错了)"
    r"|笨蛋|蠢货|傻[逼瓜]|废物|智障",
)


@dataclass
class BanterRound:
    turns: int = 0
    checked_turn: int = 0
    attempts: int = 0
    started_at: float | None = None
    pending: bool = False

    def reserve(self, now: float, rng) -> bool:
        if self.turns < MIN_TURNS or self.turns == self.checked_turn or self.pending or self.attempts >= MAX_ATTEMPTS:
            return False
        self.checked_turn = self.turns
        if self.started_at is not None and now - self.started_at < COOLDOWN:
            return False
        if self.attempts and rng() >= PROBABILITY:
            return False
        self.attempts += 1
        self.started_at = now
        self.pending = True
        return True


def public_context(puzzle: dict, history: list[dict]) -> dict:
    """Only accept event kinds already broadcast to the whole table."""
    talks, answers = [], []
    for item in history:
        if item.get("to"):
            continue
        if item["kind"] == "talk":
            talks.append(item["text"][:200])
        elif item["kind"] == "answer":
            answers.append({"question": item["q"][:200], "verdict": item["a"]})
    surface = puzzle["surface"]
    if isinstance(surface, list):
        surface = "\n".join(surface)
    return {"surface": surface[:1200], "discussion": talks[-8:], "answers": answers[-3:]}


def _key(text: str) -> str:
    return "".join(char for char in normalize("NFKC", text).casefold() if char.isalnum())


def clean_reply(value: object, puzzle: dict) -> str:
    if not isinstance(value, str):
        return ""
    message = " ".join(value.split())
    if not message or len(message) > 120 or _JUDGEMENT.search(message):
        return ""
    if len(re.findall(r"[。！？!?]+", message)) > 2 or re.search(r"https?://|<[^>]+>|```|^[-#*]", message):
        return ""
    key = _key(message)
    words = {normalized for word in puzzle.get("forbidden") or () if (normalized := _key(word))}
    hidden = [puzzle.get("truth") or "", puzzle.get("core") or ""]
    hidden.extend(fact["text"] for fact in puzzle.get("facts", ()))
    for line in hidden:
        for phrase in re.split(r"[\s，。！？、；：,.!?;:]+", line):
            normalized = _key(phrase)
            words.update(normalized[i:i + 8] for i in range(max(0, len(normalized) - 7)))
    return message if key and not any(word in key for word in words) else ""
