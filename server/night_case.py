"""夜班总机 · 第一章。坐标单位为米，北为 -Z。只有真实改变现场的操作才推进进度。"""
import math
from collections import deque
from functools import lru_cache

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
TITLES = ("空床来电", "别吵醒他", "死者的夜班", "谁在流血", "别让她听见", "她学会了", "最后一眼", "门外的人", "天亮之前")
CLOCK = ("02 : 17", "02 : 31", "02 : 46", "03 : 12", "03 : 40", "04 : 06", "04 : 52", "05 : 13", "05 : 18")
INTRO = (
    "今晚拆楼。307 的两张床只接着一台监护仪。空了七年的那张床打来电话。一个男人小声说，妈睡了，别让她听见。",
    "听筒里有人一口一口地吐牙。雨棚下的转运床响了一声。再一声。第三声，有人从床垫里面敲了回来。",
    "门开了一条缝。一个蒙着眼的女人挤进雨里。她穿着医院的旧围裙，手里拖着一幅湿透的床帘。你刚才叫的是谁？",
    "磁带末尾，女人问医生，关灯行不行。医生说，试过了。紧接着是玻璃转动的声音。有人喊，把镜子转回去！",
    "隔着两面玻璃，你看见弟弟伸出手。她也听见了。她把帘子裹在转运床的检查镜上，低头，一针一针往里缝。",
    "镜子朝上了。听筒里响起你的敲门声，一模一样。她已经守在电话旁。她学会了。别再敲那扇门。",
    "线路接通。一个男人终于敢大声讲话了。『我一直跟人说是我养着他。你们别替我选。让我自己看看他。』",
    "原带翻了面。哥哥说，『两短一长是叫妈。我要是多敲一下，你就给我开门。』西门又响了。这一次，多了一声。",
    "天亮了。",
)
ENDING = {
    "record": "弟弟把镜子扶正。七年里每一次铃响都在他身上重新响了一遍。他痛得跪下，却没松手。玻璃上，一根根蜷了七年的手指慢慢摊开。清晨，护士在母亲的遗物里找到那盒被洗掉的磁带。没人再听过哥哥的声音。",
    "witness": "弟弟一直睁着眼，血沿他的下巴滴进搪瓷盆。隔壁终于传来一声很轻的鼾声。门后没有人。只有两双小布鞋，鞋尖都朝着外头。一双鞋底磨穿了，另一双还很新。天亮，弟弟拎着两双鞋，赤脚走出了医院。",
    "repeat": "你拉上布。弟弟的伤口一条条合起来。母亲坐到空床边，把那只缺了一节指头的手塞回被里。清晨，门卫替她签收了两份东西。一张她自己的火化通知，一张明晚的陪护证。证件照是你的。",
}
CASE = {
    "surface": [INTRO[0]], "core": "双胞胎隔绝视线时死去的哥哥替弟弟承伤，母亲死后仍在阻止两人相见。",
    "truth": "1991年哥哥去世，17床火化后空置，18床弟弟打拳续费。两人看不见彼此时弟弟的伤转到哥哥身上，"
             "相见就还给弟弟。镜子能让两人看到彼此，电灯和电话本身不能。北楼窗玻璃映出南楼307。"
             "哥哥右小指残缺。过去两短一长叫母亲，第四声是哥哥请求开门。母亲孟秋兰是医院缝纫工，"
             "怕再失去一个儿子，七年里每天遮镜缝帘，明知哥哥仍有痛觉。昨夜两点十七死去后仍在值班。"
             "她蒙眼循脚步和铃声而来，蹲走能避开。录音可引开她但会覆盖证词，保住原带则可从配电箱反送铃。"
             "玩家家属是两兄弟的舅舅。总机判答和玩家聊天可信。设备会模仿。",
    "facts": [{"id":"f1","text":"17床为空床，18床有脉搏"},{"id":"f2","text":"伤害随视线转移"},
              {"id":"f3","text":"缝帘人是昨夜去世的母亲，暗号在叫她"}],
    "keystones": ["f1","f2","f3"],
}

