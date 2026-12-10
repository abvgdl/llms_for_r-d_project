"""Orchestrate project components without owning retrieval or verification logic."""

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from jsonschema.exceptions import ValidationError

from .self_check import self_check
from .validation import validate_paper, validate_prediction, validate_record


@dataclass(frozen=True)
class Components:
    load_paper: Callable
    make_client: Callable
    retrieve: Optional[Callable] = None
    verify: Optional[Callable] = None
    baseline: Optional[Callable] = None


class PipelineFailure(Exception):
    def __init__(self, stage, cause):
        super().__init__(str(cause))
        self.stage = stage
        self.error_type = type(cause).__name__


def step(stage, operation, *args):
    try:
        return operation(*args)
    except Exception as exc:
        raise PipelineFailure(stage, exc) from exc


def _load_article(record, root, loader):
    path = (root / record["article_path"]).resolve()
    paper = loader(path)
    return paper, validate_paper(paper, record["paper_id"])


def _retrieve(claim, paper, blocks, retrieve):
    candidates = []
    seen = set()
    for candidate in retrieve(claim, paper):
        bid = candidate["bid"]
        if bid not in blocks:
            raise ValidationError(f"Retrieval returned unknown bid {bid!r}")
        if bid in seen:
            raise ValidationError(f"Retrieval returned duplicate bid {bid!r}")
        seen.add(bid)
        candidates.append(blocks[bid])
    return candidates


def _prediction(result, instance_id, bids):
    if not isinstance(result, dict):
        raise ValidationError("Model prediction must be a JSON object")
    prediction = dict(result)
    prediction.setdefault("instance_id", instance_id)
    validate_prediction(prediction, instance_id, bids)
    return prediction


def _verify(claim, candidates, client, verify, instance_id):
    return _prediction(verify(claim, candidates, client), instance_id,
                       (block["bid"] for block in candidates))


def _baseline(claim, paper, client, baseline, instance_id, bids):
    result = baseline(claim, paper, client)
    submitted_blocks = getattr(result, "submitted_blocks", None)
    prediction = getattr(result, "prediction", result)
    return _prediction(prediction, instance_id, bids), submitted_blocks


def run_claim(record, method, root: Path, components: Components, client, emit):
    """Execute one valid input and emit each completed intermediate step."""
    step("input", validate_record, "claim_input", record)
    instance_id = record["instance_id"]
    # Source location is provenance for humans, and can disclose where to find the evidence.
    claim = {key: value for key, value in record["claim"].items() if key in {"text", "scope"}}
    paper, blocks = step("load_paper", _load_article, record, root, components.load_paper)
    if method == "baseline":
        prediction, submitted_blocks = step("baseline", _baseline, claim, paper, client,
                                            components.baseline, instance_id, blocks)
        if submitted_blocks is not None:
            emit({"instance_id": instance_id, "stage": "baseline_input",
                  "submitted_blocks": list(submitted_blocks)})
        return prediction
    if method != "agent":
        raise ValueError(f"Unsupported method: {method}")

    candidates = step("retrieve", _retrieve, claim, paper, blocks, components.retrieve)
    emit({"instance_id": instance_id, "stage": "retrieve",
          "candidate_bids": [block["bid"] for block in candidates]})
    draft = step("verify", _verify, claim, candidates, client, components.verify, instance_id)
    emit({"instance_id": instance_id, "stage": "verify", "prediction": draft})
    review = step("self_check", self_check, claim, draft, candidates, client)
    changed_fields = []
    if draft["verdict"] != review.prediction["verdict"]:
        changed_fields.append("verdict")
    if set(draft["predicted_eids"]) != set(review.prediction["predicted_eids"]):
        changed_fields.append("predicted_eids")
    emit({"instance_id": instance_id, "stage": "self_check", "prediction": review.prediction,
          "changed_fields": changed_fields, "reason": review.reason})
    return review.prediction
