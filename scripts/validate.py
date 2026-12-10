"""Validate article JSON and related JSONL records against the course schemas."""

import argparse
import json
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jsonschema.exceptions import ValidationError

from src.paper_loader import load_paper
from src.validation import validate_evidence_ids, validate_prediction, validate_record

ROOT = Path(__file__).resolve().parents[1]


def collect_records(path, key, validate):
    """Read a nonempty JSONL file into a dictionary with unique keys."""
    records = {}
    with path.open(encoding="utf-8-sig") as handle:
        for number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
                validate(record)
                identifier = record[key]
                if identifier in records:
                    raise ValueError(f"Duplicate {key} {identifier!r}")
                records[identifier] = record
            except (ValueError, ValidationError) as exc:
                reason = exc.message if isinstance(exc, ValidationError) else str(exc)
                raise ValueError(f"{path}:{number}: {reason}") from exc
    if not records:
        raise ValueError(f"{path}: no records")
    return records


def read_inputs(path, root=ROOT):
    """Return the input records and article block IDs indexed by instance_id."""
    papers = {}
    evidence = {}

    def validate(record):
        validate_record("claim_input", record)
        article_path = (root / record["article_path"]).resolve()
        if article_path not in papers:
            try:
                paper = load_paper(article_path)
            except OSError as exc:
                raise ValueError(str(exc)) from exc
            papers[article_path] = paper["paper_id"], {block["bid"] for block in paper["blocks"]}
        paper_id, bids = papers[article_path]
        if record["paper_id"] != paper_id:
            raise ValueError(f"Expected paper_id {record['paper_id']!r}, got {paper_id!r} in {article_path}")
        evidence[record["instance_id"]] = bids

    return collect_records(path, "instance_id", validate), evidence


def related_records(path, kind, evidence, method=None):
    def validate(record):
        schema = "student_annotation" if kind == "annotation" else kind
        if kind == "prediction":
            validate_prediction(record)
        else:
            validate_record(schema, record)
        identifier = record["instance_id"]
        if identifier not in evidence:
            raise ValueError(f"Unknown instance_id {identifier!r}")
        bids = evidence[identifier]
        if kind == "prediction":
            validate_evidence_ids(record["predicted_eids"], bids)
        elif kind == "annotation":
            if method is not None and record["method"] != method:
                raise ValueError(f"Expected method {method!r}, got {record['method']!r}")
            validate_evidence_ids(record["supporting_eids"], bids)
        else:
            validate_evidence_ids(record.get("suggested_eids", ()), bids)

    return collect_records(path, "instance_id", validate)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kind", choices=("paper", "input", "prediction", "annotation", "review"), required=True)
    parser.add_argument("--path", type=Path, required=True)
    parser.add_argument("--inputs", type=Path, help="Input JSONL with article paths for evidence validation")
    args = parser.parse_args(argv)
    if args.kind not in ("paper", "input") and args.inputs is None:
        parser.error("--inputs is required for predictions, annotations, and reviews")
    try:
        if args.kind == "paper":
            count = len(load_paper(args.path)["blocks"])
        elif args.kind == "input":
            inputs, _ = read_inputs(args.path)
            count = len(inputs)
        else:
            _, evidence = read_inputs(args.inputs)
            count = len(related_records(args.path, args.kind, evidence))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    print(f"{args.path}: {count} valid {'blocks' if args.kind == 'paper' else 'records'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
