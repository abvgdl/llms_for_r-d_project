"""Check the completeness and cross-references of the submission JSONL files."""

import argparse
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.validate import collect_records, read_inputs, related_records

FILES = {
    "manual": ("annotation", "manual"),
    "llm_raw": ("prediction", None),
    "llm_corrected": ("annotation", "llm_corrected"),
    "agent_raw": ("prediction", None),
    "agent_corrected": ("annotation", "agent_corrected"),
    "reviews": ("review", None),
    "final_annotations": ("annotation", "final"),
}


def validate_source(record):
    if not isinstance(record, dict):
        raise ValueError("Expected a paper source object")
    for field in ("paper_id", "title", "source"):
        if not isinstance(record.get(field), str) or not record[field].strip():
            raise ValueError(f"{field} must be a nonempty string")


def check_submission(directory):
    inputs, evidence = read_inputs(directory / "inputs.jsonl")
    sources_path = directory / "paper_sources.jsonl"
    sources = collect_records(sources_path, "paper_id", validate_source)
    missing_sources = {row["paper_id"] for row in inputs.values()} - sources.keys()
    if missing_sources:
        raise ValueError(f"{sources_path}: missing paper_id(s): {', '.join(sorted(missing_sources))}")
    for name, (kind, method) in FILES.items():
        path = directory / f"{name}.jsonl"
        records = related_records(path, kind, evidence, method)
        missing = inputs.keys() - records.keys()
        if missing:
            raise ValueError(f"{path}: missing instance_id(s): {', '.join(sorted(missing))}")
    return len(inputs)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        count = check_submission(args.data_dir)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    print(f"{args.data_dir}: submission files cover {count} claims")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
