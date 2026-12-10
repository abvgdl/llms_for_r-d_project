"""Run a SciAudit baseline or agent over JSON Lines inputs."""

import argparse
from collections import Counter
from contextlib import ExitStack
import importlib
import json
from pathlib import Path
import sys

from jsonschema.exceptions import ValidationError

from src.agent import Components, PipelineFailure, run_claim, step
from src.validation import validate_record


ROOT = Path(__file__).resolve().parent


def _components(method, override):
    if override:
        module = importlib.import_module(override)
        if method == "baseline":
            return Components(module.load_paper, module.create_client, baseline=module.baseline)
        return Components(module.load_paper, module.create_client, module.retrieve, module.verify)
    from src.llm_client import create_client
    from src.paper_loader import load_paper

    if method == "baseline":
        from src.baseline import run_baseline
        return Components(load_paper, create_client, baseline=run_baseline)
    from src.retrieval import retrieve
    from src.verification import verify
    return Components(load_paper, create_client, retrieve, verify)


def _input_rows(path):
    with path.open(encoding="utf-8-sig") as handle:
        for line_number, line in enumerate(handle, 1):
            if line.strip():
                try:
                    record = json.loads(line)
                except ValueError as exc:
                    yield line_number, None, PipelineFailure("input", exc)
                else:
                    yield line_number, record, None


def _instance_id(record):
    value = record.get("instance_id") if isinstance(record, dict) else None
    return value if isinstance(value, str) and value else None


def _write(handle, record):
    handle.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")


def _batch(args, components, root, output, traces, errors, before):
    try:
        rows = step("input", list, _input_rows(args.input))
        if not rows:
            raise PipelineFailure("input", ValueError(f"{args.input}: no input records"))
    except PipelineFailure as exc:
        _write(errors, {"instance_id": None, "stage": exc.stage,
                        "error_type": exc.error_type, "reason": str(exc)})
        return 0, 1
    counts = Counter(_instance_id(record) for _, record, _ in rows)
    configuration_error = None
    client = None
    try:
        if components is None:
            components = step("components", _components, args.method, args.components)
        client = step("client", components.make_client)
    except PipelineFailure as exc:
        configuration_error = exc

    def emit(event):
        _write(traces, event)
        if event["stage"] == "verify":
            _write(before, event["prediction"])

    succeeded = failed = 0
    for line_number, record, parse_error in rows:
        instance_id = _instance_id(record)
        try:
            if parse_error:
                raise parse_error
            step("input", validate_record, "claim_input", record)
            if counts[instance_id] > 1:
                raise PipelineFailure("input", ValidationError(f"Duplicate instance_id {instance_id!r}"))
            if configuration_error:
                raise configuration_error
            prediction = run_claim(record, args.method, root, components, client, emit)
            _write(output, prediction)
            succeeded += 1
        except PipelineFailure as exc:
            _write(errors, {"instance_id": instance_id, "line": line_number, "stage": exc.stage,
                            "error_type": exc.error_type, "reason": str(exc)})
            failed += 1
    return succeeded, failed


def main(argv=None, *, components=None, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--method", choices=("agent", "baseline"), required=True)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--log-dir", type=Path, default=Path("logs"))
    parser.add_argument("--components", metavar="MODULE", help="Optional Python module exporting the component API")
    args = parser.parse_args(argv)
    prefix = f"{args.method}-{args.output.stem}"
    trace_path = args.log_dir / f"{prefix}.trace.jsonl"
    error_path = args.log_dir / f"{prefix}.errors.jsonl"
    before_path = args.log_dir / f"{prefix}.before.jsonl"
    output_paths = [args.output, error_path]
    output_paths.append(trace_path)
    if args.method == "agent":
        output_paths.append(before_path)
    resolved = {path.resolve() for path in output_paths}
    if len(resolved) != len(output_paths) or args.input.resolve() in resolved:
        parser.error("Input, output, and log files must be distinct")
    try:
        for path in output_paths:
            path.parent.mkdir(parents=True, exist_ok=True)
        with ExitStack() as stack:
            handles = {path: stack.enter_context(path.open("w", encoding="utf-8", newline="\n"))
                       for path in output_paths}
            succeeded, failed = _batch(args, components, root, handles[args.output],
                                       handles.get(trace_path), handles[error_path], handles.get(before_path))
    except OSError as exc:
        print(f"File error: {exc}", file=sys.stderr)
        return 1
    print(f"{succeeded} successful, {failed} failed. Technical errors: {error_path}", file=sys.stderr)
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
