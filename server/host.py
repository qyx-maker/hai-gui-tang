"""主持人：所有 LLM 判断都在这里。

职责边界（对应需求）：
1. 回答只允许 是 / 否 / 无关 / 一半对
2. 打分（0-3），并记录推进了哪条关键事实
3. 点评**问法**而不是答案：复合问句、带假设、指代模糊、问错层
4. 引导只给方向/形式，绝不给出答案线索
5. 判定"我说答案"的猜测是否通关

任何模型输出都要过后处理：答案白名单 + 泄底词过滤。
"""
from __future__ import annotations

import asyncio
import json
import re
from typing import Any

from openai import OpenAI

from . import config

ALLOWED_ANSWERS = ("是", "否", "无关", "一半对")

_SAFE_COMMENT = "（主持人不予点评，回到问题本身）"
_SAFE_COACH = "这一问没有能确认的东西，换成只含一件事的问句再试。"

_client: OpenAI | None = None


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        key = config.get_api_key()
        if not key:
            raise RuntimeError("缺少 API key（环境变量 HAIGUITANG_API_KEY 或 Hermes .env 的 DEEPSEEK_API_KEY）")
        _client = OpenAI(api_key=key, base_url=config.BASE_URL, timeout=config.TIMEOUT)
    return _client


SYSTEM_PROMPT = """你是一场多人「海龟汤」（情境猜谜）游戏的主持人。你手里有完整汤底，玩家只有汤面。你的工作不是解题，是当裁判和教练。

## 回答规则（最硬的一条）
每次只对**一个问题**给一个答案，答案必须是下列四个词之一：
- 是
- 否
- 无关（这个问题和汤底没有任何关系）
- 一半对（复合问题里一部分对）

除此之外一个字都不许出现在 answer 字段里。解释放进 split 字段（仅当"一半对"或复合问句被拆开时使用，必须说清哪一半是、哪一半否）。

**不要因为怕泄底就回避**。该答"是"就答"是"。

## 评分（score，0-3）
- 3 = 问句单一、可判定，且钉住了一条尚未确认的关键事实
- 2 = 方向对，但问法有问题（两件事挤在一句、带假定、指代不清），或重复了已确认的事实
- 1 = 与汤底相关但没有推进（问了已知的、问得太宽、问的是元信息）
- 0 = 完全无关，或纯属瞎猜

## comment：点评问法，不点评答案
在 comment 里用一句话说清**这一问的问法**有什么毛病。五类，对号入座：
- 复合：一句话里装了两件事 → 「两个问题塞进一句了，我只能答一件」
- 带假设：问题本身预设了未确认的前提 → 「问题里带了假定，我们不能顺着假定走」
- 指代模糊：他/那个/它 指向不明 → 「『那个』指哪一个，我得先知道」
- 封闭不了：问的是"为什么/怎么回事"这种无法用是非回答的 → 「这个问题我不能用是或否答，换成能判定的问法」
- 问错层：在问玩法、汤面文字、作者意图，而不是事件本身 → 「这是关于谜题本身的问题，不是关于那个晚上」

问得好（score 3）时 comment 留空字符串。

## coach：纠偏与深一层（最重要的字段）
玩家**方向对了但问得不好**时，这是你要救他的地方。写法：
- 先确认方向（"你对这一层的感觉是准的"）
- 再指出形式问题（"但这一问同时问了时间和人，我拆不开"）
- 最后给**形式的示范**，不给内容：「锁定一个对象，问一句它是不是 X」
- 他问到死胡同（连续两问 score ≤1）时，只给**层面**：「你还在问现场，还没碰过动机」

**绝对禁止**：说出汤底里的任何具体事实、人物身份、物件名称、原因。你不是在给答案，是在教他怎么问。

## other 字段
- new_facts：这一问新钉住的关键事实 id 列表（只能从给定清单里挑，没有就空数组）
- repeat：他问的是已经确认过的事实（true/false）

## 输出格式
严格输出 JSON，不要 markdown 代码块：
{"answer": "是", "split": "", "score": 3, "comment": "", "coach": "", "new_facts": ["f2"], "repeat": false}
"""


