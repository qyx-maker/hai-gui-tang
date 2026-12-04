"""题库内容指纹和可以重复运行的结构验收。"""
import hashlib
import json

from .puzzles import completion_keys

CONTENT_FIELDS = (
    "title", "type", "flavor", "difficulty", "per_player", "surface", "truth", "core", "facts",
    "openers", "forbidden", "keystones", "accepted", "reject", "direction", "twist", "hidden_info",
    "series", "warnings",
)
RUBRIC = ("playability", "story", "twist", "engagement", "tension", "consistency", "clue_mapping", "budget")


def content(puzzle: dict) -> dict:
    return {key: puzzle.get(key) for key in CONTENT_FIELDS}


def fingerprint(puzzle: dict) -> str:
    payload = json.dumps(content(puzzle), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def check(puzzle: dict) -> dict:
    errors, warnings = [], []
    surface = puzzle.get("surface")
    lines = (surface.splitlines() if isinstance(surface, str) else surface) or []
    clean = isinstance(lines, list) and all(isinstance(line, str) for line in lines)
    text = "".join(lines).strip() if clean else ""
    truth = puzzle.get("truth")
    if len(text) < 10 or not isinstance(truth, str) or len(truth.strip()) < 10:
        errors.append("汤面和汤底都须包含至少十个字的可读正文")
    elif text == "".join(truth.splitlines()).strip():
        errors.append("汤面与汤底正文相同")
    if not str(puzzle.get("title") or "").strip():
        errors.append("缺少标题")
    facts = puzzle.get("facts")
    ids, fact_texts = [], []
    if isinstance(facts, list):
        for fact in facts:
            if not isinstance(fact, dict):
                continue
            key, value = fact.get("id"), fact.get("text")
            if isinstance(key, str) and key.strip() and isinstance(value, str) and value.strip():
                ids.append(key)
                fact_texts.append(value.strip())
    if not facts or len(ids) != len(facts) or len(ids) != len(set(ids)):
        errors.append("facts 须包含有效、唯一的编号和非空文本")
    elif len(set(fact_texts)) != len(fact_texts):
        errors.append("facts 包含重复描述")
    keys = puzzle.get("keystones")
    if keys:
        if not isinstance(keys, list) or not all(isinstance(key, str) for key in keys) or (
            len(set(keys)) != len(keys) or not set(keys) <= set(ids)
        ):
            errors.append("必解点须为 facts 中唯一且存在的编号")
    elif puzzle.get("source") != "builtin":
        errors.append("投稿须显式标记至少一个必解点")
    elif ids and len(ids) == len(facts):
        warnings.append("沿用旧题必解点规则，编辑时可显式标注")
        keys = sorted(completion_keys(puzzle))
    if not str(puzzle.get("core") or "").strip():
        errors.append("缺少通关结论")
    budget = puzzle.get("per_player")
    difficulty = puzzle.get("difficulty")
    ranges = {"浅": (4, 10), "中": (6, 15), "深": (10, 20)}
    if difficulty not in ranges or type(budget) is not int or not 4 <= budget <= 20:
        errors.append("难度须为浅、中、深，问数须为 4–20")
    elif not ranges[difficulty][0] <= budget <= ranges[difficulty][1]:
        warnings.append("问数偏离该难度的试推建议")
    if len(text) > 1500:
        warnings.append("汤面超过 1500 字，检查能否缩短")
    if not puzzle.get("openers"):
        warnings.append("未设置破冰方向")
    return {"passed": not errors, "errors": errors, "warnings": warnings}


def recommended(report: dict | None) -> bool:
    scores = (report or {}).get("scores") or {}
    return (bool((report or {}).get("mapping_complete")) and set(scores) == set(RUBRIC)
            and min(scores.values()) >= 7 and sum(scores.values()) >= len(RUBRIC) * 8)