EVIDENCE = {
    "west": "讣告盖住了排班表。缝纫房孟秋兰，昨夜两点十七分去世。落款写着『儿敬挽』。挽字下面，纸还在一下一下往外鼓。",
    "tree": "失物袋里有一副拳套。里面塞了七年双人房的收据，每张背后都写着拳赛的奖金。内衬两排乳名。母亲绣了一句『敲两短一长，妈就来』。你刚才叫的是她。",
    "van": "随车录音，1991 年。『妈，今天让我睡一夜。』女人贴近话筒说，『你弟弟明早还有一场。』随后是七分钟缝衣服的声音。每一针，都有人喊疼。",
}
MEMORY = {
    "doctor": "那张死亡证明是你开的。七年前你忘了关录音。",
    "family": "你认得姐姐的声音。她从来没给两个外甥织过一样长的手套。",
    "nurse": "你记起来了。每晚叫你换床单的人，从不用亮着的那条线。",
    "orderly": "昨夜那张转运床是你推的。她的手已经凉了，还紧紧攥着线轴。",
}


def fresh():
    return dict(stage=0, traced=False, released=False, beats="", ending="", revision=0,
                evidence="", dark=False, seen="", guard="", erased=False, route="", cut=False,
                chapter=1, catches=0, seam=[-11.48,4.15])


def restore(data):
    # Old unfinished handovers retain the original call and knock progress.
    state = {**fresh(), **data}
    if not data.get("chapter") and state["ending"]:
        state["stage"] = 8
    return state


def objective(s):
    stage = s["stage"]
    if stage == 0:
        return "南楼回拨。哪张床接得起电话？" if s["traced"] else "核对北楼阅片窗和南楼电话。"
    if stage == 1:
        return ("西门铜环还差 %d 声。树下或北楼窗影留着暗号。" % (3-len(s["beats"]))
                if s["released"] else "检查东侧转运床的脚刹。")
    if stage == 2:
        missing = [STATIONS[k][2].split(" · ")[0] for k in EVIDENCE if k[0] not in s["evidence"]]
        return "查明谁进了门。还没查过 " + "、".join(missing)
    if stage == 3:
        if len(s["seen"]) == 2:
            return "蹲下，从树东侧再看一次北楼三层。"
        if ("0" if s["dark"] else "1") in s["seen"]:
            return "去东侧配电箱换一次灯光，回原位核对掌印。"
        return "从树和雨棚之间靠树的一侧，站着抬头看北楼三层，按 E。"
    if stage == 4:
        return ("她在缝镜套。去西门叫她，或用车上的录音机。" if s["guard"] else
                "按 C 蹲走。到转运床下揭开镜套。站着走会把她引回来。")
    if stage == 5:
        if not s["guard"]:
            return "蹲走到南楼电话。把线路交给谁？"
        return "她守着电话。去车上录铃，或去东侧配电箱把铃声送到空床。"
    if stage == 6:
        return "从树东侧抬头看北楼三层，亲手决定是否让他们相见。南楼仍可改线。"
    if stage == 7:
        return "西门外有人在等。听完四下，别再回敲。"
    return ""


