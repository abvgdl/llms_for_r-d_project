from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
import unittest

from scripts.check_submission import FILES, check_submission
from scripts.score import main as score
from scripts.validate import main as validate

EXAMPLE = Path(__file__).resolve().parents[1] / "data/examples"


class SubmissionChecksTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name)

    def failing_cli(self, command, *args):
        errors = io.StringIO()
        with redirect_stderr(errors), self.assertRaises(SystemExit) as result:
            command(list(map(str, args)))
        self.assertEqual(result.exception.code, 1)
        return errors.getvalue()

    def test_missing_paper_and_unknown_prediction_bid(self):
        missing = self.failing_cli(validate, "--kind", "paper", "--path", self.path / "missing.json")
        self.assertIn("missing.json", missing)
        result = json.loads((EXAMPLE / "agent_raw.jsonl").read_text(encoding="utf-8"))
        result["predicted_eids"] = ["b999"]
        prediction = self.path / "prediction.jsonl"
        prediction.write_text(json.dumps(result), encoding="utf-8")
        error = self.failing_cli(validate, "--kind", "prediction", "--path", prediction,
                                 "--inputs", EXAMPLE / "inputs.jsonl")
        self.assertIn("b999", error)

    def test_submission_requires_complete_jsonl_files(self):
        with self.assertRaises(FileNotFoundError):
            check_submission(self.path)
        for name in ("inputs", "paper_sources", *FILES):
            copyfile(EXAMPLE / f"{name}.jsonl", self.path / f"{name}.jsonl")
        self.assertEqual(check_submission(self.path), 1)
        (self.path / "reviews.jsonl").write_text("", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, r"reviews\.jsonl: no records"):
            check_submission(self.path)

    def test_score_rejects_bad_gold_bid(self):
        original = EXAMPLE / "final_annotations.jsonl"
        gold = self.path / "gold.jsonl"
        row = json.loads(original.read_text(encoding="utf-8"))
        row["supporting_eids"] = ["b999"]
        gold.write_text(json.dumps(row), encoding="utf-8")
        prediction = EXAMPLE / "agent_raw.jsonl"
        error = self.failing_cli(score, "--gold", gold, "--pred", prediction,
                                 "--inputs", EXAMPLE / "inputs.jsonl")
        self.assertIn("b999", error)
        with redirect_stdout(io.StringIO()):
            self.assertEqual(score(["--gold", str(original), "--pred", str(prediction)]), 0)
