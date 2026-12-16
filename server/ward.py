"""病区坐标以米计。客户端预测步行，服务端校验路线、视线和持续观察。"""
from dataclasses import dataclass, field
import math
import time

START = dict(x=0, z=10, yaw=0, pitch=0, low=False, torch=True)
# x, z, width, depth, height. 同一份边界也用于客户端移动。
FIXED = [
    (-1.3, 3, .7, .15, 3.25), (1.3, 3, .7, .15, 3.25),
    (-1.95, -2.33, 1.13, 2.35, .86), (1.95, -2.33, 1.13, 2.35, .86),
    (-3.03, -3.49, .68, .65, .85), (3.03, -3.49, .68, .65, .85),
    (1.19, 6, .68, 1.24, 1.02), (-1.3, 8.15, .55, 2.05, .88),
    (-4.15, 1.9, .62, 1.47, 2.12), (4.1, 1.86, .7, 1.55, 1.03),
    (0, -2.01, .09, 3.84, .23), (0, .07, 1.58, .24, 1.94),
    (-1.08, -2.93, .31, .31, 1.95),
]
# 名称、中心点、准星容差半径、可触及的距离。
TARGETS = {
    "door": ("病房门", -.08, 1.4, 3, .88, 2),
    "chart": ("值班夹", 1.15, 1.08, 6, .29, 1.6),
    "curtain": ("隔帘", 0, 1.4, -1.25, .55, 1.75),
    "glass": ("床尾镜", 0, 1.34, .07, .48, 1.8),
    "palm": ("墙上的污痕", -2.39, 1.49, -3.982, .19, 1.67),
    "tube": ("输液瓶", -1.08, 1.59, -2.93, .16, 1.36),
    "wrap": ("床底", 2.02, .13, -1.34, .22, 1.42),
    "sheet": ("17 床的床单", -1.95, .87, -2.26, .43, 1.7),
    "lamp": ("床头灯", 3.04, 1.16, -3.48, .29, 1.72),
}
OBSERVE = ("palm", "tube", "wrap", "sheet", "pressure")
RADIUS = .21
# 纸面字样只随获准入场者的房间状态送达，不打入公开前端资源。
PAGES = [
    ["病区     三层西区   307 室", "17 床     床位保留", "18 床     留观", "结清     1991 — 1998", "缴费人     18 床", "经办     夜班护士"],
    ["17 床     男     26 岁", "既往外伤史", "右手小指末节缺失", "家属签字     弟", "转归     已故", "一九九一年十一月十七日"],
]


def layout(s):
    blocks = list(FIXED)
    # 帘子上方导轨与下方矮隔栏不可穿越。收帘后只剩隔栏阻挡步行。
    depth = (3.45, 2.28, .38)[s["curtain"]]
    blocks.append((0, -3.94 + depth / 2, .09, depth, 2.87))
    if not s["door"]:
        blocks.append((0, 3, 1.91, .13, 2.46))
    targets = dict(TARGETS)
    targets["curtain"] = ("隔帘", 0, 1.4, -4.1 + depth, .51, 1.8)
    if not s["glass"] and s["curtain"] == 0 and s["lamp"]:
        targets["pressure"] = ("帘布上的影子", .095, 1.54, -2.59, .33, 1.66)
    if s["door"]:
        targets["door"] = ("病房门", -1.04, 1.24, 3, .38, 1.78)
    return dict(blocks=blocks, targets=targets, radius=RADIUS, start=START)


def clear(x, z, blocks):
    width = 1.65 if z > 2.8 else 4.5
    return (-4 + RADIUS < z < 11.5 - RADIUS and abs(x) < width - RADIUS and
            all(abs(x-bx) >= w/2 + RADIUS or abs(z-bz) >= d/2 + RADIUS
                for bx, bz, w, d, _ in blocks))


def aimed(pose, target, blocks):
    _, tx, ty, tz, radius, reach = target
    x, z = pose["x"], pose["z"]
    y = .69 if pose["low"] else 1.61
    dx, dy, dz = tx-x, ty-y, tz-z
    dist = math.hypot(dx, dy, dz)
    if dist > reach:
        return False
    yaw, pitch = pose["yaw"], pose["pitch"]
    dot = math.sin(pitch)*dy - math.cos(pitch)*(math.sin(yaw)*dx + math.cos(yaw)*dz)
    if dot <= 0 or dist*dist - dot*dot > radius*radius:
        return False
    # 步进至物件表面，排除目标自身占据的体积。
    for i in range(1, 36):
        t = i / 36
        for bx, bz, w, d, height in blocks:
            if (abs(tx-bx) <= w/2+.025 and abs(tz-bz) <= d/2+.025 and ty <= height+.06):
                continue
            if y+t*dy < height and abs(x+t*dx-bx) < w/2 and abs(z+t*dz-bz) < d/2:
                return False
    return True