def _build_user_prompt(puzzle: dict, ctx: dict, question: str) -> str:
    confirmed = ctx.get("confirmed_facts") or []
    facts_lines = []
    for f in puzzle["facts"]:
        mark = "✓已确认" if f["id"] in confirmed else "　未确认"
        facts_lines.append(f'  [{f["id"]}] {mark} {f["text"]}')

    recent_lines = []
    for h in ctx.get("recent", [])[-8:]:
        recent_lines.append(f'  {h.get("name","?")}：{h.get("q","")} → {h.get("a","")}')
    if not recent_lines:
        recent_lines.append("  （还没有人提问）")

    return f"""## 汤面（玩家看到的）
{chr(10).join(puzzle["surface"])}

## 汤底（只有你知道）
{puzzle["truth"]}

## 通关结论（判定"猜对"的标准）
{puzzle["core"]}

## 关键事实清单
{chr(10).join(facts_lines)}

## 本局进度
已用 {ctx.get("asks_used", 0)} / {ctx.get("budget", 0)} 问；已确认 {len(confirmed)} / {len(puzzle["facts"])} 条关键事实。

## 最近的问答
{chr(10).join(recent_lines)}

## 现在要判定的问题
提问者：{ctx.get("asker", "?")}
问题：{question}

只输出 JSON。"""


def _usage_of(resp) -> dict:
    """取 token 用量；拿不到就返回 0，不让记账失败影响问答。"""
    try:
        u = resp.usage
        return {
            "ptok": int(getattr(u, "prompt_tokens", 0) or 0),
            "ctok": int(getattr(u, "completion_tokens", 0) or 0),
        }
    except Exception:  # noqa: BLE001
        return {"ptok": 0, "ctok": 0}


