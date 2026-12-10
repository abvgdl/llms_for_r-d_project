"""Load the project paper JSON and resolve original evidence blocks."""

import json
from pathlib import Path

from jsonschema.exceptions import ValidationError

from .validation import validate_paper


class PaperFormatError(ValueError):
    """The file exists but does not contain a valid paper."""


def load_paper(path):
    """Validate a paper and return its blocks in the order stored in the JSON."""
    path = Path(path)
    try:
        with path.open(encoding="utf-8") as handle:
            paper = json.load(handle)
        validate_paper(paper)
    except (UnicodeError, json.JSONDecodeError, ValidationError) as exc:
        reason = exc.message if isinstance(exc, ValidationError) else str(exc)
        raise PaperFormatError(f"{path}: {reason}") from exc
    return paper


def get_block(paper, bid):
    """Return the original block dictionary for bid, or raise KeyError."""
    for block in paper["blocks"]:
        if block["bid"] == bid:
            return block
    raise KeyError(f"Unknown bid {bid!r} in paper {paper['paper_id']!r}")
