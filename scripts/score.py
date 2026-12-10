"""Score baseline, draft, final, and robustness predictions against final annotations."""

import argparse
from dataclasses import dataclass, field
import json
from pathlib import Path
import sys

from jsonschema.exceptions import ValidationError

# Also support invoking this file directly from the repository root.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.validate import read_inputs
from src.validation import validate_evidence_ids, validate_prediction, validate_record


@dataclass
class Predictions:
    valid: dict = field(default_factory=dict)
    invalid: set = field(default_factory=set)
    technical_failures: set = field(default_factory=set)
    unidentified_rows: int = 0
    error_log_rows: int = 0


def read_jsonl(path):
    with path.open(encoding="utf-8-sig") as file:
        for index, line in enumerate(file, 1):
            if line.strip():
                try:
                    yield index, json.loads(line), None
                except ValueError as exc:
                    yield index, None, exc


def instance_id(record):
    value = record.get("instance_id") if isinstance(record, dict) else None
    return value if isinstance(value, str) and value else None


def read_gold(path, evidence):
    records = {}
    for line, record, error in read_jsonl(path):
        try:
            if error:
                raise error
            validate_record("student_annotation", record)
            if record["method"] != "final":
                raise ValueError("Gold annotation must have method=final")
            key = record["instance_id"]
            if key in records:
                raise ValueError(f"Duplicate gold instance_id: {key}")
            if key not in evidence:
                raise ValueError(f"Unknown gold instance_id: {key}")
            validate_evidence_ids(record["supporting_eids"], evidence[key])
        except (ValueError, ValidationError) as exc:
            raise ValueError(f"{path}:{line}: {exc}") from exc
        records[key] = record
    if not records:
        raise ValueError(f"{path}: no gold annotations")
    return records


def read_predictions(path, errors=None):
    run = Predictions()
    for _, record, error in read_jsonl(path):
        key = instance_id(record)
        if error or key is None:
            run.unidentified_rows += 1
            continue
        if key in run.valid or key in run.invalid:
            run.valid.pop(key, None)
            run.invalid.add(key)
            continue
        try:
            validate_prediction(record)
        except ValidationError:
            run.invalid.add(key)
        else:
            run.valid[key] = record
    if errors is not None:
        for line, record, error in read_jsonl(errors):
            if error or not isinstance(record, dict):
                raise ValueError(f"{errors}:{line}: expected a JSON object in error log")
            run.error_log_rows += 1
            key = instance_id(record)
            if key is not None:
                run.technical_failures.add(key)
    return run


def ratio(numerator, denominator):
    return {"numerator": numerator, "denominator": denominator,
            "value": numerator / denominator if denominator else None}


def score(gold, run):
    # Missing and failed examples add no predictions, but their gold links remain in recall.
    gold_ids = set(gold)
    available = gold_ids & run.valid.keys()
    failed = (gold_ids & (run.invalid | run.technical_failures)) - available
    missing = gold_ids - available - failed
    correct_verdicts = matched_links = predicted_links = gold_links = 0
    for key, annotation in gold.items():
        expected = set(annotation["supporting_eids"])
        gold_links += len(expected)
        if key in available:
            prediction = run.valid[key]
            correct_verdicts += prediction["verdict"] == annotation["verdict"]
            links = set(prediction["predicted_eids"])
            predicted_links += len(links)
            matched_links += len(links & expected)

    return {
        "expected_examples": len(gold_ids),
        "successful_examples": len(available),
        "missing_examples": len(missing),
        "missing_ids": sorted(missing),
        "failed_examples": len(failed),
        "failed_ids": sorted(failed),
        "invalid_prediction_rows_without_id": run.unidentified_rows,
        "error_log_rows": run.error_log_rows,
        "unexpected_ids": sorted((run.valid.keys() | run.invalid | run.technical_failures) - gold_ids),
        "evidence_precision": ratio(matched_links, predicted_links),
        "evidence_recall": ratio(matched_links, gold_links),
        "verdict_accuracy": ratio(correct_verdicts, len(available)),
        "end_to_end_verdict_accuracy": ratio(correct_verdicts, len(gold_ids)),
    }


