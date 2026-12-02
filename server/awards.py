"""局末颁奖只使用已经公开并有贡献的记录。"""
from dataclasses import dataclass, field


CATEGORIES = {
    "absurd": ("本局离谱奖", "意想不到但确实推进了推理的说法。", {"answer", "talk"}),
    "breakthrough": ("一问开天眼", "改变推理方向的关键一问。", {"answer"}),
    "negative": ("一声「否」救全桌", "得到否定后排除了值得怀疑的主要方向。", {"answer"}),
    "assist": ("最佳拼汤搭子", "把不同玩家的线索串成了有效推理。", {"talk"}),
    "prediction": ("龟龟预言家", "较早提出、后来被公开问答证实的具体猜想。", {"talk", "answer"}),
    "evidence": ("关键取证奖", "向队友公开一项推动机制通关的证物。", {"evidence"}),
    "shell": ("龟壳名场面", "确实反弹成功并命中原投掷者。", {"reflect"}),
}


@dataclass
class RoundAwards:
    round_id: str
    title: str
    events: list[dict]
    status: str = "queued"
    awards: list[dict] = field(default_factory=list)

    def public(self) -> dict:
        return {"round_id": self.round_id, "title": self.title, "status": self.status, "awards": self.awards}


def award_events(history: list[dict], *, relevant_evidence: set[str] | None = None) -> list[dict]:
    questions, discussions, rebounds, evidence = [], [], [], []
    for item in history:
        kind = item["kind"]
        if kind == "answer" and (item.get("score", 0) > 0 or item.get("new_facts")):
            questions.append({
                "seq": item["seq"], "pid": item["pid"], "name": item["name"],
                "kind": "answer", "text": item["q"][:240], "answer": item["a"],
                "score": item["score"], "facts": len(item.get("new_facts") or []),
            })
        elif kind == "score" and item.get("evaluated_text"):
            discussions.append({
                "seq": item["seq"], "pid": item["pid"], "name": item["name"],
                "kind": "talk", "text": item["evaluated_text"], "score": item["evaluated_score"],
            })
        elif kind == "prank" and item.get("action") == "reflect":
            rebounds.append({
                "seq": item["seq"], "pid": item["pid"], "name": item["name"],
                "kind": "reflect", "text": item["text"],
            })
        elif kind == "mechanism_line" and relevant_evidence and item.get("evidence_id") in relevant_evidence:
            evidence.append({
                "seq": item["seq"], "pid": item["finder_pid"], "name": item["finder_name"],
                "kind": "evidence", "text": item["text"],
            })
    questions.sort(key=lambda item: (-item["facts"], -item["score"], item["seq"]))
    discussions.sort(key=lambda item: (-item["score"], item["seq"]))
    return sorted(questions[:20] + discussions[:12] + rebounds[:4] + evidence[:12], key=lambda item: item["seq"])


def validate_awards(events: list[dict], nominations: list) -> list[dict]:
    by_seq = {event["seq"]: event for event in events}
    awarded = {}
    for nomination in nominations:
        if not isinstance(nomination, dict):
            continue
        category, seq = nomination.get("category"), nomination.get("seq")
        reason = nomination.get("reason")
        if not isinstance(category, str) or category not in CATEGORIES or category in awarded:
            continue
        if type(seq) is not int or seq not in by_seq or not isinstance(reason, str) or not reason.strip():
            continue
        name, _, kinds = CATEGORIES[category]
        event = by_seq[seq]
        if event["kind"] not in kinds or (category == "negative" and event.get("answer") != "否"):
            continue
        awarded[category] = {
            "category": category, "name": name, "user_id": int(event["pid"][1:]),
            "winner": event["name"], "evidence": event["text"], "reason": reason.strip()[:90],
        }
    return [awarded[category] for category in CATEGORIES if category in awarded]
