import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from run import main
from src.agent import Components
from src.baseline import run_baseline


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

    def test_self_check_api_failure_preserves_draft_without_prediction(self):
        self.client.failure = TimeoutError("provider timeout")
        self.assertEqual(self.invoke("agent"), 1)
        self.assertEqual(read_rows(self.out), [])
        self.assertEqual(read_rows(self.directory / "agent-result.before.jsonl"), [DRAFT])
        error, = read_rows(self.directory / "agent-result.errors.jsonl")
        self.assertEqual((error["instance_id"], error["stage"], error["error_type"]),
                         ("demo_01", "self_check", "TimeoutError"))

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
