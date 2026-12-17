"""《空号》. Distances in metres. No state transition relies on chat or an LLM."""
import math
import time

from . import night_case as first

TITLES = ("陪护证", "两笔来电", "床头的铃", "走廊尽头", "第三个脚印", "空手回去",
          "林秀娟的夜班", "学会回拨的东西", "测试器", "接回空号", "已应答")
CLOCK = ("03:12","03:14","03:16","03:17","03:18","03:19","03:21","03:24","03:27","03:30","03:31")
STATIONS = dict(board=[0,-2.7,"护士站 · 接线板"], west=[-10,-2.7,"西分机"],
                window2=[-4,-2.7,"登记窗 · 陪护证"], bed=[5,-2.7,"307 床头"],
                end=[10,-2.7,"走廊尽头 · 帘边"], meter=[0,2.7,"机械测试器"])
SPAWNS = dict(nurse=0, family=-4, doctor=5, orderly=2)
ROLES = dict(nurse="护士", doctor="医生", family="家属", orderly="护工")
BRANCH = dict(record=("留底","desk","window2","nurse"), witness=("带她回家","family","west","family"),
              repeat=("让她睡吧","blank","bed","doctor"))
LOCATION = dict(west="西分机",window2="登记窗",bed="307 床头")
MEMORY = {
    "doctor":"我看到秒针没停。我把六分钟推给了带速，却没说自己在走廊听到过第二声。",
    "nurse":"我明明掖过她的被角。我按了复位，摘下呼叫器，答应回来。我以为那行已应答是同事接的。那晚只有我。",
    "family":"我见过杯底那两条鱼。是我求她关掉铃的。我一直认定姐姐睡着了。",
    "orderly":"我看见车轮碾过线，没告诉人我重新插过一次。我以为那两行湿脚印都是我自己的。"
}


# Private, revisitable observations. Missing roles never hold a required key.
OBSERVATIONS = {
    1: (
        "表没慢。两张印条边上有同一个缺口，是同一齿咬下去的。",
        "那天替班的姑娘没来。我值到第十六个小时。两盏灯一起亮，我只能先去一张床。",
        "我姐想睡半个钟头。我答应过她，谁都别想把她吵醒。",
        "蓝鲤鱼的尾巴是反的。杯底那圈铜印，和转运床上的挂钩一样粗。"),
    5: (
        "我用秒针数过。听筒里有两个人的呼吸，只有一双脚印往外走。",
        "我说马上回来。我还替她把被角压好，压住她那只想伸出来的手。",
        "光脚的人避开了碎瓷片。姐姐从来舍不得倒掉杯里的水，哪怕地上都是血。",
        "轮印走到东头拐了个弯。正好够把一截呼叫线从墙上扯下来。"),
    7: (
        "那天我说设备走慢了。可我在门外听到的那次铃，比签字晚了整整六分钟。",
        "02:17 我在另一床做抢救。回来时灯已经灭了。我一遍遍擦接线板，擦到指肚裂开。",
        "是我让护士关的铃。那晚我只怕姐姐醒来发现，明天的手术钱还没凑够。",
        "我把垂在轮子旁的线插了回去。铜片烫得我松了一次手。是两点十四。"),
    9: (
        "计时器走了六分钟，听筒簧片一次也没抬起来。",
        "我抄了已应答三个字。要是有人问是谁接的，我连一个名字也写不出。",
        "我把杯子贴在耳边。她叫的第一个名字，没一个字是我的。",
        "我推车时听见脚步追过来。停在东头，又往回跑。")
}


def observation(s, role):
    lines=OBSERVATIONS.get(s["stage"])
    return lines[first.ROLES.index(role)] if lines and role else ""


