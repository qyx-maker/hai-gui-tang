"""普通汤的可选现场实验。场景状态全员同步，近看和听音设置只留在本机。"""
from dataclasses import dataclass, field
import re

from .library import HALL_PUZZLES

MIRROR, GONG, WELL = "slow_reflection", "the_fourth_beat", "sealed_well"
INITIAL = {
    MIRROR: {"minute": 0, "lit": True, "seated": False, "offered": False},
    GONG: {"home": False, "hits": 0, "reply": False},
    WELL: {"pulled": False, "dust": False, "pile": False, "traced": False},
}
_SEEDS = {p["id"]: p for p in HALL_PUZZLES if p["id"] in INITIAL}


def available(puzzle: dict) -> bool:
    seed = _SEEDS.get(puzzle["id"])
    return bool(seed and puzzle.get("source", "builtin") == "builtin" and all(
        puzzle.get(k) == seed[k] for k in ("title", "surface", "truth", "core", "facts", "keystones")
    ))


@dataclass
class Scene:
    puzzle_id: str
    revision: int = 0
    found: dict[str, dict] = field(default_factory=dict)
    last: dict = field(default_factory=dict)
    objects: dict = field(init=False)

    def __post_init__(self):
        self.objects = INITIAL[self.puzzle_id].copy()

    def public(self) -> dict:
        return {"revision": self.revision, "objects": self.objects.copy(),
                "last": self.last.copy(), "found": list(self.found.values())}

    def act(self, name: str, msg: dict):
        if type(msg.get("revision")) is not int or msg["revision"] != self.revision:
            raise ValueError("现场已经变化，请按当前状态再试")
        action = msg.get("action")
        if not isinstance(action, str):
            raise ValueError("请指定现场动作")
        run = {MIRROR: self.mirror, GONG: self.gong, WELL: self.well}[self.puzzle_id]
        note, key = run(action)
        self.revision += 1
        self.last = dict(name=name, action=action, note=note)
        if key:
            self.found.setdefault(key, dict(name=name, note=note))

    def mirror(self, action):
        s = self.objects
        if action == "lamp":
            s["lit"] = not s["lit"]
            if s["lit"]:
                return "台灯重新亮了。", None
            return "关掉今晚的灯。镜框里，昨天的光仍照在柜门上。", "light"
        if action == "position":
            s["seated"] = not s["seated"]
        elif action in ("m0", "m1", "m2"):
            s["minute"] = int(action[1])
        elif action == "tie":
            if s["minute"] != 2:
                return "发圈还攥在手里。耳后很静。", None
            s["offered"] = not s["offered"]
            if not s["offered"]:
                return "我把发圈收了回来。", None
            return "发圈还没离开指尖，耳后已响了两声。声音从身后传来。", "bells"
        else:
            raise ValueError("卧室里没有这个动作")
        s["offered"] = False
        if s["seated"]:
            if s["minute"]:
                return "把往常坐姿的轮廓对准椅背，柜缝恰好被后脑挡住，连一线光都不剩。", "blocked"
            return "比照平日的坐姿，头正对两扇柜门之间。", None
        if s["minute"] == 1:
            return "昨夜十一点零一分，椅子上没人。柜缝却从里面撑开了。", "seam"
        if s["minute"] == 2:
            return "柜缝下探出两点铜光。停在椅背上方，分开、交叠，又停住了。", "wrist"
        return "昨夜十一点整。柜门合着，椅背前空无一人。", None

    def gong(self, action):
        s = self.objects
        if action in ("walk", "again"):
            if action == "walk":
                s["home"] = not s["home"]
            s.update(hits=0, reply=False)
            if s["home"]:
                return "自家门前。锣背只有一道刻痕，钥匙还挂在我脖子上。", "home"
            return "陈家门前。白布还没摘，锣背有两道刻痕。", "chen"
        if action == "strike" and s["hits"] < 4:
            s["hits"] += 1
            if not s["reply"]:
                return f"第 {s['hits']} 锣。余音还在。", None
        elif action == "listen" and not s["reply"] and s["hits"]:
            s["reply"] = True
        else:
            raise ValueError("这一更不能再这样敲了，重新试一次")
        house = "我家" if s["home"] else "陈家"
        total = s["hits"] + 1
        if total == 4:
            return f"{house}三锣一应，门闩纹丝不动。", house + "four"
        if total == 5:
            return f"{house}四锣一应。锁还挂着，门闩却在往上抬。", house + "five"
        return f"{house}只应了一声。还差 {4-total} 响，门闩开始颤了。", house + "short" + str(total)

    def well(self, action):
        s = self.objects
        if action == "pour":
            s["dust"] = True
            return "倒进井里的土带着碎瓦。堂屋里，三只碗里各有一角，断口可以拼拢。", "dust"
        if action == "table":
            s["pulled"] = not s["pulled"]
            if s["pulled"]:
                return "三只碗在井底一齐挪动。井沿外那把搭着蓝被的小椅也露出来了。", "edge"
            return "推回原位。井沿重新挡住蓝被，堂屋里仍能看见它。", "return"
        if action == "place":
            if not s["pulled"]:
                return "墙和桌子贴得太紧，手伸不进去。", None
            s["pile"] = True
            return "堂屋里没看见人。那撮土却自己分成了五道。", "grooves"
        if action == "observe" and s["pulled"] and s["pile"]:
            s["traced"] = True
            return "从井口往下看，蓝被下有指尖在拨土。回到桌边，同一处只剩指痕。", "print"
        raise ValueError("这里没有这个动作")


# 只在精确匹配作者预置的单问和裁决、且已取得对应实证时，允许补一句双关。
ASIDES = {
    MIRROR: ("light", "镜(?:子)?里(?:面)?的灯(?:也)?(?:灭了|关了|熄灭了)吗", "否", "今晚的开关，你确实关了。"),
    GONG: ("我家four", "我家(?:也)?(?:凑够|凑齐)四响了吗", "是", "够了。你一个人在门外，倒也凑得齐。"),
    WELL: ("dust", "爸(?:爸)?把土(?:倒|撒)进井里了吗", "是", "他没往饭碗里倒。"),
}


def aside(scene_id: str, evidence: set, question: str, verdict: str) -> str:
    if scene_id not in ASIDES:
        return ""
    key, pattern, expected, line = ASIDES[scene_id]
    if key in evidence and verdict == expected and re.fullmatch(pattern + "[？?]?", question.strip()):
        return line
    return ""
