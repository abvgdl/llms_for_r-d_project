import json
import unittest

from jsonschema.exceptions import ValidationError

from src.self_check import self_check
from src.validation import validate_prediction

CLAIM = {"text": "Method Z scores 82% accuracy"}
BLOCK = {"bid": "b002", "kind": "table", "text": "Method Z: 82% accuracy"}
DRAFT = {
    "instance_id": "demo_01",
    "verdict": "warranted",
    "confidence": 0.9,
    "predicted_eids": ["b002"],
    "issue_tags": [],
    "rationale_short": "82% in the table",
}


class FakeClient:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def complete_json(self, *, system_prompt, user_prompt):
        self.calls.append((system_prompt, json.loads(user_prompt)))
        return self.response


class SelfCheckTest(unittest.TestCase):
    def review(self, draft, **updates):
        client = FakeClient({**DRAFT, "decision_reason": "Checked original metric", **updates})
        result = self_check(CLAIM, draft, [BLOCK], client)
        self.assertEqual(len(client.calls), 1)
        self.assertEqual(client.calls[0][1]["article_blocks"], [BLOCK])
        self.assertEqual(client.calls[0][1]["draft"], draft)
        return result

    def test_confirms_correct_draft(self):
        result = self.review(DRAFT)
        self.assertEqual(result.prediction, DRAFT)
        self.assertEqual(result.reason, "Checked original metric")

    def test_corrects_verdict_and_evidence(self):
        result = self.review({**DRAFT, "verdict": "contradicted", "predicted_eids": []})
        self.assertEqual(result.prediction, DRAFT)

    def test_rejects_unknown_bid(self):
        with self.assertRaisesRegex(ValidationError, "b999"):
            self.review(DRAFT, predicted_eids=["b999"])

    def test_rejects_wrong_instance_bad_schema_and_nan(self):
        for updates in ({"instance_id": "other"}, {"verdict": "error"}, {"confidence": float("nan")}):
            with self.subTest(updates=updates), self.assertRaises(ValidationError):
                validate_prediction({**DRAFT, **updates}, "demo_01", {"b002"})


if __name__ == "__main__":
    unittest.main()