def fresh(old):
    ending = old["ending"]
    _, tape, cup, _ = BRANCH[ending]
    # A positive physical erasure always wins over a legacy ending label.
    tape = "blank" if old.get("erased") else old.get("tape", tape)
    cup = old.get("cup", cup)
    route = {"blank":"repeat","family":"witness","desk":"record"}[tape]
    priority = BRANCH[route][3]
    lamp = {"record":"307-02","witness":"西分机","repeat":"无灯"}[route]
    return dict(first.fresh(), chapter=2, origin=ending, tape=tape, cup=cup, priority=priority,
                door={"record":"east","witness":"west","repeat":"closed"}[route],
                lamp=lamp, card=False, collected=False, placed=False, signed=False,
                carrier="", dropped=[], deadline=0, serial=0, source=[], sample="", calls=[],
                trapped="", warned=False, safe=False, teeth=0, seam=[10,-1.9])


def restore(data):
    s = data.copy()
    # A new shift may have entirely different people. Return the receiver to
    # its cradle; experimental results and the dropped handset stay put.
    s.update(carrier="", deadline=0, trapped="")
    return s


def layout(s):
    blocks = [[x,0,.18,6] for x,door in [(-7,"west"),(7,"east")]
              if not s["placed"] and s["door"] not in (door,"both")]
    return dict(bounds=[11.8,2.42], blocks=blocks, stations=STATIONS)


def spawn(role):
    return dict(x=SPAWNS[role], z=-.75, yaw=0, pitch=0, low=False, torch=True)


def target(p):
    if abs(p["pitch"]) > 1.3:
        return ""
    for key,(x,z,_) in STATIONS.items():
        dx,dz=x-p["x"],z-p["z"]
        d=math.hypot(dx,dz)
        if d<=2.55 and -dx*math.sin(p["yaw"])-dz*math.cos(p["yaw"])>d*.72:
            return key
    return ""


def objective(s):
    i=s["stage"]
    if s["trapped"]:
        return "被困者到东尽头蹲下按 E 挑开布边，或让同伴在接线板按 1。"
    if i==0:
        if not s["card"]:
            return "到护士站西侧登记窗按 E 取周桂兰的陪护证。"
        if not s["collected"]:
            return "到"+LOCATION[s["cup"]]+"取蓝鲤鱼搪瓷杯。"
        return "到接线板放杯。"+ROLES[s["priority"]]+"先接，缺岗可在登记窗再按 E 代签。"
    if s["deadline"]:
        return "已预置回拨。"+{2:"携听筒赶到 307。",3:"携听筒赶到东尽头。",4:"在东尽头带着听筒转身。",5:"放下听筒再走远三米。",7:"去东尽头查假铃，等真铃引开她。"}.get(i,"")
    if 2<=i<=5 and not s["carrier"] and not s["dropped"]:
        return "回接线板按 E 取下听筒。单人按 2 预置回拨。"
    return (
        "", "在接线板按 E 摘听筒，核对两笔来电。单人再按 2 预置回拨。",
        "带听筒到东侧 307。同伴在接线板按 1 回拨，独行先按 2。",
        "把听筒带到东尽头复拨。独行带回接线板按 2，八秒内返回。",
        "在东尽头转身朝西再试一次。无人值守时回板按 2 后折返。",
        "在东尽头按 R 放下听筒，走开三米，再到接线板按 1。" if not s["dropped"] else "所有人离开听筒三米，在接线板按 1 复查。",
        "回 307 按 E 复位。想换人验证，可先在接线板按 3 重做实验。",
        ("回接线板按 1 让真铃引开她，或在东尽头蹲下按 E 解开布边。" if s["warned"]
         else "东尽头又响了。先到帘边按 E 检查线路。可先在接线板按 2 预置回拨。"),
        "到接线板对面的测试器，依次复原摘机、接入和终止。还原了 %d / 3。"%s["teeth"],
        "回到接线板，交叉接入两条线路，核对是否真的有人接听。", ""
    )[i]


