"""Authoring format for original mechanism soups."""

from __future__ import annotations

from collections.abc import Set
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Key = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,31}$")]
Label = Annotated[str, StringConstraints(min_length=1, max_length=48)]
Line = Annotated[str, StringConstraints(min_length=1, max_length=450)]
Paragraph = Annotated[str, StringConstraints(min_length=1, max_length=2000)]


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    requires: list[Key] = Field(default_factory=list, max_length=12)
    role: Key | None = None


class Role(BaseModel):
    model_config = Rule.model_config
    label: Label
    mode: Literal["truth", "invert", "silent"] = "truth"
    silence: Line = "对方没有回答。"


class Action(Rule):
    label: Label
    text: Line
    intent: Line | None = None
    locked: Line = "条件还没满足。试着先看看现场。"
    private: bool = Field(default=False, strict=True)


class Branch(Rule):
    lines: list[Line] = Field(min_length=1, max_length=3)


class Dialogue(BaseModel):
    model_config = Rule.model_config
    intent: Line
    branches: list[Branch] = Field(min_length=1, max_length=8)


class Claim(BaseModel):
    model_config = Rule.model_config
    statement: Line
    truth: bool = Field(strict=True)
    belief: bool | None = Field(default=None, strict=True)
    corrected_by: list[Key] = Field(default_factory=list, max_length=8)


class Criterion(BaseModel):
    model_config = Rule.model_config
    check: Line
    feedback: Line


class TimelineStep(BaseModel):
    model_config = Rule.model_config
    id: Key
    label: Label
    reveal: Line
    source: Key | None = None


class Ending(Rule):
    button: Label = "提交结论"
    blocked: Line = "眼下的条件还不够。"
    criteria: dict[Key, Criterion] = Field(default_factory=dict, max_length=6)
    timeline: list[TimelineStep] = Field(default_factory=list, max_length=8)
    solved: Line
    truth: Paragraph


class MechanismCase(BaseModel):
    model_config = Rule.model_config
    id: Key
    title: Label
    summary: Label
    surface: list[Line] = Field(min_length=1, max_length=5)
    intro: Line
    host_name: Label
    host_brief: Line
    min_players: int = Field(default=2, strict=True, ge=2, le=5)
    role_label: Label = "身份凭证"
    roles: dict[Key, Role] = Field(default_factory=dict, max_length=5)
    unassigned: Role = Field(default_factory=lambda: Role(label="无凭证"))
    actions: dict[Key, Action] = Field(default_factory=dict, max_length=16)
    claims: dict[Key, Claim] = Field(default_factory=dict, max_length=16)
    dialogue: dict[Key, Dialogue] = Field(default_factory=dict, max_length=12)
    ending: Ending

    @model_validator(mode="after")
    def check_rules(self) -> MechanismCase:
        timeline = self.ending.timeline
        if timeline:
            if len(timeline) < 2 or len({step.id for step in timeline}) != len(timeline):
                raise ValueError("时间线至少两步，每个步骤编号必须唯一")
            if self.ending.criteria:
                raise ValueError("时间线通关和文本核对只能选一种")
            if any(step.source is not None and step.source not in self.actions for step in timeline):
                raise ValueError("时间线引用了不存在的场景动作")
        rules = [*self.actions.values(), self.ending]
        rules.extend(branch for dialogue in self.dialogue.values() for branch in dialogue.branches)
        for rule in rules:
            if missing := set(rule.requires).difference(self.actions):
                raise ValueError(f"前置动作不存在：{'、'.join(sorted(missing))}")
            if rule.role and rule.role not in self.roles:
                raise ValueError(f"身份凭证不存在：{rule.role}")
        for claim in self.claims.values():
            if missing := set(claim.corrected_by).difference(self.actions):
                raise ValueError(f"认知修正动作不存在：{'、'.join(sorted(missing))}")
            if claim.corrected_by and claim.belief is None:
                raise ValueError("设置认知修正前，请填写角色原先相信的答案")
        available = set()
        while True:
            reachable = {key for key, action in self.actions.items() if available.issuperset(action.requires)}
            if reachable == available:
                break
            available = reachable
        if blocked := self.actions.keys() - available:
            raise ValueError(f"动作存在循环依赖：{'、'.join(sorted(blocked))}")
        if not (self.actions or self.claims or self.dialogue):
            raise ValueError("至少设计一个可操作的动作、事实提问或角色对话")
        if not (self.ending.requires or self.ending.criteria or self.ending.role or timeline):
            raise ValueError("结局至少要求一次操作、一种身份或一条推理")
        return self

    def card(self) -> dict:
        return {"id": self.id, "title": self.title, "summary": self.summary, "min_players": self.min_players}


def available_rule(rule: Rule, actions: Set[str], role: str | None) -> bool:
    return actions.issuperset(rule.requires) and (rule.role is None or rule.role == role)


