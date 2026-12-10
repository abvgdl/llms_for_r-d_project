"""Validate records against the course schemas and their article context."""

import json
import math
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

SCHEMAS = Path(__file__).resolve().parents[1] / "schemas"


@lru_cache(maxsize=None)
def validator(schema_name):
    schema = json.loads((SCHEMAS / f"{schema_name}.schema.json").read_text(encoding="utf-8"))
    return Draft202012Validator(schema)


def validate_record(schema_name, record):
    validator(schema_name).validate(record)


def validate_paper(paper, paper_id=None):
    validate_record("paper", paper)
    if paper_id is not None and paper["paper_id"] != paper_id:
        raise ValidationError(f"Expected paper_id {paper_id!r}, got {paper['paper_id']!r}")
    blocks = {block["bid"]: block for block in paper["blocks"]}
    if len(blocks) != len(paper["blocks"]):
        raise ValidationError("Article contains duplicate bid values")
    return blocks


def validate_evidence_ids(eids, bids):
    unknown = set(eids).difference(bids)
    if unknown:
        raise ValidationError(f"Unknown or unavailable evidence bid(s): {', '.join(sorted(unknown))}")


def validate_prediction(prediction, instance_id=None, bids=None):
    validate_record("prediction", prediction)
    if not math.isfinite(prediction["confidence"]):
        raise ValidationError("confidence must be finite")
    if instance_id is not None and prediction["instance_id"] != instance_id:
        raise ValidationError(f"Prediction instance_id must equal {instance_id!r}")
    if bids is not None:
        validate_evidence_ids(prediction["predicted_eids"], bids)
