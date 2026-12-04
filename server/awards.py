"""局末颁奖只使用已经公开并有贡献的记录。"""
from dataclasses import dataclass, field


CATEGORIES = {
    "absurd": ("本局离谱奖", "意想不到但确实推进了推理的说法。", {"answer", "talk"}),
    "breakthrough": ("一问开天眼", "改变推理方向的关键一问。", {"answer"}),
    "negative": ("一声「否」救全桌", "得到否定后排除了值得怀疑的主要方向。", {"answer"}),
    "assist": ("最佳拼汤搭子", "把不同玩家的线索串成了有效推理，或公开思路被同桌接力验证。", {"talk", "relay"}),
    "organize": ("桌面整理手", "收录或归类了有助于区分事件阶段的公开证据。", {"organized"}),
    "causal": ("因果连线手", "为两条有效公开证据写出具体关联。连线代表探索中的假设。", {"linked"}),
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


def award_events(
    history: list[dict], *, relevant_evidence: set[str] | None = None,
    exploration: dict | None = None, chain: dict | None = None,
) -> list[dict]:
    questions, discussions, rebounds, evidence = [], [], [], []
    for item in history:
        if item.get("to"):
            continue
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
    events = questions[:20] + discussions[:12] + rebounds[:4] + evidence[:12]
    events.sort(key=lambda item: item["seq"])
    if not exploration:
        return events

    at = max((item["seq"] for item in history), default=0)
    by_seq = {item["seq"]: item for item in history if not item.get("to")}
    candidates = []
    for relay in exploration["relays"][:8]:
        source = by_seq.get(relay["source_seq"])
        if source and source["kind"] == "talk":
            candidates.append(("relay", {"id": source["pid"], "name": source["name"]},
                               f'{relay["source_text"]} → {relay["to_name"]}问：{relay["question_text"]}'))
    if chain:
        cards = {card["seq"]: card for card in chain["cards"] if card["valid"]}
        for card in list(cards.values())[:8]:
            actor = card["organized_by"] or card["added_by"]
            action = "整理了证据" if card["organized_by"] else "收录了证据"
            candidates.append(("organized", actor, f'{action}：「{card["text"]}」'))
        for link in [entry for entry in chain["links"] if entry["source"] in cards and entry["target"] in cards][:8]:
            left, right = cards[link["source"]]["text"], cards[link["target"]]["text"]
            candidates.append(("linked", link["by"], f'「{left}」→「{right}」：{link["reason"]}'))
    for offset, (kind, actor, text) in enumerate(candidates, 1):
        events.append({"seq": at + offset, "kind": kind, "pid": actor["id"], "name": actor["name"], "text": text[:500]})
    return events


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
