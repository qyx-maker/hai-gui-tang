"""龟品种段位。

按**场均分**换算，不按累计分——打得多不等于打得好。
场均分不可能是三位数，所以分档同比缩小十倍（相当于把累计分那张表整体除以 10）。
"""

RANKS = [
    (0.0, "巴西龟", "满大街都是，菜市场十块三只"),
    (1.0, "草龟", "能养活，但不值钱"),
    (3.0, "黄缘闭壳龟", "开始有人问价"),
    (6.0, "缅甸陆龟", "中档，得备个案"),
    (10.0, "苏卡达", "大只、费钱、爱挖洞"),
    (15.0, "辐射龟", "保护动物，查得严"),
    (22.0, "亚达伯拉象龟", "一百多公斤，动物园级别"),
    (30.0, "千年老龟", "传说，没人见过"),
]


def rank_of(avg: float) -> dict:
    """场均分 → 当前段位 / 下一档 / 进度。"""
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