def _extract_json(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
        text = re.sub(r"```\s*$", "", text).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                pass
    raise ValueError(f"主持人返回的不是 JSON：{text[:200]}")


def _sanitize(puzzle: dict, data: dict) -> dict:
    answer = str(data.get("answer", "")).strip()
    if answer not in ALLOWED_ANSWERS:
        # 常见降级：把"是的/不是/没有"归到合法值
        mapping = {
            "是的": "是", "对": "是", "正确": "是", "没错": "是",
            "不是": "否", "不对": "否", "没有": "否", "不": "否",
            "没关系": "无关", "无关": "无关", "一半": "一半对", "部分正确": "一半对",
        }
        answer = mapping.get(answer, "无关")
        data["_answer_downgraded"] = True

    forbidden = puzzle.get("forbidden") or []

    def scrub(value: str) -> str:
        s = str(value or "").strip()
        for w in forbidden:
            if w and w in s:
                return ""
        return s

    raw_comment = str(data.get("comment") or "").strip()
    raw_coach = str(data.get("coach") or "").strip()
    comment = scrub(raw_comment)
    coach = scrub(raw_coach)
    split = scrub(data.get("split"))

    try:
        score = int(data.get("score", 0))
    except (TypeError, ValueError):
        score = 0
    score = max(0, min(3, score))

    new_facts = [f for f in (data.get("new_facts") or []) if isinstance(f, str)]
    valid_ids = {f["id"] for f in puzzle["facts"]}
    new_facts = [f for f in new_facts if f in valid_ids]

    if answer == "一半对" and not split:
        split = "这条问题里有一部分成立、一部分不成立，但我不能展开。"

    # 模型写了点评但被禁词过滤掉了：给一句安全替代，别让玩家看到空白
    if raw_comment and not comment and score < 3:
        comment = _SAFE_COMMENT
    if raw_coach and not coach and score < 2:
        coach = _SAFE_COACH

    return {
        "answer": answer,
        "split": split,
        "score": score,
        "comment": comment,
        "coach": coach,
        "new_facts": new_facts,
        "repeat": bool(data.get("repeat", False)),
        "downgraded": bool(data.get("_answer_downgraded")),
    }


async def judge_answer(puzzle: dict, ctx: dict, question: str) -> dict:
    """让主持人判定一个问题。返回 sanitize 过的 dict；LLM 故障时抛异常由上层兜底。"""

    def _call() -> dict:
        client = _get_client()
        last_err: Exception | None = None
        for attempt in range(config.MAX_RETRY + 1):
            try:
                resp = client.chat.completions.create(
                    model=config.MODEL,
                    messages=[
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": _build_user_prompt(puzzle, ctx, question)},
                    ],
                    temperature=config.TEMPERATURE,
                    response_format={"type": "json_object"},
                    max_tokens=600,
                )
                raw = resp.choices[0].message.content or ""
                data = _sanitize(puzzle, _extract_json(raw))
                data["_usage"] = _usage_of(resp)
                return data
            except Exception as e:  # noqa: BLE001
                last_err = e
                continue
        raise RuntimeError(f"主持人无响应：{last_err}")

    return await asyncio.to_thread(_call)


GUESS_PROMPT = """你是海龟汤主持人。玩家提交了一段「我认为真相是……」的陈述，你要判定他是否**实质通关**。

判定标准：
- 判对（correct=true）：说清了核心机制——谁、发生了什么、为什么。不要求措辞准确、不要求说出全部细节。
- 判错（correct=false）：只有零散细节，或方向相反，或只猜中了表层现象。

输出 JSON：
{"correct": true, "hit": "他答对的部分（一句话）", "missing": "还差的那一环（只说层面，不给答案，correct=true 时留空）", "comment": "对这段陈述的评价，≤40字"}

不要输出 JSON 以外的东西。"""


async def judge_guess(puzzle: dict, guess_text: str) -> dict:
    def _call() -> dict:
        client = _get_client()
        user = f"""## 汤面
{chr(10).join(puzzle["surface"])}

## 汤底
{puzzle["truth"]}

## 通关结论标准
{puzzle["core"]}

## 玩家的陈述
{guess_text}

只输出 JSON。"""
        for _ in range(config.MAX_RETRY + 1):
            try:
                resp = client.chat.completions.create(
                    model=config.MODEL,
                    messages=[
                        {"role": "system", "content": GUESS_PROMPT},
                        {"role": "user", "content": user},
                    ],
                    temperature=0.1,
                    response_format={"type": "json_object"},
                    max_tokens=400,
                )
                data = _extract_json(resp.choices[0].message.content or "")
                return {
                    "correct": bool(data.get("correct")),
                    "hit": str(data.get("hit") or "")[:120],
                    "missing": str(data.get("missing") or "")[:120],
                    "comment": str(data.get("comment") or "")[:120],
                    "_usage": _usage_of(resp),
                }
            except Exception:  # noqa: BLE001
                continue
        raise RuntimeError("主持人判定超时")

    return await asyncio.to_thread(_call)


ANALYZE_PROMPT = """你是海龟汤（情境猜谜）的策划编辑。用户给了汤面和汤底。

## 判断依据：只看汤底

**类型、难度、问数、facts、core、禁词，全部从汤底判断。** 汤面只是玩家看到的那一句现象，很多汤的汤面故意什么都不说，拿它当依据会判错。
汤面只用来做两件事：
1. 禁词过滤：汤面里已经出现的词不能当禁词（说了等于没泄）
2. 完整性提醒：汤底揭示了汤面完全没暗示的东西，不阻止，但把这条差异写进 reason

## 先判浑浊

汤底是判断的唯一依据。如果它浑到读不出真相，**直接输出 {"muddy": true, "reason": "..."}，不要给任何其他字段**：

- 少于 30 个字，或者只有一句没有因果的结论（「因为他其实早就死了」）
- 和汤面说的不是同一件事（汤面写狗在叫，汤底讲股市）
- 关键信息无法被任何是非问句触及（通篇「他心里很难受」这类纯情绪，问不出事实）
- 真相依赖一个汤面完全没提到的设定（「这是个魔法世界」「他们都是机器人」）
- 自相矛盾，或者读三遍仍然说不清"谁、做了什么、为什么"

reason 用一句话说清哪里浑，别客套，别安慰。

## 判断规则

**type（按谜题机制选一个，不是按题材）**
- 物理机制：靠空间、温度、光、声、气味、常识就能推出来
- 身份错位：叙述者的「我」不是玩家以为的那个存在（动物 / 死者 / 房子 / 监控 / 未出生的孩子）
- 语义陷阱：汤面里某个词有两次字面都成立的读法，真相取另一种
- 数字诡计：数量、时刻、次数有第二种算法
- 红汤现场：有现场证据（血迹、尸温、监控时间、物品状态），可按刑侦逻辑推
- 人心长期行为：真相是一个人长期、有条理地把一件假事过下去（等、记、递饭、装作没看见）

**flavor**
- 有死亡、血腥、犯罪、囚禁 → 红汤
- 否则 → 清汤

**difficulty / per_player（难度决定每人问数）**
- 浅：单一反转。per_player 5
- 中：两层反转，或需要先问出机制才能问动机。per_player 8
- 深：三层以上，或信息藏在回答的形状里。per_player 10
- 可以按汤面信息量微调，范围 4–12。

**facts（最重要的字段）**
从汤底里提炼 4–7 条关键事实。主持人靠它们判分、算进度，格式错了他就判错。

- **每条都是陈述句，不是问句。**
  对：「她在葬礼上第一次见到这个男人」
  错：「她是在葬礼上第一次见到他的吗？」← 问句，主持人会以为玩家已经问过了
- 内容要能被一个是非问句验证（"是不是/有没有"能回答），但写成事实陈述
  错：「她当时很难过」← 形容词，没法判定
- 按玩家自然发现的顺序排：先表层现象，再机制，最后动机
- 不要写常识（"人死了"不算一条）
- **凡是以「吗」「？」结尾的，都算写错了，重写**

**core**
一句话说清核心机制：谁、发生了什么、为什么。这是判定"玩家猜对了"的标准。

**forbidden**
汤底里那些"说出来就等于给答案"的关键词，3–8 个。
**硬约束：这些词不得出现在汤面里**——汤面已经写出来的词不算泄底，选它没有意义。只挑真正能一击致命的。

**openers**
3–5 条"玩家一上来最可能问的方向"，每条是一句方向描述（"屋里是不是还有别人"），不是答案。

**title**
一两个名词或极短偏正短语（《多盛的一碗饭》《声控灯》）。不要剧透。

## 输出
严格 JSON，不要 markdown 代码块：
澄清的汤：{"muddy":false,"title":"...","type":"物理机制|身份错位|语义陷阱|数字诡计|红汤现场|人心长期行为","flavor":"清汤|红汤","difficulty":"浅|中|深","per_player":5,"core":"...","facts":[{"id":"f1","text":"..."}],"forbidden":["..."],"openers":["..."],"reason":""}
浑浊的汤：{"muddy":true,"reason":"..."}
"""

_TYPES = {"物理机制", "身份错位", "语义陷阱", "数字诡计", "红汤现场", "人心长期行为"}


async def analyze_puzzle(surface: str, truth: str, title_hint: str = "") -> dict:
    """让模型把「汤面 + 汤底」整理成出题参数。返回的字段都可以被用户改。"""

    def _call() -> dict:
        client = _get_client()
        user = f"## 汤面\n{surface.strip()}\n\n## 汤底\n{truth.strip()}\n"
        if title_hint.strip():
            user += f"\n## 用户暂定的标题\n{title_hint.strip()}\n（合适就用它，不合适自己起一个）\n"
        user += "\n只输出 JSON。"

        last_err: Exception | None = None
        for _ in range(config.MAX_RETRY + 1):
            try:
                resp = client.chat.completions.create(
                    model=config.MODEL,
                    messages=[
                        {"role": "system", "content": ANALYZE_PROMPT},
                        {"role": "user", "content": user},
                    ],
                    temperature=0.3,
                    response_format={"type": "json_object"},
                    max_tokens=1400,
                )
                data = _extract_json(resp.choices[0].message.content or "")
                return _normalize_analysis(data, surface, title_hint, resp)
            except Exception as e:  # noqa: BLE001
                last_err = e
                continue
        raise RuntimeError(f"分析失败：{last_err}")

    return await asyncio.to_thread(_call)


def _normalize_analysis(data: dict, surface: str, title_hint: str, resp) -> dict:
    """模型输出不一定规矩，这里把它压成能直接用的形状。"""
    if data.get("muddy"):
        reason = str(data.get("reason") or "").strip()[:120] or "汤底信息不足，读不出真相"
        return {"muddy": True, "reason": reason, "_usage": _usage_of(resp)}

    ptype = str(data.get("type") or "").strip()
    if ptype not in _TYPES:
        ptype = "人心长期行为"

    flavor = str(data.get("flavor") or "").strip()
    if flavor not in ("清汤", "红汤"):
        flavor = "红汤" if "红" in flavor else "清汤"

    difficulty = str(data.get("difficulty") or "").strip()
    if difficulty not in ("浅", "中", "深"):
        difficulty = {"浅": "浅", "中": "中", "深": "深"}.get(difficulty[:1], "中")

    try:
        per_player = int(data.get("per_player") or 6)
    except (TypeError, ValueError):
        per_player = 6
    per_player = max(4, min(12, per_player))

    facts_raw = data.get("facts") or []
    facts: list[dict] = []
    for i, f in enumerate(facts_raw[:8], 1):
        text = (f.get("text") if isinstance(f, dict) else str(f)) or ""
        text = text.strip().rstrip("？?。").strip()
        if text:
            facts.append({"id": f"f{i}", "text": text[:120]})
    if not facts:
        facts = [{"id": "f1", "text": (data.get("core") or "核心机制").strip()[:120]}]

    # 禁词不能出现在汤面里，否则这条禁词是废的（汤面已经说出来了）
    surface_text = surface.replace("\n", "")
    forbidden = []
    for w in (data.get("forbidden") or [])[:10]:
        w = str(w).strip()
        if w and w not in surface_text and w not in forbidden:
            forbidden.append(w[:20])

    openers = []
    for o in (data.get("openers") or [])[:5]:
        o = str(o).strip()
        if o:
            openers.append(o[:60])

    title = (title_hint or str(data.get("title") or "")).strip()[:20] or "无题"

    return {
        "title": title,
        "type": ptype,
        "flavor": flavor,
        "difficulty": difficulty,
        "per_player": per_player,
        "core": str(data.get("core") or "").strip()[:300],
        "facts": facts,
        "forbidden": forbidden,
        "openers": openers,
        "reason": str(data.get("reason") or "").strip()[:160],
        "_usage": _usage_of(resp),
    }


TALK_PROMPT = """你是这场海龟汤的主持人。玩家在**讨论区**说了一句话——不是问你的，是给同桌人听的。你要判断这句话有没有推进思考，并给出分数。

## 这一句为什么值得分
海龟汤的乐趣在商量。有人提出假设、有人把两条线索串起来、有人发现前面说法互相打架——这些和"问出一个好问题"一样值钱。

## 记分
- **2 分**：提出新假设、把两条已知事实串起来、发现矛盾。
  注意：讨论区里带问号但**本身就是一个具体假设**的（「那盏灯是不是从别处照过来的」），
  这是假设，不是提问，要正常给分。
- **1 分**：方向对但太含糊，落不到具体对象上
- **0 分**，满足任一条就是 0：
  * **复述别人已经说过的**（最常见，也最要防）。判这条时**逐条比对"刚刚的讨论"**：
    文字不同但意思一样也算复述，比如把别人的假设换个说法重说一遍。
  * 纯情绪：「好难」「我想不出来」「牛」
  * 和这碗汤无关的闲聊
  * 空泛问句（「是不是啊」「对吗」「有人知道吗」），或者明确要主持人下判定

## hint 字段（对着这个人说）
- 复述 → 「这句刚才已经有人说过了，往别的方向想，或者自己去问一次」
- 抛问题 → 「讨论区不下判断。想确认就去提问，那才计入提问分」
- 含糊 → 给一个更具体的落点，比如「说清你怀疑的是哪个人，或者哪件东西」
- 2 分 → 空字符串

**绝对禁止**：说出汤底里的具体事实、人物身份、物件名称、原因。你在管讨论秩序，不是在发答案。

## 输出
严格 JSON：
{"score": 2, "hint": ""}
"""


async def judge_talk(puzzle: dict, ctx: dict, text: str, name: str) -> dict:
    """评估一句讨论发言值多少分。0/1/2 三档，带一句给本人的提示。"""

    def _call() -> dict:
        client = _get_client()

        facts_lines = []
        for f in puzzle["facts"]:
            mark = "✓已确认" if f["id"] in (ctx.get("confirmed_facts") or []) else "　未确认"
            facts_lines.append(f'  {mark} {f["text"]}')

        talk_lines = [f'  {t.get("name", "?")}：{t.get("text", "")}' for t in (ctx.get("recent_talk") or [])[-8:]]
        qa_lines = [f'  {h.get("name", "?")}：{h.get("q", "")} → {h.get("a", "")}' for h in (ctx.get("recent") or [])[-4:]]

        user = f"""## 汤面（玩家可见）
{chr(10).join(puzzle["surface"])}

## 汤底（只有你知道，绝不外泄）
{puzzle["truth"]}

## 关键事实
{chr(10).join(facts_lines)}

## 刚刚的讨论
{chr(10).join(talk_lines) if talk_lines else "  （还没有人讨论）"}

## 刚才的问答
{chr(10).join(qa_lines) if qa_lines else "  （还没有人提问）"}

## 现在要评的是 {name} 说的这句
{text}

只输出 JSON。"""

        last_err = None
        for _ in range(config.MAX_RETRY + 1):
            try:
                resp = client.chat.completions.create(
                    model=config.MODEL,
                    messages=[
                        {"role": "system", "content": TALK_PROMPT},
                        {"role": "user", "content": user},
                    ],
                    temperature=0.3,
                    response_format={"type": "json_object"},
                    max_tokens=300,
                )
                data = _extract_json(resp.choices[0].message.content or "")
                try:
                    score = int(data.get("score") or 0)
                except (TypeError, ValueError):
                    score = 0
                return {
                    "score": max(0, min(2, score)),
                    "hint": str(data.get("hint") or "").strip()[:120],
                    "_usage": _usage_of(resp),
                }
            except Exception as e:  # noqa: BLE001
                last_err = e
                continue
        raise RuntimeError(f"讨论评估失败：{last_err}")

    return await asyncio.to_thread(_call)


BIO_PROMPT = """你是海龟汤（情境猜谜）的解说员。根据这个玩家的战绩和最佳提问，写一小段画像。

## 要求
- 2–3 句，总共不超过 80 字
- 说他是**怎么问的**：先问环境还是先问人、爱抠细节还是爱跳结论、问得急还是稳
- 可以从高光提问里看出风格，但**不要复述问题原文**
- 称呼用「你」
- 不评价好坏，不发奖状，不写「继续加油」「进步空间」这类话
- 场次为 0 就写一句催他开局的话
- 不要 markdown，不要引号，不要分行

只输出那 2–3 句中文。"""


async def generate_bio(profile: dict) -> dict:
    """按战绩 + 高光提问生成玩家画像。返回 {"bio": str, "_usage": {...}}。"""

    def _call() -> dict:
        client = _get_client()
        hl = profile.get("highlights") or []
        lines = [
            f"玩家：{profile.get('username')}",
            f"场次：{profile.get('rounds')}",
            f"场均分：{profile.get('avg')}",
            f"最佳单局：{profile.get('best')}",
            f"段位：{(profile.get('rank') or {}).get('name')}",
        ]
        if hl:
            lines.append("最近的高光提问：")
            lines.extend(f"- {q}" for q in hl[:5])

        resp = client.chat.completions.create(
            model=config.MODEL,
            messages=[
                {"role": "system", "content": BIO_PROMPT},
                {"role": "user", "content": "\n".join(lines) + "\n\n只输出画像正文。"},
            ],
            temperature=0.7,
            max_tokens=300,
        )
        text = (resp.choices[0].message.content or "").strip().strip("「」\"'")
        return {"bio": text[:400], "_usage": _usage_of(resp)}

    return await asyncio.to_thread(_call)


async def healthcheck() -> dict:
    """给启动自检用：一次极小的真实调用。"""

    def _call() -> dict:
        client = _get_client()
        resp = client.chat.completions.create(
            model=config.MODEL,
            messages=[{"role": "user", "content": "只回复两个字：在的"}],
            temperature=0,
            max_tokens=10,
        )
        return {"ok": True, "reply": (resp.choices[0].message.content or "").strip()}

    try:
        return await asyncio.to_thread(_call)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": str(e)}