def compare_self_check(gold, before, after):
    shared = gold.keys() & before.valid.keys() & after.valid.keys()
    paired_gold = {key: gold[key] for key in sorted(shared)}
    verdict_fixes, verdict_regressions, evidence_changes = [], [], []
    for key, annotation in paired_gold.items():
        draft, final = before.valid[key], after.valid[key]
        target = annotation["verdict"]
        if draft["verdict"] != target and final["verdict"] == target:
            verdict_fixes.append(key)
        elif draft["verdict"] == target and final["verdict"] != target:
            verdict_regressions.append(key)
        expected = set(annotation["supporting_eids"])
        old_links, new_links = set(draft["predicted_eids"]), set(final["predicted_eids"])
        if old_links != new_links:
            evidence_changes.append({
                "instance_id": key,
                "recovered_eids": sorted((new_links - old_links) & expected),
                "newly_missing_eids": sorted((old_links - new_links) & expected),
                "removed_spurious_eids": sorted((old_links - new_links) - expected),
                "added_spurious_eids": sorted((new_links - old_links) - expected),
            })
    return {
        "paired_examples": len(shared),
        "unpaired_ids": sorted(gold.keys() - shared),
        "before": score(paired_gold, Predictions({key: before.valid[key] for key in paired_gold})),
        "after": score(paired_gold, Predictions({key: after.valid[key] for key in paired_gold})),
        "verdict_fixes": verdict_fixes,
        "verdict_regressions": verdict_regressions,
        "evidence_changes": evidence_changes,
    }


def read_manifest(path, gold):
    seen = set()
    for line, record, error in read_jsonl(path):
        if error or not isinstance(record, dict):
            raise ValueError(f"{path}:{line}: expected a JSON object in manifest")
        original, variant, transformation = (
            record.get(key) for key in ("source_instance_id", "variant_instance_id", "transformation")
        )
        if not all(isinstance(value, str) and value for value in (original, variant, transformation)):
            raise ValueError(f"{path}:{line}: source, variant, and transformation are required")
        if original not in gold or variant in gold or variant in seen:
            raise ValueError(f"{path}:{line}: source must be in gold and variant must be unique and distinct")
        seen.add(variant)
        yield original, variant, transformation


def robustness_metrics(entries, gold, originals, variants):
    paired = same_verdict = same_evidence = correct_original = correct_variant = 0
    missing_variants = []
    for original, variant, _ in entries:
        base, changed = originals.valid.get(original), variants.valid.get(variant)
        if base is None or changed is None:
            missing_variants.append(variant)
            continue
        paired += 1
        same_verdict += base["verdict"] == changed["verdict"]
        same_evidence += set(base["predicted_eids"]) == set(changed["predicted_eids"])
        target = gold[original]["verdict"]
        correct_original += base["verdict"] == target
        correct_variant += changed["verdict"] == target
    return {
        "expected_pairs": len(entries),
        "evaluated_pairs": paired,
        "unpaired_variant_ids": sorted(missing_variants),
        "verdict_agreement": ratio(same_verdict, paired),
        "evidence_set_agreement": ratio(same_evidence, paired),
        "original_verdict_accuracy": ratio(correct_original, paired),
        "variant_verdict_accuracy": ratio(correct_variant, paired),
    }


def robustness(manifest, gold, originals, variants):
    entries = list(read_manifest(manifest, gold))
    by_transformation = {
        transformation: robustness_metrics([entry for entry in entries if entry[2] == transformation],
                                            gold, originals, variants)
        for transformation in sorted({entry[2] for entry in entries})
    }
    return {"overall": robustness_metrics(entries, gold, originals, variants),
            "by_transformation": by_transformation}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gold", type=Path, required=True)
    parser.add_argument("--inputs", type=Path, help="Claim inputs (default: inputs.jsonl next to --gold)")
    parser.add_argument("--pred", "--after", dest="after", type=Path, help="Final agent predictions")
    parser.add_argument("--before", type=Path, help="Predictions before self-check")
    parser.add_argument("--baseline", type=Path, help="Ordinary LLM predictions")
    for option in ("before", "after", "baseline"):
        parser.add_argument(f"--{option}-errors", type=Path, help=f"Technical error JSONL for {option}")
    parser.add_argument("--manifest", type=Path, help="Robustness variant manifest")
    parser.add_argument("--variants", type=Path, help="Robustness variant predictions")
    args = parser.parse_args(argv)
    if not any((args.after, args.before, args.baseline)):
        parser.error("Provide --pred/--after, --before, or --baseline")
    if bool(args.manifest) != bool(args.variants) or (args.manifest and not args.after):
        parser.error("Robustness requires --manifest, --variants, and --after")
    try:
        _, evidence = read_inputs(args.inputs or args.gold.with_name("inputs.jsonl"))
        gold = read_gold(args.gold, evidence)
        results = {}
        runs = {}
        for name in ("baseline", "before", "after"):
            path, errors = getattr(args, name), getattr(args, f"{name}_errors")
            if path:
                runs[name] = read_predictions(path, errors)
                results[name] = score(gold, runs[name])
            elif errors:
                parser.error(f"--{name}-errors requires --{name}")
        if "before" in runs and "after" in runs:
            results["self_check"] = compare_self_check(gold, runs["before"], runs["after"])
        if args.manifest:
            results["robustness"] = robustness(args.manifest, gold, runs["after"],
                                                read_predictions(args.variants))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    print(json.dumps(results, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
