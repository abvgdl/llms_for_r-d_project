"""Evidence retrieval with Okapi BM25 over one complete paper."""

from collections import Counter
import math
import re
import unicodedata

TOKEN = re.compile(r"-?\d+(?:[.,]\d+)?\s*%|-?\d+[.,]\d+(?![\w-]|\.\w)|-\d+\b|[^\W_]+(?:[.\-][^\W_]+)*", re.UNICODE)
NUMBER = re.compile(r"(-?)(\d+)(?:[.,](\d+))?(%)?\Z")
DASHES = str.maketrans({"‐": "-", "‑": "-", "–": "-", "−": "-"})


def _tokens(text):
    text = unicodedata.normalize("NFKC", text).casefold().translate(DASHES)
    for match in TOKEN.finditer(text):
        token = re.sub(r"\s+(?=%$)", "", match[0])
        number = NUMBER.fullmatch(token)
        if number:
            sign, integer, fractional, suffix = number.groups()
            fraction = (fractional or "").rstrip("0")
            whole = integer.lstrip("0") or "0"
            yield sign + whole + (f".{fraction}" if fraction else "") + (suffix or "")
            continue
        yield token
        # Keep the full model/dataset token and also match hyphen vs. space variants.
        if "-" in token:
            yield from token.split("-")


def retrieve(claim, paper, k=5):
    """Return up to k positive-scoring candidates, breaking ties by paper order."""
    if type(k) is not int or k < 0:
        raise ValueError("k must be a non-negative integer")
    if isinstance(claim, dict):
        claim = claim.get("text")
    if not isinstance(claim, str):
        raise TypeError("claim must be text or an object with a text field")

    query = tuple(dict.fromkeys(_tokens(claim)))
    blocks = paper["blocks"]
    if not k or not query or not blocks:
        return []

    documents = [Counter(_tokens(block["text"])) for block in blocks]
    lengths = [sum(counts.values()) for counts in documents]
    count = len(documents)
    mean_length = sum(lengths) / count
    if not mean_length:
        return []
    document_frequency = Counter(token for document in documents for token in document)
    idf = {
        token: math.log1p((count - document_frequency[token] + 0.5)
                          / (document_frequency[token] + 0.5))
        for token in query if token in document_frequency
    }

    k1, b = 1.2, 0.75
    scores = []
    for index, (document, length) in enumerate(zip(documents, lengths)):
        normalization = k1 * (1 - b + b * length / mean_length)
        score = sum(
            weight * (k1 + 1) * document[token] / (document[token] + normalization)
            for token, weight in idf.items() if token in document
        )
        if score > 0:
            scores.append((score, index))

    keys = ("bid", "text", "page", "section", "kind", "label")
    return [
        {**{key: blocks[index][key] for key in keys if key in blocks[index]}, "score": score}
        for score, index in sorted(scores, key=lambda result: (-result[0], result[1]))[:k]
    ]