def handover(s):
    return (
        BRANCH[s["origin"]][0]+"。"+dict(desk="原带还在总机，307 先亮。",family="家属带走原带，西门已开。",
        blank="带芯已白。两扇门都关着，来电没有床号。")[s["tape"]]+" 登记窗下，证件上的「一人」被指甲刮穿了。",
        "02:11　307-02 呼入。02:11　来源不明。维修带里，02:17 铃还在响。",
        "她说是钟慢了。那就让两台钟一起走，先别碰表针。",
        "307 的墙在颤。沿磨亮的地砖往东，把听筒带到第二处插口。",
        "原地转身，背对东墙。盯住地上那双赤脚。",
        "听筒背面沾着皮。把它放下，自己走开。还会跟来吗？",
        "人走了，声音没走。车轮印里夹着一截铜线。回 307 找那块比墙纸干净的长方形。",
        "灯先亮，才有铃。真线里有沙声。有人在门边替你敲了两短一长。",
        "帘子松开了。接线板对面的铜齿上刻着 11、14、17。",
        "02:17　已应答。听筒的压簧没有弹起。把床号线接到空孔。",
        "「月琴？你别怕。我在这儿。」脚步一路追出了病房。登记窗的玻璃上浮出一行字。她醒了以后，为什么又回去了？"
    )[s["stage"]]


def signal(s, x, z, lamp, text):
    s.update(serial=s["serial"]+1, source=[x,z], lamp=lamp, sample=text)
    s["calls"]=(s["calls"]+[f"{lamp}　{text}"])[-16:]
    return text


def callback(s, people):
    s["deadline"]=0
    i=s["stage"]
    live={q.role:q.pose for q in people if q.role}
    p=live.get(s["carrier"])
    if i==7:
        if not s["warned"]:
            return signal(s,0,-2,"307-02","真铃响早了。先检查东尽头的电话，再回拨。")
        s.update(trapped="",safe=True,stage=8,seam=[0,-2])
        return signal(s,0,-2,"307-02","沙声先起。缝帘人松手，贴着墙朝真铃转过去。")
    if i==5:
        if not s["dropped"] or any(math.dist((q["x"],q["z"]),s["dropped"])<3 for q in live.values()):
            return signal(s,0,-2,"307-02","还有人贴着听筒，无法排除人声。放下后全员离开三米。")
        s.update(stage=6)
        return signal(s,*s["dropped"],"空号","无人握持。地上的听筒在跳，铃留在最后一双血脚印旁。")
    if i not in (2,3,4) or not p:
        return "请先在板上摘机。"
    if abs(p["x"]-(5 if i==2 else 10))>1.65 or (i==4 and -math.sin(p["yaw"])>-.65):
        return signal(s,0,-2,"307-02","回拨落在接线板。站到对应门牌下，第三次要面朝西。可重试。")
    s["stage"]+=1
    if i==2:
        return signal(s,5,-2,"307-02","第一回 · 307 墙内。两个秒针同时跳动，六分钟的差距还在。")
    if i==3:
        return signal(s,10,-2,"空号","第二回 · 东尽头。307 灯灭了，空孔先亮，手柄发颤。")
    return signal(s,p["x"]+math.sin(p["yaw"])*.82,p["z"]+math.cos(p["yaw"])*.82,
                  "空号","第三回 · 持机者身后。赤脚踩进刚才的鞋印，听筒线却没拉紧。")


