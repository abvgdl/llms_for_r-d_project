"""Load the project's JSON paper representation from disk."""

import json
from pathlib import Path


def load_paper(path):
    """Read one UTF-8 JSON article; schema validation is owned by the pipeline."""
    return json.loads(Path(path).read_text(encoding="utf-8"))
