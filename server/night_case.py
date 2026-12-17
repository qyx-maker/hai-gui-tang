"""夜班总机 · 序章。坐标单位为米，北为 -Z。只有真实改变现场的操作才推进进度。"""
import math

ROLES = ("doctor", "nurse", "family", "orderly")
# x, z, yaw. Everyone starts facing their own work station.
SPAWNS = {
    "doctor": (-6, -7, 0), "nurse": (6, 7, math.pi),
    "family": (-11, 5, math.pi / 2), "orderly": (10.1, -3, -math.pi / 2),
}
# 职业旁路与设备分开。没有对应队员，仍可在院内找工具。
STATIONS = {
    "doctor": (-6, -9, "阅片窗 · 监护纸"),
    "nurse": (6, 9, "值班电话"),
    "family": (-13, 5, "探视门 · 铜环"),
    "orderly": (12, -3, "转运床 · 脚刹"),
    "tree": (-3, 0, "香樟树 · 失物袋"),
    "van": (6, -2, "旧救护车 · 随车箱"),
    "east": (12, 5, "东侧配电箱"),
    "west": (-13, -5, "西侧公告栏"),
}
TOOLS = {"tree": "family", "van": "doctor", "east": "orderly", "west": "nurse"}
TOOL_TEXT = {
    "tree": "一只拳套，内衬缝着两短一长的记号。探视门上的铜环也有这道刻痕。",
    "van": "找到记录纸的校准尺。拿到北楼阅片窗，能核对脉搏落在哪张床。",
    "east": "扳开保险盖，拿到转运床的备用刹车销。",
    "west": "抄下总机接线图。南楼电话的分机号和床号一致。",
}
# Obstacles are shared with the renderer and the local movement predictor.
BLOCKS = [(-3, 0, 2.4, 2.4), (6, -4.55, 2.42, 4.1), (11.96, -3, 1.4, 2.5),
          (-6, -9.25, 2.3, .75), (6, 9.25, 1.4, .75),
          (-13.3, 5, .75, 2.4), (-13.3, -5, .75, 2.3), (12.4, 5, 1, 1.4),
          (2.4, -6.8, .28, .28), (9.2, -6.8, .28, .28), (2.4, -1.5, .28, .28), (9.2, -1.5, .28, .28)]
MAP = dict(stations=STATIONS, blocks=BLOCKS, bounds=[13.6, 9.55])
TITLES = ("空床来电", "两个人的暗号", "交接", "天亮之前")
INTRO = (
    "凌晨两点十七分。307 的两张床，只接着一台监护仪。电话却从已经空了七年的那张床打来。",
    "救护车没有司机。转运床的脚轮在转，车身却一动不动。探视门后有人在等回应。",
    "床上那个人不再喘了。电话又响了一次。要把今晚的记录留给谁？",
    "交接完成。",
)
ENDING = {
    "record": "你让活人签了自己的名字。307 的空床第一次没有新血。北楼亮起一格阅片灯，玻璃后有人把七年的存根一张张翻了过来。",
    "repeat": "你又把账记在了死者名下。袖口的血止住了。天亮时，夹在车门里的缴费单多了一天，付款人却写着你的名字。",
}
CASE = {
    "surface": [INTRO[0]], "core": "空床代活人承伤，接线能把伤还给活人。",
    "truth": "17床哥哥七年前去世，18床弟弟是拳手。他让隔帘后的空床替自己承伤。"
             "活人的监护脉搏和空床的呼叫同步，第一次应回拨有脉搏的床。"
             "两人靠两短一长的敲击相认。松开转运床脚刹后敲出暗号，兄弟才可隔院相见。"
             "最后将记录交给18床是让活人承担，交给17床则继续转嫁。场内呼叫器会模仿，玩家文字可信。",
    "facts": [{"id": "f1", "text": "17床为空床，18床有脉搏"}, {"id": "f2", "text": "伤害能转移"},
              {"id": "f3", "text": "兄弟有自己的敲门节奏"}],
    "keystones": ["f1", "f2", "f3"],
}


def handover(s):
    if s["ending"]:
        return ENDING[s["ending"]]
    if s["stage"] == 0 and s["traced"]:
        return "北楼的记录纸已校准。向同伴核对脉搏，或回阅片窗复查。南楼电话还在响。"
    if s["stage"] == 1 and s["released"]:
        return f"转运床已松开。西侧铜环响过 {len(s['beats'])} 声，院门依然紧闭。"
    return INTRO[s["stage"]]


