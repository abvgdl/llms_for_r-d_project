import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.score import Predictions, compare_self_check, ratio, read_predictions, robustness, score


def gold(verdict, *eids):
    return {"verdict": verdict, "supporting_eids": list(eids)}


def prediction(key, verdict, *eids):
    return {"instance_id": key, "verdict": verdict, "predicted_eids": list(eids),
            "confidence": 0.8, "issue_tags": [], "rationale_short": "Synthetic example"}


class ScoreTest(unittest.TestCase):
    def setUp(self):
        self.gold = {"a": gold("warranted", "b1", "b2"), "b": gold("contradicted", "b3"),
                     "c": gold("insufficient"), "d": gold("warranted", "b4")}
        self.before = Predictions({
            "a": prediction("a", "insufficient", "b1", "extra"),
            "b": prediction("b", "contradicted", "b3"),
            "c": prediction("c", "insufficient"),
        })
        self.after = Predictions({
            "a": prediction("a", "warranted", "b2", "b1"),
            "b": prediction("b", "warranted", "other"),
        }, technical_failures={"c"})

    def test_micro_links_and_missing_runs(self):
        result = score(self.gold, self.after)
        self.assertEqual(result["evidence_precision"], ratio(2, 3))
        self.assertEqual(result["evidence_recall"], ratio(2, 4))
        self.assertEqual(result["verdict_accuracy"], ratio(1, 2))
        self.assertEqual(result["end_to_end_verdict_accuracy"], ratio(1, 4))
        self.assertEqual(result["failed_ids"], ["c"])
        self.assertEqual(result["missing_ids"], ["d"])

    def test_paired_self_check_reports_repairs_and_regressions(self):
        result = compare_self_check(self.gold, self.before, self.after)
        self.assertEqual(result["paired_examples"], 2)
        self.assertEqual(result["unpaired_ids"], ["c", "d"])
        self.assertEqual(result["before"]["verdict_accuracy"], ratio(1, 2))
        self.assertEqual(result["after"]["verdict_accuracy"], ratio(1, 2))
        self.assertEqual(result["verdict_fixes"], ["a"])
        self.assertEqual(result["verdict_regressions"], ["b"])
        first, second = result["evidence_changes"]
        self.assertEqual(first["recovered_eids"], ["b2"])
        self.assertEqual(first["removed_spurious_eids"], ["extra"])
        self.assertEqual(second["newly_missing_eids"], ["b3"])
        self.assertEqual(second["added_spurious_eids"], ["other"])

    def test_invalid_duplicate_and_unidentified_outputs(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "pred.jsonl"
            a = prediction("a", "warranted", "b1")
            path.write_text("\n".join((json.dumps(a), json.dumps(a), "{",
                                       json.dumps(prediction("b", "unknown")))), encoding="utf-8")
            run = read_predictions(path)
        self.assertEqual(run.valid, {})
        self.assertEqual(run.invalid, {"a", "b"})
        self.assertEqual(run.unidentified_rows, 1)

    def test_robustness_uses_paired_variant_accuracy_and_unordered_eids(self):
        variants = Predictions({
            "a_rephrase": prediction("a_rephrase", "warranted", "b1", "b2"),
            "a_format": prediction("a_format", "insufficient"),
        })
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "manifest.jsonl"
            rows = [
                {"source_instance_id": "a", "variant_instance_id": "a_rephrase", "transformation": "claim_paraphrase"},
                {"source_instance_id": "a", "variant_instance_id": "a_format", "transformation": "article_format"},
                {"source_instance_id": "c", "variant_instance_id": "c_format", "transformation": "article_format"},
            ]
            path.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
            result = robustness(path, self.gold, self.after, variants)
        overall = result["overall"]
        self.assertEqual(overall["expected_pairs"], 3)
        self.assertEqual(overall["unpaired_variant_ids"], ["c_format"])
        self.assertEqual(overall["verdict_agreement"], ratio(1, 2))
        self.assertEqual(overall["evidence_set_agreement"], ratio(1, 2))
        self.assertEqual(overall["original_verdict_accuracy"], ratio(2, 2))
        self.assertEqual(overall["variant_verdict_accuracy"], ratio(1, 2))
        self.assertEqual(result["by_transformation"]["article_format"]["variant_verdict_accuracy"], ratio(0, 1))


if __name__ == "__main__":
    unittest.main()
