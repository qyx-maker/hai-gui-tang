"""团队探索的公开投影。事实 ID 只在本模块内用于去重。"""
from __future__ import annotations

from typing import TYPE_CHECKING
from unicodedata import normalize

if TYPE_CHECKING:
    from .game import Room

DIMENSIONS = ("found", "excluded", "linked", "hypotheses", "revised", "relays", "organized")


def table_question_key(text: str) -> str:
    return "".join(char for char in normalize("NFKC", text).casefold() if char.isalnum())


def exploration_summary(room: Room, chain: dict | None, *, closed: bool) -> dict:
    players = {**room.players, **room.departed}
    counts = {pid: dict.fromkeys(DIMENSIONS, 0) for pid in players}
    totals = dict.fromkeys(DIMENSIONS, 0)
    discoveries, exclusions, relays, hypotheses = [], [], [], []
    team_facts, excluded, used_refs = set(), set(), set()
    player_facts = {pid: set() for pid in players}
    for item in room.history:
        if item["kind"] != "answer" or item.get("to") or (pid := item["pid"]) not in players:
            continue
        verdict, seq = item["a"], item["seq"]
        row = {"seq": seq, "author_id": pid, "name": item["name"], "text": item["q"], "verdict": verdict}
        fresh = set()
        if verdict in ("是", "一半对"):
            facts = room.answer_evidence.get(seq, set()) & room.confirmed
            fresh = facts - player_facts[pid]
            player_facts[pid].update(fresh)
            counts[pid]["found"] += len(fresh)
            new_to_table = facts - team_facts
            if new_to_table:
                team_facts.update(new_to_table)
                discoveries.append({**row, "facts": len(new_to_table)})
        if verdict == "否" and not item.get("repeat") and item["score"] >= 2:
            key = table_question_key(item["q"])
            if key and key not in excluded:
                excluded.add(key)
                exclusions.append({**row, "facts": 0})
                counts[pid]["excluded"] += 1
        if not fresh or item.get("repeat"):
            continue
        for ref in item.get("discussion_refs") or ():
            author, source = ref["pid"], ref["seq"]
            if author == pid or author not in players or (source, pid) in used_refs:
                continue
            used_refs.add((source, pid))
            counts[author]["relays"] += 1
            counts[pid]["relays"] += 1
            relays.append({"source_seq": source, "question_seq": seq, "from_name": ref["name"], "to_name": item["name"],
                           "source_text": ref["text"], "question_text": item["q"]})

    for pid, player in players.items():
        seen_text = set()
        public_versions = {entry.version for entry in player.theories if entry.public}
        for entry in player.theories:
            if not entry.public:
                continue
            row = entry.snapshot(public_versions)
            hypotheses.append(row)
            text_key = normalize("NFKC", " ".join(entry.text.split())).casefold()
            if text_key in seen_text:
                continue
            seen_text.add(text_key)
            dimension = "revised" if "revises" in row else "hypotheses"
            counts[pid][dimension] += 1
            totals[dimension] += 1
    hypotheses.sort(key=lambda entry: entry["submitted_at"])

    if chain:
        valid = {card["seq"] for card in chain["cards"] if card["valid"]}
        totals["linked"] = sum(link["source"] in valid and link["target"] in valid for link in chain["links"])
        for row in chain["contributions"]:
            if row["id"] in counts:
                counts[row["id"]]["linked"] = row["linked"]
                counts[row["id"]]["organized"] = row["added"] + row["organized"]
        totals["organized"] = sum(count["organized"] for count in counts.values())

    totals.update(found=len(team_facts), excluded=len(exclusions), relays=len(relays))
    people = []
    for pid, player in players.items():
        if player.solved:
            status = "solved"
        elif player.concluded:
            status = "concluded"
        elif not player.online:
            status = "left"
        else:
            status = "watching" if player.watching else "playing"
        people.append({"id": pid, "name": player.name, "status": status, "counts": counts[pid]})
    return {
        "round_id": room.round_id, "title": room.puzzle["title"], "closed": closed,
        "outcome": "solved" if any(player.solved for player in players.values()) else "open",
        "totals": totals, "people": people, "discoveries": discoveries,
        "exclusions": exclusions, "hypotheses": hypotheses, "relays": relays,
    }
