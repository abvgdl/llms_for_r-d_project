import json
import os
import unittest
from unittest.mock import patch

from src.baseline import run_baseline


class FakeClient:
    def __init__(self):
        self.calls = []

    def complete_json(self, *, system_prompt, user_prompt):
        self.calls.append((system_prompt, json.loads(user_prompt)))
        return {"verdict": "warranted", "predicted_eids": ["b1"],
                "rationale_short": "The full paper reports this value.",
                "confidence": 0.9, "issue_tags": []}


class BaselineTest(unittest.TestCase):
    def test_one_call_and_records_full_submitted_blocks_separately(self):
        paper = {"paper_id": "P1", "title": "Example", "blocks": [
            {"bid": "b1", "kind": "table", "text": "Method A accuracy = 80%"},
            {"bid": "b2", "kind": "text", "text": "No other datasets were tested."},
        ]}
        claim = {"text": "Method A accuracy was 80%."}
        client = FakeClient()

        with patch.dict(os.environ):
            os.environ.pop("LLM_MAX_INPUT_CHARS", None)
            result = run_baseline(claim, paper, client)

        self.assertEqual(len(client.calls), 1)
        self.assertEqual(client.calls[0][1], {"claim": claim, "paper": paper})
        self.assertEqual(result.submitted_blocks, tuple(paper["blocks"]))
        self.assertEqual(result.prediction["verdict"], "warranted")

    def test_configured_budget_uses_whole_blocks_in_original_order(self):
        paper = {"paper_id": "P1", "title": "Example", "blocks": [
            {"bid": "b1", "kind": "text", "text": "A"},
            {"bid": "b2", "kind": "text", "text": "B"},
        ]}
        claim = {"text": "Claim"}
        # This budget accommodates the claim and first block, but not both blocks.
        first_only = {"claim": claim, "paper": {"paper_id": "P1", "title": "Example",
                                                    "blocks": [paper["blocks"][0]]}}
        budget = len(json.dumps(first_only, ensure_ascii=False))
        client = FakeClient()
        with patch.dict(os.environ, {"LLM_MAX_INPUT_CHARS": str(budget)}):
            result = run_baseline(claim, paper, client)
        self.assertEqual([block["bid"] for block in result.submitted_blocks], ["b1"])
        self.assertEqual(len(client.calls), 1)


if __name__ == "__main__":
    unittest.main()
