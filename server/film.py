"""普通房里的现场回放。只广播眼下的问题和已经共同取得的证词。"""
from dataclasses import dataclass, field

from .library import HALL_PUZZLES


@dataclass(frozen=True)
class Comparison:
    task: str
    pair: tuple[int, int]
    retry: str
    finding: str


@dataclass(frozen=True)
class Reel:
    frames: tuple[str, str, str, str]
    descriptions: tuple[str, str, str, str]
    cuts: tuple[Comparison, Comparison]
    decision: str
    choices: tuple[str, str, str]
    correct: int
    consequences: tuple[str, str, str]
    question: str


REELS = {
    "slow_reflection": Reel(
        ("前夜", "23:00", "23:01", "23:02"),
        ("坐着的人挡住柜门，门缝看不清。", "椅子空了，柜门合拢。", "椅子没动，柜门开了一条缝。", "柜缝里探出一只手，腕上两点亮光。"),
        (Comparison("找到椅子刚空出的前后两格。", (0, 1), "从还有人坐着的那格开始。", "椅背上方，恰好是我后脑勺挡住的地方。"),
         Comparison("椅子一直空着，只有柜门变了。截下它刚动的前后两格。", (1, 2), "手出现以前，先看竖直的那条光。", "柜门从里面推开了。昨晚这个时候，我和妈妈都在医院。")),
        "不回头，怎样核对两只手是否有同样的习惯？",
        ("喊一声妈妈", "把发圈递到身后", "熄掉屋里的灯"), 1,
        ("屋里没有人回答。叫不应，什么也证明不了。", "手还没碰到发圈，我耳边就响了两声。镜里那只手，腕上也系着两枚小铃。", "灯灭了，现在连昨天的手也看不清了。"),
        "以前我坐在椅子上时，后脑勺也会挡住柜门吗？"),
    "paper_children": Reel(
        ("旧铺", "点睛", "抱起", "归山"),
        ("背对着我的纸人，发髻下有一双眼睛。", "新纸人的眼睛画在脸上。", "女人的脸贴近了纸人的正面。", "纸人独自站着，双手叠在一起。"),
        (Comparison("同样没有人抱。找出新旧两次画眼睛的区别。", (0, 1), "归山以后手也变了。只比较铺里的两次画法。", "爷爷把眼睛画在头发底下。正对着它的人，看不见它的眼睛。"),
         Comparison("夹出有人靠近、又只剩纸人的两格。什么动作留在山上了？", (2, 3), "从脸贴脸那一刻往后看。", "那只纸手捋的是无名指。纸上没有画戒指。")),
        "想知道那枚戒指在哪儿，该去看什么？",
        ("坟前的纸灰", "爷爷的笔尖", "男人背上垂下的手"), 2,
        ("纸人还没有烧。", "笔尖上只有黑墨。", "金戒指还好好套着。那只大手正攥着男人的耳朵，和小满骑在他肩上时一样。"),
        "她贴近纸人之前，已经知道这次眼睛的位置不对吗？"),
    "sealed_well": Reel(
        ("摆饭", "撒土", "拉桌", "再照"),
        ("三只白碗在桌上，右边露出一点蓝布。", "三碗饭里同时多了黑点。", "三只碗一起偏向左侧，右边空出一席。", "空席那头多了一截小小的指印。"),
        (Comparison("哪两格里碗没挪，饭却脏了？", (0, 1), "先看桌沿，再看三个白点。", "井口撒下的土带着碎瓦，三碗里各有一角，拼得拢。"),
         Comparison("土已经落下。把桌子刚移开的前后两格并在一起。", (1, 2), "小印子出现以前，椅背先露了出来。", "桌子一动，井底的碗也动了。右侧多出一个人能坐的地方。")),
        "不能再往下倒土了。要试试那边能不能碰到这边，该怎么做？",
        ("从堂屋往空位撒一点土", "把井口盖实", "把三只碗端走"), 0,
        ("一排小指印划过土。站在井边看得见，站在桌边看不见。", "盖子底下一片漆黑，什么也看不见。", "碗跟着消失，空位那头没有反应。"),
        "井下看到的碗和屋里的碗，实际上是同一套吗？"),
    "last_bus": Reel(
        ("下车", "上桥", "折回", "换座"),
        ("站牌旁有一个人，车停在桥前。", "车已经上桥，人还在原地。", "车回到第一格的位置，站牌旁空了。", "车到对岸，路边出现另一块站牌。"),
        (Comparison("车在桥的同一端、同一个位置，站牌下的人却不同。", (0, 2), "跳过桥上的一格，比较停车的位置。", "我没等到车门再开，就已经坐在原来的座位上了。"),
         Comparison("找出两次上桥后，车离开原位的两格。", (1, 3), "一辆刚上桥，一辆已经到对岸。", "第一次只有司机那边的玻璃起雾。最后一次，后排也有一片雾。")),
        "要分清对岸的女人在等谁，递哪件东西给她？",
        ("站牌的照片", "今晚戴过的帽子", "车票"), 1,
        ("两岸的牌子写的是同一路车。", "她把两顶帽子叠起来，小的正好装进大的。两条帽带上是她亲手缝的同一个姓。", "这趟车没有卖过票。"),
        "我以前戴得下她怀里的那顶帽子吗？"),
    "the_third_minute": Reel(
        ("门内", "推门", "吹熄", "合门"),
        ("门关着，屋内烛火亮着。", "门打开，门外也有一簇烛光。", "门还开着，外面只剩烛烟。", "门关上，屋内烛火也灭了。"),
        (Comparison("门没有动，只有一边的火灭了。", (1, 2), "两格都得看得见门外。", "门外先吹蜡烛，妈妈的手表刚好还差三分钟。"),
         Comparison("只比较两次关着的门。", (0, 3), "找门板合严、只差屋内一点火光的两格。", "门里刚好也过完三分钟。妈妈衣襟上的水还在滴。")),
        "怎么确认手腕上的红绳是不是一对？",
        ("数蛋糕上的蜡烛", "看门上的水迹", "隔着门槛合起两个断头"), 2,
        ("两边一样多，看不出绳子从哪里来。", "水一直滴到门槛为止。", "两截绳上各绣了半朵歪歪扭扭的红花。断头一合，花瓣连上了。"),
        "当年第一声哭和我的哭声，来自两个孩子吗？"),
    "night_watch": Reel(
        ("端茶", "换手", "两响", "一响"),
        ("两个人的白杯靠近中间。", "左侧白杯换到外侧，右侧没动。", "左杯碰到玻璃，留下两道水印。", "右杯也抵住玻璃，留下另一道水印。"),
        (Comparison("找出第一只杯子换手前后，另一只没跟上的两格。", (0, 1), "杯子还没碰到玻璃。", "我右手烫红了。那边的人还用原来那只手捧着茶。"),
         Comparison("两次敲击分别留在哪一格？", (2, 3), "盯着玻璃中间的水印。", "两道印子我能擦掉。第三道，我摸不着。")),
        "想让那边的人证明他能自己决定，做什么？",
        ("摊开双手等他先动", "跟着他举杯", "关掉两边的灯"), 0,
        ("我两手空空。他把大衣领翻了过来。和我这件一样，里面缝了一个小小的「安」字。", "动作又重合了。", "玻璃黑了，两边都看不清。"),
        "妈妈在我进馆前就知道玻璃那面会有谁吗？"),
    "echo_valley": Reel(
        ("谷声", "背手", "伏地", "原声"),
        ("声纹从谷底升起来，花还在手上。", "男孩把手背了过去。", "花掉在地上，大人伏在崖边。", "崖顶出现和第一格一样的声纹。"),
        (Comparison("只有两格录到了同一句话。", (0, 3), "看两道白色声纹的位置。", "两段声音整整相隔七秒。第一段响时，我的嘴闭着。"),
         Comparison("两声之间，截下从站立到伏地的两格。", (1, 2), "只看没有声纹的两格。", "先有小手离开衣角，后有碎石滚下去。")),
        "要弄清哥哥那天为什么喊，秒表该从哪一刻算起？",
        ("花落地", "第一次听到谷声", "第二次开口"), 1,
        ("那时已经发生了不止一件事。", "七秒够我松开哥哥的手，再伸手去够他。第二声是朝着探出崖沿的我喊的。", "第二次开口时，表已经停了。"),
        "哥哥真正开口时，我已经松开过他一次了吗？"),
    "the_fourth_beat": Reel(
        ("旧夜", "陈家", "补响", "自家"),
        ("三道锣声，一道门响。", "两道锣声，一道门响。", "先敲两锣，门里一响，又补了一锣。", "四道锣声，门里又多了一响。"),
        (Comparison("截下两次总数都刚好够的更声。", (0, 2), "白线是锣，红线是门。加起来要刚好四道。", "两晚门里都只答了一声。陈家锣背上却比我家多一道刻痕。"),
         Comparison("只看同一家。哪两晚，明明我都在屋外？", (0, 3), "旧夜走过的是我自己的门。", "三年来我从没留过旁人过夜。今晚还特意搜过一遍。")),
        "第五响刚落。先盯住哪里？",
        ("老陈家的纸", "锣背的刻痕", "我家门闩"), 2,
        ("老陈家已经过了这一更。", "刻痕没有变。", "门闩一寸寸往上抬。我在门外握着全家唯一一把钥匙。"),
        "老陈带着我走的三年，我家也一直有人应声吗？"),
}