def handover(s):
    if s.get("tape")=="desk":
        return "窗后一盏接一盏的灯亮了。录音留在总机。打印机吐出半张纸。夜间呼叫未处理，请下一班继续跟进。"
    return ENDING.get(s["ending"], INTRO[s["stage"]])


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
    stage = s["stage"]
    if stage == 7 and station == "family":
        if option=="archive" and not s["erased"]:
            s.update(stage=8, ending="record")
            return "你把原带接回总机。307 的红灯没有被人按灭。", False
        if option=="open":
            s.update(stage=8, ending="witness")
            return "你把铜环往怀里一拉。门第一次向你敞开。", False
        return "你不用再敲了。握住铜环，把门拉开。", False
    if station == "window":
        if player.pose["x"] >= 1:
            return "雨棚这侧只能看到南楼灯影。往西挪，靠树再看一次。", False
        if stage == 3:
            if player.pose["low"] and len(s["seen"]) == 2:
                s.update(stage=4, guard="orderly")
                return "从下沿的斜镜里，两张一模一样的脸对上了。掌印松开，弟弟裂开的嘴角涌出一股血。女人猛地扯下镜套。", False
            if player.pose["low"]:
                return "玻璃下沿有两张重叠的脸。先站起来对照明暗两次掌印。", False
            mark = "0" if s["dark"] else "1"
            if mark not in s["seen"]:
                s["seen"] += mark
            return ("灯灭了。借着雨棚的光，缺了半截小指的血掌还在往下淌。" if s["dark"] else
                    "灯亮着。血从缺了一截的小指往下淌。玻璃下角还映着一面歪斜的镜子。"), False
        if stage == 6:
            if option not in ("17","18"):
                return "两根绳缠在一起。电话线接到谁的床头，谁才能拉动另一端。", False
            if option != s["route"]:
                return "听筒那头的人碰不到这根拉绳。回南楼改线，或按对应的一端。", False
            if option=="18" and not s["erased"]:
                s.update(stage=7)
                return "镜子里那只手垂了下去。你听见了磁带翻面的咔哒声。", False
            s.update(stage=8, ending="repeat" if option=="17" else "record")
            return "楼上两只手同时松开。", False
        detail = {"doctor":"手指跟着另一张床的脉搏抽动。", "nurse":"这扇玻璃正对南楼 307。",
                  "family":"姐姐小时候也教你这样敲门。","orderly":"玻璃下沿反射着转运床。"}[role]
        return "一只手贴着玻璃，两下很短，第三下迟迟不松开。" + detail, False
    if station in TOOLS:
        player.tools.add(TOOLS[station])
        if station=="van" and stage==2 and "v" not in s["evidence"]:
            if type(option) is not int or not 16<=option<=18:
                return "带盒上写着『倒回三下敲门之后，听是谁答的』。滚轮或 Q / F 调整磁带，E 截取人声。", False
        if stage>=2 and station in EVIDENCE and not (station=="van" and stage>=4):
            first = station[0] not in s["evidence"]
            if first:
                s["evidence"] += station[0]
            if len(s["evidence"])==3 and stage==2:
                s.update(stage=3)
            if not first and stage>2:
                return EVIDENCE[station]+" "+TOOL_TEXT[station], False
            return EVIDENCE[station]+" "+MEMORY[role], False
        if stage==3 and station=="east":
            s["dark"] = not s["dark"]
            return ("北楼灭了。" if s["dark"] else "北楼重新亮起。")+"回到树东侧看窗上的掌印。", False
        if stage in (4,5) and station=="van":
            if option!="ring":
                return "旧录音机能把电话铃录进随车喇叭。按 2 会永久抹掉母亲的原带。", False
            s.update(erased=True, guard="", beats="", seam=[6.7,-1.45])
            return "喇叭开始响。她贴着车窗，跟着你录的铃声摇晃。蹲下再走。", False
        if stage==5 and station=="east":
            if option=="17":
                s.update(guard="", cut=True, seam=[.4,-7.5])
                return "铃声从没有心跳的那端响起。她朝北楼走去，一路喊着大儿子的乳名。", False
            if option=="18":
                return "活人的床头响了。她沿着那根线摸到了你的手腕。", True
            return "护工用铅笔写着『往空床送铃，别叫醒活人』。两条线都没有断。", False
        return TOOL_TEXT[station], False
    if station == s["guard"]:
        return "她托起你的手，像给小孩量袖长。一根线从你指甲底下抽了出来。先把她引开。", True
    if station != role and station not in player.tools:
        where = next(STATIONS[k][2] for k, v in TOOLS.items() if v == station)
        return f"缺少操作凭据。请同伴接手，或去找「{where}」。", False
    if station == "doctor":
        s["traced"] = True
        return "17 床是直线。18 床脉搏每跳一次，17 的呼叫灯便亮一次。旧病史页上，17 床右手小指缺了末节。", False
    if station == "nurse":
        if stage in (5,6):
            if option in ("17","18"):
                s.update(stage=6, route=option)
                return ("空床一侧的布绳绷紧了。" if option=="17" else "弟弟握住了镜绳。")+"去树东侧看北楼。", False
            return "接 17，母亲就能重新拉帘。接 18，弟弟就能扳正镜子。听筒上全是牙印。", False
        if stage!=0:
            return "只有断断续续的呼吸。第三口气总是比前两口长。", False
        if not s["traced"] or option not in ("17","18"):
            return "来电显示 17。贴纸上写着『只接有心跳的一端』。北楼有监护纸。", False
        if option=="17":
            return "听筒里传来你自己的喘息。那张床没有心跳。", True
        s.update(stage=1)
        return "18 床接通了。有人把一颗牙吐进搪瓷杯。", False
    if station == "orderly":
        if stage==4:
            if not player.pose["low"]:
                return "镜扣藏在车架下。按 C 蹲下。", False
            s.update(stage=5, guard="nurse")
            return "你把镜子撑起来。她已经赶到了南楼。", False
        if stage!=1:
            return "床垫正中有两道深槽，像有人躺了七年。脚刹还连着电话线。", False
        s["released"]=True
        return "脚轮下压着一张纸。『敲三下。等她走远，才敢敲第四下。』墨迹被人改过。", False
    if stage==5:
        if option in ("short","long"):
            s.update(stage=4, guard="orderly", beats="")
            return "她比你先敲完了后两声。帘子又盖回了镜子上。", True
        return "铜环自己敲了三下。门背后，她正等你伸手。", False
    if not s["released"] or stage not in (1,4):
        return "铜环下贴着旧纸。等脚轮停稳，照家里的暗号敲门。", False
    if option not in ("short", "long"):
        clue = "你还记得，两短一长。" if role == "family" else "核对失物袋上的记号，或从树东侧抬头看北楼。"
        return "按 1 短叩，按 2 长叩。" + clue, False
    s["beats"] += "." if option == "short" else "-"
    if len(s["beats"]) == 3:
        ok = s["beats"] == "..-"
        s["beats"] = ""
        if not ok:
            return "门内敲回了第四声。你身上的伤又深了一层。", True
        if stage==4:
            s.update(guard="",seam=[-11.48,4.15])
            return "她贴到门背后。母亲的声音，小得像在被窝里说话。『妈来了。』按 C 蹲走。", False
        s["stage"] = 2
        return "门缝里伸出一只手，把你留在铜环上的指纹一枚枚擦掉。", False
    return "铜环撞在湿木上。", False

