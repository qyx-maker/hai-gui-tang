"""一局内的公开协作稿。结构校验与原有通关判定互相独立。"""
from __future__ import annotations

STAGES = ("cause", "action", "mechanism", "outcome")
MAX_CARDS = 24
MAX_LINKS = 48


class CausalChain:
    def __init__(self, title: str):
        self.title = title
        self.revision = 0
        self.cards: dict[int, dict] = {}
        self.links: dict[tuple[int, int], dict] = {}
        self.submission: dict | None = None

    def edit(self, message: dict, actor: dict, sources: dict[int, dict]) -> bool:
        revision = message.get("revision")
        if type(revision) is not int or revision != self.revision:
            raise ValueError("队友刚更新了因果链，请按最新桌面再操作")
        action = message.get("action")
        seq = message.get("seq")
        if action == "add" and type(seq) is int:
            if seq in self.cards:
                return False
            source = sources.get(seq)
            if source is None:
                raise ValueError("只能收录本局已确认的公开线索")
            if len(self.cards) >= MAX_CARDS:
                raise ValueError(f"因果链最多收录 {MAX_CARDS} 张证据卡")
            self.cards[seq] = {**source, "stage": None, "added_by": actor, "organized_by": None}
        elif action == "stage" and type(seq) is int:
            card = self._card(seq, sources)
            stage = message.get("stage")
            if stage not in STAGES and stage is not None:
                raise ValueError("请选择有效的证据分类")
            if card["stage"] == stage:
                return False
            for start, end in self.links:
                if seq in (start, end) and not self._adjacent(
                    stage if start == seq else self.cards[start]["stage"],
                    stage if end == seq else self.cards[end]["stage"],
                ):
                    raise ValueError("这张卡已有连线，请先移除冲突的关联")
            self.cards[seq] = {**card, "stage": stage, "organized_by": actor}
        elif action == "remove" and type(seq) is int and seq in self.cards:
            self.cards.pop(seq)
            self.links = {key: link for key, link in self.links.items() if seq not in key}
        elif action in ("link", "unlink"):
            start, end = message.get("source"), message.get("target")
            if type(start) is not int or type(end) is not int:
                raise ValueError("请选择关联的两张证据卡")
            pair = (start, end)
            if action == "unlink":
                if self.links.pop(pair, None) is None:
                    return False
            else:
                origin, target = self._card(start, sources), self._card(end, sources)
                if not self._adjacent(origin["stage"], target["stage"]):
                    raise ValueError("连线须从当前阶段指向下一阶段")
                reason = message.get("reason")
                if not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 140:
                    raise ValueError("请用 1–140 字说明两张证据如何关联")
                if pair in self.links:
                    raise ValueError("这两张证据已经有连线")
                if len(self.links) >= MAX_LINKS:
                    raise ValueError(f"因果链最多连接 {MAX_LINKS} 条关联")
                self.links[pair] = {"source": start, "target": end, "reason": reason.strip(), "by": actor}
        elif action == "submit":
            self._validate(sources)
            if self.submission and self.submission["revision"] == self.revision:
                return False
            self.submission = {**self._version(sources), "revision": self.revision + 1, "by": actor}
        else:
            raise ValueError("请选择有效的因果链操作")
        self.revision += 1
        return True

    @staticmethod
    def _adjacent(start: str | None, end: str | None) -> bool:
        return start in STAGES and end in STAGES and STAGES.index(end) == STAGES.index(start) + 1

    def _card(self, seq: int, sources: dict[int, dict]) -> dict:
        card = self.cards.get(seq)
        if card is None or seq not in sources:
            raise ValueError("这张证据已移除或不再是确认线索")
        return card

    def _validate(self, sources: dict[int, dict]) -> None:
        if self.cards.keys() - sources.keys():
            raise ValueError("有线索已改判，请先移除失效证据")
        if {card["stage"] for card in self.cards.values()} != set(STAGES):
            raise ValueError("请为四个阶段都整理证据，并处理所有待归类卡片")
        incoming = {end for _, end in self.links}
        outgoing = {start for start, _ in self.links}
        for seq, card in self.cards.items():
            if (card["stage"] != "cause" and seq not in incoming) or (
                card["stage"] != "outcome" and seq not in outgoing
            ):
                raise ValueError("请将每张证据接入从起因到结果的链条")

    def _version(self, sources: dict[int, dict]) -> dict:
        people: dict[str, dict] = {}

        def credit(person: dict | None, field: str) -> None:
            if person is None:
                return
            row = people.setdefault(person["id"], {
                **person, "found": 0, "added": 0, "organized": 0, "linked": 0,
            })
            row[field] += 1

        for seq, card in self.cards.items():
            if seq not in sources:
                continue
            credit(card["finder"], "found")
            credit(card["added_by"], "added")
            credit(card["organized_by"], "organized")
        for link in self.links.values():
            if link["source"] in sources and link["target"] in sources:
                credit(link["by"], "linked")
        return {
            "cards": [{**card, "valid": seq in sources} for seq, card in self.cards.items()],
            "links": list(self.links.values()),
            "contributions": list(people.values()),
        }

    def public(self, sources: dict[int, dict]) -> dict:
        return {
            **self._version(sources),
            "title": self.title,
            "revision": self.revision,
            "submission": self.submission,
        }