_ORIGINALS = {p["id"]: p for p in HALL_PUZZLES if p["id"] in REELS}


def available(puzzle: dict) -> bool:
    # 管理员改过题后，旧画面和证词不能覆盖其版本。
    seed = _ORIGINALS.get(puzzle["id"])
    return bool(seed and puzzle.get("source", "builtin") == "builtin" and all(
        seed[k] == puzzle.get(k) for k in ("title", "surface", "truth", "core", "facts", "keystones")
    ))


@dataclass
class Playback:
    reel: Reel
    found: list[dict] = field(default_factory=list)
    missed: list[dict] = field(default_factory=list)

    def act(self, name: str, message: dict) -> bool:
        index = len(self.found)
        if index >= 3 or type(message.get("step")) is not int or message["step"] != index:
            raise ValueError("同桌已推进回放，请看最新发现")
        picks = message.get("picks")
        comparing = index < 2
        if (not isinstance(picks, list) or len(picks) != (2 if comparing else 1)
                or not all(type(v) is int and 0 <= v < (4 if comparing else 3) for v in picks)
                or len(set(picks)) != len(picks)):
            raise ValueError("请选两格不同的画面" if comparing else "请选择一个动作")
        picks = sorted(picks)
        if any(row["picks"] == picks for row in self.missed):
            return False
        reel = self.reel
        if comparing:
            cut = reel.cuts[index]
            correct = tuple(picks) == cut.pair
            note = cut.finding if correct else cut.retry
        else:
            correct = picks[0] == reel.correct
            note = reel.consequences[picks[0]]
        if correct:
            self.found.append({"name": name, "picks": picks, "note": note})
            self.missed.clear()
        else:
            self.missed.append({"picks": picks, "note": note})
        return True

    def public(self) -> dict:
        i = len(self.found)
        reel = self.reel
        return {
            "frames": reel.frames, "descriptions": reel.descriptions,
            "task": reel.cuts[i].task if i < 2 else reel.decision if i == 2 else "",
            "choices": reel.choices if i == 2 else [],
            "found": self.found.copy(), "missed": self.missed.copy(),
            "question": reel.question if i == 3 else "",
        }