THIRD_WINDOW = MechanismCase.model_validate({'id': 'third_window',
 'title': '第三号交接窗',
 'summary': '深黑 · 换牌复问、对照证词、协作更正',
 'surface': ['旧客运站拆除前一晚，你们拿着外婆留下的取件联，到地下室取一盘录音。值班员把录音带推到玻璃下，又慢慢拉了回去，像是看见了你们身后还有一个人。',
             '墙上挂着三块号码牌，两张旧记录并排摆着。一张平整，另一张签名下面有一道擦破的毛边。抬头就能看到「无人来接」。外婆的取件联却盖着印，背面还写着「我在门外等你」。',
             '值班员朝楼梯看了一眼。「她那晚到底有没有来？这一次，交接由你们来办。」'],
 'intro': '值班员把录音带拉回柜台。你们可以取牌、查物件，或直接跟他说话。',
 'host_name': '值班员',
 'host_brief': '值班员负责交接，并有意回避当年提前结案的责任。质问或复问时可选迟疑或回避的语气。',
 'role_label': '号码牌',
 'roles': {'plate1': {'label': '1 号牌', 'mode': 'invert'},
           'plate2': {'label': '2 号牌', 'mode': 'silent', 'silence': '值班员按住被擦破的那一行，没出声。'},
           'plate3': {'label': '3 号牌', 'mode': 'truth'}},
 'unassigned': {'label': '空手', 'mode': 'silent', 'silence': '值班员把目光移到墙上挂号码牌的钩子。'},
 'actions': {'plates': {'label': '号码牌', 'text': '牌背分别刻着「1 主联」「2 见证」「3 副联」。'},
             'sheets': {'label': '两张旧记录', 'text': '主联签在 20:50，见证栏被擦掉了。门厅的副联在「无人来接」下面另有一行手写补记「20:58，到场，门厅见证」。'},
             'receipt': {'label': '外婆的取件联', 'text': '正面盖着「20:58 已受理」，没有「已取走」章。背面写着「我在门外等你」。'},
             'timetable': {'label': '车次和存根', 'text': '孩子那班车 21:00 发车。站外登记存根盖着 20:54，登记人与取件联姓氏一致。'},
             'slot': {'label': '柜台', 'text': '玻璃下有一道写着「更正后出件」的交接槽。值班员手边的录音带贴着孩子的名字。'},
             'memo': {'label': '站务备忘', 'text': '站务员记得外婆在站外帮一位摔倒的旅客喊人，随后带她进大厅。安置点签收写着外婆之后赶来与孩子会合。第二天交来的录音留在柜台。'}},
 'claims': {'arrival': {'statement': '外婆在孩子的车开走前进过交接大厅', 'truth': True},
            'signature': {'statement': '值班员在外婆进大厅之前已经签了主联', 'truth': True},
            'meeting': {'statement': '外婆后来在安置点和孩子见了面', 'truth': True},
            'collected': {'statement': '那一晚外婆已经取走了录音带', 'truth': False},
            'delay': {'statement': '外婆在站外停留是为了帮摔倒的旅客', 'truth': True},
            'erasure': {'statement': '值班员擦掉了主联的到场见证', 'truth': True},
            'recording': {'statement': '录音带里的声音来自外婆', 'truth': True},
            'same_time': {'statement': '站外登记和进大厅盖章发生在同一时间', 'truth': False},
            'present': {'statement': '值班员本人当晚就在交接柜台', 'truth': True}},
 'dialogue': {'greeting': {'intent': '打招呼或问现在可以做什么',
                           'branches': [{'lines': ['「取件的话，把凭证亮在台边。台上的东西也都能看。」', '值班员把柜台的灯转向你们。「有事慢慢说。」']}]},
              'identity': {'intent': '问眼前的人是谁、做什么',
                           'branches': [{'lines': ['「这间柜台的事归我。你问的是哪一次交接？」', '他掸了掸胸前的值班牌。「这里的录音，我经手。」']}]},
              'motive': {'intent': '质问、问为什么不肯给带子或为什么记录互相矛盾',
                         'branches': [{'lines': ['他把录音带按在手下。「有人领和有人来过，是两回事。你们要更正哪一行？」',
                                                 '「两张纸既然都在，你们自己看看上面的时间。」他没有把带子推回来。']}]},
              'rules': {'intent': '问柜口、号码牌、能否换牌或如何提交',
                        'branches': [{'lines': ['「牌可以换。你们要查哪一件，直接说。」', '值班员点了点玻璃下的交接槽。「查过了再交凭证。」']}]},
              'challenge': {'intent': '质疑对不同人的回答、发起同题复问实验',
                            'branches': [{'lines': ['「你要核对哪一问？把话说清，我再答一次。」', '他的眼睛跟着号码牌移过去。「同一句话，你们可以再问。」']}]}},
 'ending': {'button': '递交取件联并请求更正',
            'role': 'plate3',
            'requires': ['receipt'],
            'blocked': '交接槽把取件联推了回来。值班员看向柜台和你手里的东西。',
            'criteria': {'timeline': {'check': '明确说明 20:50 值班员已经签名，20:58 外婆到了交接大厅，21:00 孩子的车才开，原来的结案有误。',
                                      'feedback': '「请补上签名、到场和发车的顺序。那人究竟赶在什么时候进了大厅？」'},
                         'roles': {'check': '指出 1 号牌对应反话、2 号牌无声、3 号牌照实，并给出至少一组复问结果或证词与物证的对照。',
                                   'feedback': '「你们为什么用这块牌？给我说说你们怎么核对的。」'}},
            'solved': '值班员写下「20:58 到场，发车前受理」，盖完章，推出来那盘带子。录音里传来外婆的声音：「我进门了，车还在。没赶上摸你一下，我去下一站等你。」',
            'truth': '20:50，值班员提前签了「无人来接」。外婆 20:54 在站外放行，20:58 进大厅并拿到印章，孩子的车 21:00 '
                     '才开。值班员事后擦掉主联的到场见证，门厅副联的补记保存了事实。外婆随后赶到安置点见了孩子，第二天留下录音。\n'
                     '1 号对应维护错误结案的主联，值班员倒答。2 号对应被擦掉的见证，窗口沉默。3 号对应仍留有见证的副联，窗口照实回答。用副联牌和有印章的取件联更正结案，才能取回外婆的声音。'}})


