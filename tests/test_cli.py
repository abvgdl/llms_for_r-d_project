import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from run import main
from src.agent import Components
from src.baseline import run_baseline
from src.llm_client import LLMClient


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "data/examples"
PREDICTION = json.loads((EXAMPLE / "agent_raw.jsonl").read_text(encoding="utf-8").splitlines()[0])
DRAFT = {**PREDICTION, "verdict": "insufficient"}


def read_rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


class FakeClient:
    def __init__(self):
        self.calls = []
        self.failure = None

    def complete_json(self, *, system_prompt, user_prompt):
        self.calls.append((system_prompt, json.loads(user_prompt)))
        if self.failure:
            raise self.failure
        return {**PREDICTION, "decision_reason": "The original table reports the claimed accuracy"}


class CliTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.out = self.directory / "result.jsonl"
        self.client = FakeClient()
        self.components = Components(
            load_paper=lambda path: json.loads(path.read_text(encoding="utf-8")),
            make_client=lambda: self.client,
            retrieve=lambda claim, paper: paper["blocks"],
            verify=lambda claim, candidates, client: DRAFT,
            baseline=self.baseline,
        )

    def baseline(self, claim, paper, client):
        self.assertNotIn("source_location", claim)
        self.assertTrue(paper["blocks"])
        self.assertIs(client, self.client)
        return PREDICTION

    def invoke(self, method, source=EXAMPLE / "inputs.jsonl"):
        return main(["--method", method, "--input", str(source), "--output", str(self.out),
                     "--log-dir", str(self.directory)], components=self.components, root=ROOT)

    def test_agent_success_and_trace(self):
        self.assertEqual(self.invoke("agent"), 0)
        self.assertEqual(read_rows(self.out), [PREDICTION])
        self.assertEqual(read_rows(self.directory / "agent-result.before.jsonl"), [DRAFT])
        events = read_rows(self.directory / "agent-result.trace.jsonl")
        self.assertEqual([event["stage"] for event in events], ["retrieve", "verify", "self_check"])
        self.assertEqual(events[-1]["changed_fields"], ["verdict"])
        self.assertEqual(len(self.client.calls), 1)
        self.assertNotIn("source_location", self.client.calls[0][1]["claim"])

    def test_baseline_success(self):
        self.assertEqual(self.invoke("baseline"), 0)
        self.assertEqual(read_rows(self.out), [PREDICTION])
        self.assertFalse(self.client.calls)

    def test_baseline_logs_full_input_separately_from_prediction(self):
        class BaselineClient:
            def __init__(self):
                self.calls = []

            def complete_json(inner, *, system_prompt, user_prompt):
                inner.calls.append((system_prompt, json.loads(user_prompt)))
                return {key: value for key, value in PREDICTION.items() if key != "instance_id"}

        client = BaselineClient()
        self.components = Components(
            load_paper=lambda path: json.loads(path.read_text(encoding="utf-8")),
            make_client=lambda: client,
            baseline=run_baseline,
        )
        self.assertEqual(self.invoke("baseline"), 0)
        self.assertEqual(len(client.calls), 1)
        event, = read_rows(self.directory / "baseline-result.trace.jsonl")
        self.assertEqual(event["stage"], "baseline_input")
        self.assertEqual(event["submitted_blocks"], client.calls[0][1]["paper"]["blocks"])
        prediction, = read_rows(self.out)
        self.assertNotIn("submitted_blocks", prediction)


    def test_default_components_on_reordered_paper(self):
        row = read_rows(EXAMPLE / "robustness_inputs.example.jsonl")[0]
        body = {key: value for key, value in PREDICTION.items() if key != "instance_id"}
        requests = []

        def transport(request, timeout):
            payload = json.loads(json.loads(request.data)["messages"][1]["content"])
            requests.append(payload)
            response = dict(body)
            if "draft" in payload:
                response["decision_reason"] = "The table confirms the accuracy."
            return json.dumps({"choices": [{"message": {"content": json.dumps(response)}}]}).encode()

        client = LLMClient(api_key="test", transport=transport)
        source = self.directory / "reordered.jsonl"
        source.write_text(json.dumps(row) + "\n", encoding="utf-8")
        with patch("src.llm_client.create_client", return_value=client), patch.dict("os.environ", {}, clear=True):
            for method in ("agent", "baseline"):
                self.assertEqual(main(["--method", method, "--input", str(source),
                                       "--output", str(self.out), "--log-dir", str(self.directory)],
                                      root=ROOT), 0)
                result, = read_rows(self.out)
                self.assertEqual(result["instance_id"], row["instance_id"])
                self.assertEqual(result["predicted_eids"], body["predicted_eids"])
        verify, review, baseline = requests
        self.assertIn("b003", [block["bid"] for block in verify["ranked_article_blocks"]])
        self.assertEqual(review["article_blocks"], verify["ranked_article_blocks"])
        self.assertEqual([block["bid"] for block in baseline["paper"]["blocks"]],
                         ["b006", "b005", "b004", "b003", "b002", "b001"])
        self.assertTrue(all("source_location" not in request["claim"] for request in requests))

    def test_self_check_api_failure_preserves_draft_without_prediction(self):
        self.client.failure = TimeoutError("provider timeout")
        self.assertEqual(self.invoke("agent"), 1)
        self.assertEqual(read_rows(self.out), [])
        self.assertEqual(read_rows(self.directory / "agent-result.before.jsonl"), [DRAFT])
        error, = read_rows(self.directory / "agent-result.errors.jsonl")
        self.assertEqual((error["instance_id"], error["stage"], error["error_type"]),
                         ("demo_01", "self_check", "TimeoutError"))

    def test_empty_inputs_fail_with_diagnostic(self):
        source = self.directory / "empty.jsonl"
        source.write_text("\n  \n", encoding="utf-8")
        self.assertEqual(self.invoke("agent", source), 1)
        self.assertEqual(read_rows(self.out), [])
        error, = read_rows(self.directory / "agent-result.errors.jsonl")
        self.assertEqual(error["stage"], "input")
        self.assertIn("no input records", error["reason"])

    def test_read_error_and_duplicate_inputs(self):
        row, = read_rows(EXAMPLE / "inputs.jsonl")
        broken = {**row, "instance_id": "missing", "article_path": "data/examples/missing.json"}
        source = self.directory / "input.jsonl"
        source.write_text("\n".join(map(json.dumps, (row, broken, row))), encoding="utf-8")
        self.assertEqual(self.invoke("agent", source), 1)
        self.assertEqual(read_rows(self.out), [])
        errors = read_rows(self.directory / "agent-result.errors.jsonl")
        self.assertEqual([error["stage"] for error in errors], ["input", "load_paper", "input"])


if __name__ == "__main__":
    unittest.main()