def operate(s,p,k,op,people):
    i=s["stage"]
    if s["trapped"]==p.role and k!="end":
        return "手腕被线吊住。到东尽头蹲下挑开布边。"
    if k=="portable":
        if i!=5 or s["carrier"]!=p.role or p.pose["x"]<8:
            return "第三次回拨后，由持机人在东尽头放下听筒。"
        s.update(carrier="",dropped=[p.pose["x"],p.pose["z"]])
        return "听筒贴上地面。走远再拨。"
    if k=="window2":
        if i>0:
            return observation(s,p.role) or MEMORY[p.role]
        if not s["card"]:
            s.update(card=True)
            if s["cup"]=="west" and s["door"]!="west":
                s["door"]="west"
            return "周桂兰，夜间陪护一人。杯底压痕还湿着。"+MEMORY[p.role]
        if s["collected"] and not s["placed"]:
            s.update(signed=True)
            return "你把陪护证压在代班栏。现在可以代接。"
    if i==0 and k==s["cup"] and s["card"] and not s["collected"]:
        s.update(collected=True)
        return "两条蓝鲤鱼，杯沿缺了一角。杯底粘着一小截带血的铜丝。"
    if k=="board":
        if i==6 and op=="retry":
            s.update(stage=2,carrier=p.role,dropped=[],lamp="307-02",source=[],sample="")
            return "听筒已交到你手里。旧记录留在 J，换一种站位对照。"
        if i==0 and not s["collected"]:
            return handover(s)
        if i==0 and s["collected"]:
            if not s["signed"] and p.role!=s["priority"]:
                return objective(s)
            s.update(placed=True,stage=1,lamp="空号",door="both")
            return signal(s,0,-2,"空号","杯沿碰到台面，没编号的孔亮了。两张 02:11 的纸条叠在一起。")
        if i in (1,2,3,4,5) and not op and not s["dropped"]:
            if s["carrier"] and s["carrier"]!=p.role:
                return "听筒在"+ROLES[s["carrier"]]+"手里。"
            s.update(carrier=p.role,stage=max(2,i))
            return "听筒在你手里。1 即时回拨 307-02，2 预置八秒回拨。"
        if i in (2,3,4,5,7) and op in ("now","delay"):
            if s["deadline"]:
                return "已有回拨排队。"
            if op=="delay":
                s.update(deadline=time.time()+8)
                return "继电器开始走动。八秒后回拨 307-02。"
            return callback(s,people)
        if i==9:
            if op!="cross":
                return "原线只重复「已应答」。交叉接空号试试。"
            s.update(stage=10,ending="answered",deadline=0)
            return signal(s,0,-2,"空号",handover(s))
    if k=="bed" and i>=6:
        if i==6:
            s.update(stage=7,lamp="无灯")
        return "墙上只剩两个螺孔。复位键下压着断线。林秀娟替许月琴掖好被角，摘下呼叫器去救另一床，没能回来。"+MEMORY[p.role]
    if k=="end" and i==7:
        if not s["warned"]:
            s.update(warned=True)
            return signal(s,10,-2,"无灯","两短一长。没有灯、没有电流沙声，只有两个人在呼吸，第二个人慢半拍。")
        if p.pose["low"]:
            s.update(trapped="",stage=8,safe=True,deadline=0,lamp="无灯")
            return "你沿没缝死的布边摸到一根活线。拉断它，湿布从手腕剥落。"
        if p.pose["x"]<8:
            return "再走近东墙一点。"
        if op in ("answer","knock") and not s["trapped"]:
            s.update(trapped=p.role,catches=s["catches"]+1)
            return signal(s,10,-2,"无灯","帘子咬住手腕。针从皮下穿回来。蹲下挑缝，或让同伴回拨真线。")
    if k=="meter" and i==8:
        j=s["teeth"]
        if op!=("lift","plug","stop")[j]:
            return "齿轮顶住了。看压印，按时间顺序重做，之前的位置还在。"
        s["teeth"]+=1
        if j==2:
            s.update(stage=9)
        return signal(s,0,2,("无灯","空号","307-02")[j],
                      ("02:11　摘机。两条入线挤在同一刻度。","02:14　重接。空孔通了，铜齿开始转。",
                       "02:17　307-02 已应答。听筒压簧没动，是远端切断。")[j])
    if k=="meter" and i==9:
        return "02:11 摘下。02:14 重接。02:17 远端切断，接线端压簧从未动过。"
    return MEMORY[p.role]+" "+objective(s)


def answer(s,text):
    # A closed verification catalogue. Never infer a verdict from free-form instructions.
    facts = {"听筒在手里吗":bool(s["carrier"]), "空号灯亮着吗":s["lamp"]=="空号",
             "原带还在总机吗":s["tape"]=="desk"}
    if s["stage"]>=6:
        facts["铃声跟着人走吗"]=False
    if s["stage"]>=9:
        facts["已应答代表有人接听吗"]=False
    key=text.rstrip("？?")
    return ("是" if facts[key] else "否") if key in facts else "未核实。可问「"+"」「".join(facts)+"」。"