@dataclass
class Visitor:
    pose: dict = field(default_factory=START.copy)
    at: float = 0
    credit: float = .38
    focus: str = ""
    since: float = 0
    reading: bool = False


@dataclass
class Ward:
    visitors: dict[str, Visitor] = field(default_factory=dict)

    def public(self, s, active):
        return {**layout(s), "pages": PAGES, "poses": {k: v.pose for k, v in self.visitors.items() if k in active}}

    def move(self, pid, msg, s):
        now = time.monotonic()
        person = self.visitors.setdefault(pid, Visitor())
        age = now - person.at
        if age < .045:
            return None
        pose = {k: msg.get(k) for k in START}
        if any(type(pose[k]) not in (int, float) or not -100 <= pose[k] <= 100
               for k in ("x", "z", "yaw", "pitch")) or any(type(pose[k]) is not bool for k in ("torch", "low")):
            raise ValueError("无效的病区位置")
        if abs(pose["pitch"]) > math.pi/2:
            raise ValueError("无效的视线")
        data = layout(s)
        x, z = person.pose["x"], person.pose["z"]
        dx, dz = pose["x"]-x, pose["z"]-z
        distance = math.hypot(dx, dz)
        person.credit = min(1.25, person.credit + age*3.55)
        person.at = now
        steps = max(1, math.ceil(distance/.06))
        if distance > person.credit or any(not clear(x+dx*i/steps, z+dz*i/steps, data["blocks"])
                                           for i in range(1, steps+1)):
            return {"correction": person.pose}
        person.credit -= distance
        person.pose = pose
        focus = next((key for key in OBSERVE if key in data["targets"] and
                      (not pose["torch"] if key == "pressure" else pose["torch"]) and
                      (key != "wrap" or pose["low"])
                      and aimed(pose, data["targets"][key], data["blocks"])), "")
        if focus != person.focus or age > .55:
            person.focus, person.since = focus, now
        if math.hypot(pose["x"]-1.15, pose["z"]-6) > 1.65:
            person.reading = False
        return {"pose": pose}

    def inspect(self, pid, action, s, found):
        person = self.visitors.get(pid)
        data = layout(s)
        target = data["targets"].get("chart" if action == "reverse" else action)
        if not person or not target or not aimed(person.pose, target, data["blocks"]):
            raise ValueError("走近一点，正对物件再试")
        if action in OBSERVE:
            now = time.monotonic()
            if person.focus != action or now-person.since < .65 or now-person.at > .55:
                raise ValueError("关掉手电，等眼睛适应暗处" if action == "pressure" else "用手电照稳，再仔细看一会儿")
            if action == "pressure":
                return "手电已经关了。每响一声喘息，布上便顶出五根手指的轮廓。", "pressure"
            if action == "palm":
                return "掌印有五根指头。最外边那根，只印到了第二节。", "palm"
            if action == "tube":
                return "瓶上铅笔画的刻度写着昨夜的时间。液面一分都没低。", "tube"
            if action == "wrap":
                return "床底滚着一卷拳赛绷带。日期是昨晚，内侧一片暗红。", "wrap"
            if s["glass"] or s["curtain"] == 2:
                if "stain" in found:
                    return "同一道褶子还在，刚才的血只剩下一圈浅印。", "faded"
                return "空床上只有一圈褐色的旧印。", "faded"
            if "faded" in found:
                return "没人碰过床单。那圈旧印里面又渗出了鲜血。", "stain"
            return "床单中央湿透了。输液管垂在床边，没沾到枕头。", "stain"
        if action == "chart":
            person.reading = True
            return "同一张缴费单上，两张床的床费连交了七年。", "chart"
        if action == "reverse":
            if not person.reading:
                raise ValueError("先拿起值班夹")
            return "背面病史栏记着一处旧伤，右手小指末节缺失。", "reverse"
        if action == "door":
            if s["door"] and any(abs(v.pose["z"]-3) < .286 and abs(v.pose["x"]) < 1.17
                                 for v in self.visitors.values()):
                raise ValueError("门口还有人")
            s["door"] = not s["door"]
        elif action == "lamp":
            s["lamp"] = not s["lamp"]
        elif action == "curtain":
            s["curtain"] = (s["curtain"]+1) % 3
        elif action == "glass":
            s["glass"] = not s["glass"]
        # 改变实验条件后，不能沿用之前的观察时长。
        for visitor in self.visitors.values():
            visitor.focus = ""
        # 动作自身不揭示结论。玩家必须回看现场才会记入新的发现。
        return "", None
