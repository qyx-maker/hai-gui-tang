"""五局定段，按 0–20 分的场均推理贡献换算龟段位。"""

PLACEMENT_ROUNDS = 5

RANKS = [
    (0.0, "巴西龟", "满大街都是，菜市场十块三只"),
    (3.0, "草龟", "渐渐找到提问的节奏"),
    (5.0, "黄缘闭壳龟", "开始问到关键"),
    (7.0, "缅甸陆龟", "能稳定推进推理"),
    (9.0, "苏卡达", "经常找到突破口"),
    (11.0, "辐射龟", "善于抓住核心机制"),
    (14.0, "亚达伯拉象龟", "在多局里贡献关键推理"),
    (17.0, "千年老龟", "持续解开谜题的关键"),
]


def contribution_breakdown(keys: int, total_keys: int, quality: int, talk: int, completion: int) -> dict[str, int]:
    """单局排位贡献：通关点 10、问法 5、讨论 2、完赛 3，合计最高 20。"""
    discovery = round(10 * min(keys, total_keys) / total_keys) if total_keys else 0
    return {"discovery": discovery, "quality": min(quality, 5), "talk": min(talk, 2), "completion": min(completion, 3)}


def contribution_score(keys: int, total_keys: int, quality: int, talk: int, completion: int) -> int:
    return sum(contribution_breakdown(keys, total_keys, quality, talk, completion).values())


def rank_of(avg: float, rounds: int) -> dict:
    """场均分 → 当前段位 / 下一档 / 进度。"""
    if rounds < PLACEMENT_ROUNDS:
        return {
            "name": "定段中",
            "note": f"已完成 {rounds}/{PLACEMENT_ROUNDS} 局排位",
            "progress": rounds / PLACEMENT_ROUNDS,
            "next": None,
            "remaining_rounds": PLACEMENT_ROUNDS - rounds,
        }
    avg = float(avg or 0)
    idx = 0
    for i, (need, _name, _note) in enumerate(RANKS):
        if avg >= need:
            idx = i

    need, name, note = RANKS[idx]
    if idx + 1 < len(RANKS):
        nxt_need, nxt_name, _ = RANKS[idx + 1]
        span = nxt_need - need
        progress = (avg - need) / span if span > 0 else 1.0
        nxt = {
            "name": nxt_name,
            "at": nxt_need,
            "to_go": round(max(0.0, nxt_need - avg), 2),
        }
    else:
        progress = 1.0
        nxt = None

    return {
        "name": name,
        "note": note,
        "min": need,
        "index": idx,
        "total": len(RANKS),
        "progress": round(max(0.0, min(1.0, progress)), 3),
        "next": nxt,
    }
