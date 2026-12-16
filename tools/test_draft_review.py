"""独立虚构样稿，模拟模型返回。python -m unittest tools.test_draft_review"""
from copy import deepcopy
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi import HTTPException

from server import app, draft_review, host, puzzles, store


DRAFT = {
    "title": "彩排", "type": "物理机制", "flavor": "清汤", "difficulty": "深",
    "surface": ["明明只来了一位演员，幕布上却有两个人影。", "我关掉左灯，右边那个人消失了。导演说我关错了，应该留着它。"],
    "truth": "两个侧灯照着同一位演员。左灯把影子投向幕布右侧，导演要留下右侧的影子，所以该关右灯。",
    "core": "左灯投出要保留的右影，应关右灯。", "twist": "同一人的两个影子", "hidden_info": "导演要保留右影。",
    "facts": [{"id": "f3", "text": "两道影子来自同一个人"}, {"id": "f1", "text": "侧灯交叉投影"},
              {"id": "f4", "text": "导演想要右影"}],
    "keystones": ["f3", "f1", "f4"], "forbidden": ["交叉投影", "右影"], "openers": ["两人的关系"],
    "accepted": ["两个灯照一个人，关右灯留右影", "同一人交叉投影，导演要保留右边"],
    "reject": ["幕布后有人", "录像投影"],
}
REPORT = {
    "passed": True,
    "paths": [
        {"quote": "两个人影", "steps": [
            {"question": "两道影子是同一个人的吗？", "answer": "是", "fact_id": "f3"},
            {"question": "光线从两侧交叉投来吗？", "answer": "是", "fact_id": "f1"}]},
        {"quote": "应该留着它", "steps": [
            {"question": "导演想让右边的人影留下吗？", "answer": "是", "fact_id": "f4"}]},
    ],
    "alternative": "有人站在布后", "refuted_by": "f3", "turn": "两人其实同源。要留右影就不能关左灯。",
}


def response(data):
    message = SimpleNamespace(content=json.dumps(data, ensure_ascii=False))
    return SimpleNamespace(choices=[SimpleNamespace(message=message)],
                           usage=SimpleNamespace(prompt_tokens=20, completion_tokens=8))


class DraftReviewTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(patch.object(app, "cur_user", return_value={"id": 1, "username": "编辑", "role": "admin"}))
        self.usage = self.enterContext(patch.object(store, "log_usage"))
        self.client = self.enterContext(patch.object(host, "_get_client")).return_value
        self.model = self.client.with_options.return_value.chat.completions.create
        self.body = app.DraftPuzzle(inspiration="只到了一位演员，出现两个人影", target_difficulty="深")

    async def analyze(self, *responses):
        self.model.side_effect = [response(data) for data in responses]
        return await app.api_analyze_puzzle(self.body, None)

    async def test_rewrite_requires_another_review_and_records_all_usage(self):
        rejected = {"passed": False, "fix": "导演在换灯前需要知道哪侧人影该留下。"}
        result = await self.analyze(DRAFT, rejected, DRAFT, REPORT)
        self.assertTrue(result["trial"]["revised"])
        self.assertEqual(result["draft"]["keystones"], ["f3", "f1", "f4"])
        self.assertEqual(result["draft"]["per_player"], 18)
        self.assertNotIn("trial", result["draft"])
        self.assertNotIn("trial", puzzles.public_card({"id": "test", **result["draft"]}))
        calls = [call.kwargs["messages"] for call in self.model.call_args_list]
        self.assertEqual(len(calls), 4)
        self.assertEqual(calls[1][0]["content"], draft_review.REVIEW_PROMPT)
        self.assertIn(rejected["fix"], calls[2][1]["content"])
        self.assertNotIn(rejected["fix"], calls[3][1]["content"])
        self.assertEqual(self.usage.call_args.args[-2:], (80, 32))
        self.assertNotIn(self.body.inspiration, str(self.usage.call_args))
        self.assertTrue(all(c.kwargs["max_retries"] == 0 for c in self.client.with_options.call_args_list))

    async def test_bad_first_pass_or_invalid_retry_never_substitutes_first_fact(self):
        broken = dict(DRAFT, keystones=["f42"])
        result = await self.analyze(broken, broken)
        self.assertFalse(result["ready"])
        self.assertIn("必解点", result["feedback"])
        self.assertNotIn("draft", result)
        self.assertEqual(self.model.call_count, 2)

    async def test_downgrade_cannot_bypass_deep_review(self):
        weak = dict(DRAFT, difficulty="浅", keystones=["f1"])
        result = await self.analyze(weak, weak)
        self.assertIn("指定", result["feedback"])

    async def test_only_one_clarification_and_no_rewrite(self):
        result = await self.analyze({"ready": False, "questions": ["角色 A 还是 B？", "第二问"]})
        self.assertEqual(result["questions"], ["角色 A 还是 B？"])
        self.assertEqual(self.model.call_count, 1)

    async def test_import_keeps_text_and_three_keys_without_review(self):
        self.body = app.DraftPuzzle(surface="开头只有一位演员，幕布上有两个影子。", truth="单人被两盏灯照亮，方向交叉投到幕布。",
                                    target_difficulty="深", preserve_text=True)
        result = await self.analyze(DRAFT)
        self.assertEqual(self.model.call_count, 1)
        self.assertNotIn("trial", result)
        self.assertEqual(result["draft"]["surface"], self.body.surface)
        self.assertEqual(result["draft"]["truth"], self.body.truth)
        self.assertEqual(result["draft"]["keystones"], DRAFT["keystones"])

    def test_bad_review_evidence(self):
        missing = deepcopy(REPORT)
        missing["paths"][0]["steps"].pop()
        repeated = deepcopy(REPORT)
        repeated["paths"][1]["steps"][0]["question"] = REPORT["paths"][0]["steps"][0]["question"]
        for report in (missing, repeated, dict(REPORT, refuted_by="f2"), dict(REPORT, passed=1),
                       dict(REPORT, paths=[REPORT["paths"][0], dict(REPORT["paths"][1], quote="凭空出现")]),
                       dict(REPORT, paths=[REPORT["paths"][0], dict(REPORT["paths"][1], quote="人影")])):
            with self.subTest(report=report), self.assertRaises(draft_review.DraftIssue):
                draft_review.check_trial(dict(DRAFT, per_player=18), report)

    def test_leaks_contradictions_and_shallow_paths(self):
        draft = dict(DRAFT, per_player=18)
        for changes in ({"title": "右影"}, {"openers": ["交叉投影"]}, {"reject": DRAFT["accepted"]},
                        {"keystones": ["f1"]}, {"surface": [*DRAFT["surface"], DRAFT["facts"][0]["text"]]}):
            with self.subTest(changes=changes), self.assertRaises(draft_review.DraftIssue):
                draft_review.check_draft(dict(draft, **changes))
        merged = {"quote": "两个人影", "steps": sum([path["steps"] for path in REPORT["paths"]], [])}
        with self.assertRaises(draft_review.DraftIssue):
            draft_review.check_trial(draft, dict(REPORT, paths=[merged]))

    async def test_builtin_editor_accepts_third_key_only_for_deep(self):
        puzzle = {"id": "test", "source": "builtin", "owner_id": None, "per_player": 18, "status": "active", **DRAFT}
        body = app.CustomPuzzle(**dict(DRAFT, surface="\n".join(DRAFT["surface"])))
        self.enterContext(patch.object(store, "get_puzzle", return_value=puzzle))
        self.enterContext(patch.object(store, "update_puzzle", return_value=puzzle))
        self.enterContext(patch.object(store, "record_puzzle_reveals"))
        self.enterContext(patch.object(app, "_builtin_puzzles_changed"))
        req = SimpleNamespace(headers={})
        self.assertTrue((await app.api_update_puzzle("test", body, req))["ok"])
        body.difficulty = "中"
        with self.assertRaises(HTTPException) as issue:
            await app.api_update_puzzle("test", body, req)
        self.assertEqual(issue.exception.status_code, 400)