# She advances only on audible steps. One common route for all observers.
@lru_cache(maxsize=12)
def _paths(goal):
    # A half-metre lattice; flood backwards so all team members share one route.
    q = deque([goal])
    parents = {goal: goal}
    while q:
        x,z = q.popleft()
        for dx,dz in ((1,0),(-1,0),(0,-1),(0,1)):
            pt = (x+dx,z+dz)
            if pt not in parents and clear(pt[0]/2,pt[1]/2):
                parents[pt] = (x,z)
                q.append(pt)
    return parents


def pursue(s, pose, distance):
    if s["stage"] not in (4,5) or s["guard"] or pose["low"] or not distance:
        return False
    x,z = s["seam"]
    dx,dz = pose["x"]-x,pose["z"]-z
    if math.hypot(dx,dz)>11:
        return False
    step = distance*1.36
    # Use the direct line in open space. Flood the paved grid only at obstructions.
    span = math.hypot(dx,dz)
    samples = max(1,math.ceil(span/.15))
    if all(clear(x+dx*t/samples,z+dz*t/samples) for t in range(1,samples+1)):
        if span<1.18:
            return True
        t = min(1,step/span)
        s["seam"] = [x+dx*t,z+dz*t]
        return False
    def nearest(a,b):
        i,j = round(a*2),round(b*2)
        return min(((u,v) for u in range(i-1,i+2) for v in range(j-1,j+2)
                    if clear(u/2,v/2)),key=lambda p:math.hypot(a-p[0]/2,b-p[1]/2))
    goal=nearest(pose["x"],pose["z"])
    node=nearest(x,z)
    paths=_paths(goal)
    nxt=paths.get(node,node)
    a,b=nxt[0]/2,nxt[1]/2
    span=math.hypot(a-x,b-z)
    if span:
        t=min(1,step/span)
        if clear(x+(a-x)*t,z+(b-z)*t):
            s["seam"]=[x+(a-x)*t,z+(b-z)*t]
    return False


def place(s):
    if s["guard"]=="orderly":
        s["seam"]=[10.55,-2.12]
    elif s["guard"]=="nurse":
        s["seam"]=[5.23,7.74]
    elif s["stage"]==2:
        s["seam"]=[-11.48,4.15]
    elif s["stage"]==3:
        s["seam"]=[.4,-7.5]
    elif s["stage"] in (6,7):
        s["seam"]=[-.3,-6.5]


def repel(s):
    s.update(guard="orderly",stage=4,beats="",catches=s["catches"]+1)
    place(s)