def fresh():
    return dict(stage=0, traced=False, released=False, beats="", ending="", revision=0)


def spawn(role):
    x, z, yaw = SPAWNS[role]
    return dict(x=x, z=z, yaw=yaw, pitch=0, low=False, torch=True)


def clear(x, z):
    return abs(x) < MAP["bounds"][0] and abs(z) < MAP["bounds"][1] and all(
        abs(x-bx) > w/2+.3 or abs(z-bz) > d/2+.3 for bx, bz, w, d in BLOCKS)


def target(pose):
    # Sight line across the central crossing, clear of the tree and ambulance.
    x, z = pose["x"], pose["z"]
    if -1.4 < x < 4.5 and 1 < z < 8:
        d = math.hypot(x, z+10)
        eye = .88 if pose["low"] else 1.61
        if (x*math.sin(pose["yaw"])+(z+10)*math.cos(pose["yaw"]) > d*.992
                and abs(pose["pitch"]-math.atan2(8.3-eye,d))<.135):
            return "window"
    if abs(pose.get("pitch", 0)) > 1.22:
        return ""
    for key, (x, z, _) in STATIONS.items():
        dx, dz = x-pose["x"], z-pose["z"]
        distance = math.hypot(dx, dz)
        if distance <= 2.55 and -dx*math.sin(pose["yaw"])-dz*math.cos(pose["yaw"]) > distance*.72:
            return key
    return ""


def operate(progress, player, station, option):
    """Return a private observation and whether a wrong experiment caused harm."""
    s, role = progress, player.role
    if station == "window":
        if s["stage"] >= 2:
            return "玻璃后没有人了。只剩一道擦向走廊的水印。", False
        if player.pose["x"] >= 1:
            return "从雨棚这侧看，三楼窗后空无一人。向西挪几步，从树东侧再看一次。", False
        detail = {
            "doctor": "手指抽动的节奏与监护纸完全同步。",
            "nurse": "那是已经撤销的床位，呼叫灯却还接着。",
            "family": "你认得手指的节奏。你们小时候隔门这样说晚安。",
            "orderly": "窗下没有脚印，只有一对折向西门的轮印。",
        }[role]
        return "一只手贴着玻璃，两下很短，第三下迟迟不松开。" + detail, False
    if station in TOOLS:
        player.tools.add(TOOLS[station])
        return TOOL_TEXT[station], False
    if station != role and station not in player.tools:
        where = next(STATIONS[k][2] for k, v in TOOLS.items() if v == station)
        return f"缺少操作凭据。请同伴接手，或去找「{where}」。", False
    if station == "doctor":
        s["traced"] = True
        return "校准后，17 床整条直线。18 床脉搏每跳一次，17 的呼叫灯便亮一次。纸背盖着「仅限在床者接听」。", False
    if station == "nurse":
        if option not in ("17", "18"):
            return ("按 1 接 17 床，按 2 接 18 床。交接簿旁写着「落款者承担今晚的伤」。"
                    if s["stage"] == 2 else "呼叫来自 17 床。先核对北楼监护纸，再按 1 回拨 17 床或 2 回拨 18 床。"), False
        if s["stage"] == 2:
            s.update(ending="record" if option == "18" else "repeat", stage=3)
            return "电话挂断。", False
        if s["stage"] != 0 or not s["traced"]:
            return "还没有新记录可接通。", False
        if option == "17":
            return "听筒里传来你自己的喘息。那张床没有心跳。", True
        s["stage"] = 1
        return "18 床接起了电话，转运雨棚下传来车轮声。", False
    if station == "orderly":
        if s["stage"] != 1:
            return "转运床锁着。值班电话接通后，电磁锁才会松开。", False
        s["released"] = True
        return "脚刹松开。床头刻着「怕吵醒你，我从来只敲三下」。", False
    if not s["released"] or s["stage"] != 1:
        return "铜环下贴着旧纸。等脚轮停稳，照兄弟的暗号敲门。", False
    if option not in ("short", "long"):
        clue = "你还记得，两短一长。" if role == "family" else "核对失物袋上的记号，或从树东侧抬头看北楼。"
        return "按 1 短叩，按 2 长叩。" + clue, False
    s["beats"] += "." if option == "short" else "-"
    if len(s["beats"]) == 3:
        ok = s["beats"] == "..-"
        s["beats"] = ""
        if not ok:
            return "门内敲回了第四声。你身上的伤又深了一层。", True
        s["stage"] = 2
        return "对楼那只手松开了。回值班电话决定交接。", False
    return "铜环撞在湿木上。", False
