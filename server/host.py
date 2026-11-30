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