LOW_TIDE = MechanismCase(
    id="low_tide",
    title="退潮前的灯",
    summary="中黑 · 分头取证、出示信物、还原离岸时间线",
    surface=[
        "退潮那天，姐姐把两盏灯都熄了。等了她十年的守灯人听见这句话，反倒把窗边的空椅子向里挪了一寸。",
        "你们受托来取当年的一封信。守灯人从门缝里说：「她把我留下的信还回来了。你们要的那封，从来没送到这里。」",
        "桌上有一本值班簿、一块划花的铜牌和一张旧草图。那封没送到的信，就压在他的水杯下面。",
    ],
    intro="守灯人把杯子往信封上挪了一点，等你们开口。",
    host_name="守灯人",
    host_brief="守灯人误以为姐姐拒绝了他的邀约。见到铜牌和他当年的约定后，他才辨认出信封是原来的那封。",
    actions={
        "logbook": Action(label="翻看值班簿", private=True,
                          text="退潮前，姐姐和守灯人约定两盏灯都熄就是走白石路。当晚记录先写「旧杯已压稳」，末行才写「双灯熄」。"),
        "sketch": Action(label="看旧草图", private=True,
                         text="草图画着两只信封。一只压杯子留在灯塔，一只带走，并各用半块铜牌认领。杯底画着用来辨认的凹槽。"),
        "token": Action(label="取桌上的铜牌", private=True, text="铜牌折成半块，刻了灯塔窗边空椅子的轮廓。"),
        "present": Action(label="把铜牌与杯下信封对照", intent="拿已找到的半块铜牌比对杯下的信封或交给守灯人辨认",
                          requires=["sketch", "token"], text="铜牌恰好扣进杯底的凹槽。守灯人移开杯子，信封上的磕口与草图一致。",
                          locked="守灯人护住杯子。你们需要先知道辨认信封的约定，并找到约定里的信物。"),
    },
    claims={
        "sent": Claim(statement="姐姐送到了她写给守灯人的信", truth=True, belief=False, corrected_by=["present"]),
        "left": Claim(statement="姐姐按约定走了背风堤的白石路", truth=True),
    },
    dialogue={
        "letter": Dialogue(intent="问杯子下是不是她留的信或请求谈谈那封信", branches=[
            Branch(requires=["present"], lines=["他终于拿起信封。「是她那封。她知道我会把另一半留在杯底。」"]),
            Branch(lines=["「那是我自己的。她没给我留过信。」他把杯子往里推了推。"]),
        ]),
        "chair": Dialogue(intent="问为什么挪空椅子或为什么一直留着椅子", branches=[
            Branch(lines=["「涨水时这边风大。她以前总坐这里。」"]),
        ]),
    },
    ending=Ending(button="交给守灯人核对", requires=["logbook", "present"],
                  blocked="守灯人还不知道为何该打开它。先查当晚的灯号和那封信的来历。",
                  solved="守灯人把空椅子拉到桌前，自己站着读完了整封信。",
                  truth="两人先约定用熄灯表示改走白石路。姐姐把信压在杯底，留下半块铜牌作证，才熄掉两盏灯离开。守灯人把灯灭误记成她背弃约定，也把信封误认成当年退回的旧信。",
                  timeline=[
                      TimelineStep(id="signal", label="两人约定灯号", source="logbook",
                                   reveal="退潮前，两人约定两盏灯都熄就改走背风堤的白石路。"),
                      TimelineStep(id="letter", label="信封压在杯下", source="present",
                                   reveal="姐姐把自己的信压在杯底，留下半块铜牌供守灯人认领。"),
                      TimelineStep(id="departure", label="两盏灯熄灭", source="logbook",
                                   reveal="她熄掉两盏灯才离开，守灯人多年后才弄清楚她赴了约。"),
                  ]),
)

BUILTIN_CASES = {case.id: case for case in (THIRD_WINDOW, LOW_TIDE)}
