"""Load the project paper JSON and resolve original evidence blocks."""

import json
from pathlib import Path
import re

NUMBERED_BID = re.compile(r"b([0-9]+)\Z")


class PaperFormatError(ValueError):
    """The input file exists but does not contain a valid paper."""


def _required_text(record, key, location):
    value = record.get(key)
    if not isinstance(value, str) or not value.strip():
        raise PaperFormatError(f"{location}.{key} must be a non-empty string")
    return value


def _validate(paper):
    if not isinstance(paper, dict):
        raise PaperFormatError("paper must be a JSON object")
    for key in ("paper_id", "title"):
        _required_text(paper, key, "paper")
    blocks = paper.get("blocks")
    if not isinstance(blocks, list) or not blocks:
        raise PaperFormatError("paper.blocks must be a non-empty array")

    seen = set()
    last_page = 0
    last_number = None
    for index, block in enumerate(blocks):
        location = f"blocks[{index}]"
        if not isinstance(block, dict):
            raise PaperFormatError(f"{location} must be an object")
        bid = _required_text(block, "bid", location)
        if bid in seen:
            raise PaperFormatError(f"{location}: duplicate bid {bid!r}")
        seen.add(bid)
        for key in ("kind", "section", "text"):
            _required_text(block, key, location)
        if "label" in block:
            _required_text(block, "label", location)
        page = block.get("page")
        if type(page) is not int or page < 1:
            raise PaperFormatError(f"{location}.page must be a positive integer")
        if page < last_page:
            raise PaperFormatError(f"{location}: PDF pages must be in ascending order")
        last_page = page
        numbered = NUMBERED_BID.fullmatch(bid)
        if numbered:
            number = int(numbered[1])
            if last_number is not None and number <= last_number:
                raise PaperFormatError(f"{location}: numbered bids must be in ascending order")
            last_number = number


def load_paper(path):
    """Return a paper dictionary. Raise FileNotFoundError or PaperFormatError with the path."""
    path = Path(path)
    try:
        with path.open(encoding="utf-8") as handle:
            paper = json.load(handle)
        _validate(paper)
    except (UnicodeError, json.JSONDecodeError, PaperFormatError) as exc:
        raise PaperFormatError(f"{path}: {exc}") from exc
    return paper


def get_block(paper, bid):
    """Return the original block dictionary for bid, or raise KeyError."""
    for block in paper["blocks"]:
        if block["bid"] == bid:
            return block
    raise KeyError(f"Unknown bid {bid!r} in paper {paper['paper_id']!r}")
