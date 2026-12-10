import json
import unittest

from src.verification import verify


class FakeClient:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def complete_json(self, *, system_prompt, user_prompt):
        self.calls.append((system_prompt, json.loads(user_prompt)))
        return self.response


class VerificationTest(unittest.TestCase):
    def test_neighboring_table_value_for_another_model_and_metric(self):
        claim = {"text": "Model Alpha achieved 92 F1 on Dataset Q."}
        candidates = [
            {"bid": "table-row-a", "kind": "table", "text": "Dataset Q | Model Alpha | Accuracy | 72"},
            {"bid": "table-row-b", "kind": "table", "text": "Dataset Q | Model Beta | F1 | 92"},
        ]
        answer = {"verdict": "contradicted", "predicted_eids": ["table-row-a", "table-row-b"],
                  "rationale_short": "92 is Model Beta's F1; Alpha's accuracy is 72.",
                  "confidence": 0.96, "issue_tags": ["comparison_not_supported"]}
        client = FakeClient(answer)

        result = verify(claim, candidates, client)

        self.assertEqual(result, answer)
        self.assertEqual(len(client.calls), 1)
        prompt, payload = client.calls[0]
        self.assertIn("neighboring table row does not support a different model or metric", prompt)
        self.assertEqual(payload["ranked_article_blocks"], candidates)
        self.assertEqual(payload["claim"], claim)


if __name__ == "__main__":
    unittest.main()
