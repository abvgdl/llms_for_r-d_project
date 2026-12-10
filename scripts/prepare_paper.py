"""Prepare the published EMNLP paper from a local PDF using macOS PDFKit."""

import argparse
import hashlib
import json
import re
import subprocess
import tempfile
import unicodedata
from pathlib import Path

PAPER_ID = "2025.emnlp-main.1006"
TITLE = "Flaw or Artifact? Rethinking Prompt Sensitivity in Evaluating LLMs"
URL = f"https://aclanthology.org/{PAPER_ID}.pdf"
SHA256 = "4319e91f1bcb8788207428e410915791e71d29b202f99394dae293cdeda495ed"
SOURCE = {
    "paper_id": PAPER_ID,
    "title": TITLE,
    "authors": ["Andong Hua", "Kenan Tang", "Chenhe Gu", "Jindong Gu", "Eric Wong", "Yao Qin"],
    "year": 2025,
    "source": URL,
    "version": "EMNLP 2025 proceedings, pp. 19889–19899",
    "license": "CC BY 4.0",
}

# Genuine hyphens observed at the end of lines in this PDF.
KEEP_HYPHEN = {
    "a-judge", "as-a", "cherry-picking", "gemma-2", "gpqa-diamond", "hao-ran",
    "instruction-tuned", "llama-2", "llm-as", "log-likelihood", "multi-task", "tian-wei",
}
BREAK = re.compile(r"(\b[\w.]+)-$")
FIRST_WORD = re.compile(r"\w+")

FIGURES = {
    2: (1, 0, 240, "1 Introduction"),
    4: (2, 0, 343, "3 Results and Discussion"),
    10: (3, 1, 303, "B Prompts for LLM-as-a-Judge"),
}

# Page, column (1 = left, 2 = right), vertical region in PDF points,
# first caption line, expected number of rows, and the section citing the table.
TABLES = {
    1: (3, 2, 480, 661, 578, 6, "3.2 Heuristic Evaluation Exaggerates Prompt Sensitivity of LLMs"),
    2: (5, 1, 70, 237, 190, 8, "3.3 Consistency of LLM-as-a-Judge Evaluation Across LLM Judges"),
    3: (5, 2, 108, 313, 215, 7, "4 LLM-as-a-Judge Evaluation Aligns with Human Annotations"),
    4: (11, 1, 70, 275, 178, 7, "D Human Annotation Details"),
    5: (11, 1, 280, 374, 348, 4, "E Additional Results on Older LLMs"),
}

HEADINGS = {
    "3.2 Heuristic Evaluation Exaggerates Prompt": "Sensitivity of LLMs",
    "3.3 Consistency of LLM-as-a-Judge": "Evaluation Across LLM Judges",
    "4 LLM-as-a-Judge Evaluation Aligns": "with Human Annotations",
}
HEADING = re.compile(
    r"^(?:Abstract|Limitations|References|[1-6](?:\.[1-3])? [A-Z].+|[A-E] [A-Z].+)$"
)


def normalize(text):
    return unicodedata.normalize("NFKC", text).replace("\u00ad", "")


def join_lines(lines):
    result = ""
    for line in lines:
        if result.endswith("-") and (left := BREAK.search(result)) and (right := FIRST_WORD.match(line)):
            compound = f"{left[1]}-{right[0]}".casefold()
            if compound not in KEEP_HYPHEN:
                result = result[:-1]
        elif result:
            result += " "
        result += line
    return result


def table_row(number, row):
    if number == 1:
        dataset, heuristic, judge = re.fullmatch(
            r"(.+?)\s+(\d\.\d{4}|[–—-])\s+(\d\.\d{4}(?:\s+\(\d\.\d{4}\))?)", row
        ).groups()
        notes = "Both methods use all seven models."
        if dataset.endswith("*"):
            notes = (
                "Heuristic evaluation uses four open-source models (Llama-3.1, Ministral, "
                "Qwen2, Gemma-2). The LLM-as-a-Judge value outside parentheses uses all "
                "seven models. The value in parentheses uses only the same four open-source models."
            )
        elif dataset.endswith("†"):
            notes = "Both methods use Llama-3.1 and three proprietary models due to context limits."
        elif heuristic == "–":
            notes = "The heuristic is not applicable. LLM-as-a-Judge uses all seven models."
        return (
            f"Average Spearman rank correlation across prompt templates. Dataset: {dataset}. "
            f"Heuristic: {heuristic}. LLM-as-a-Judge: {judge}. {notes}"
        )
    if number == 2:
        judges = ("GPT Judge (GPT-4o-mini)", "Gemini Judge (Gemini 2.0 Flash)")
        if row.startswith("Rank Correlation "):
            *_, gpt, gemini = row.split()
            return (
                f"ARC-Challenge. Average Spearman rank correlation across prompts. "
                f"{judges[0]}: {gpt}. {judges[1]}: {gemini}."
            )
        model, gpt, gemini = re.fullmatch(
            r"(.+?)\s+(\d\.\d{4} ± \d\.\d{4})\s+(\d\.\d{4} ± \d\.\d{4})", row
        ).groups()
        return (
            f"ARC-Challenge. Evaluated model: {model}. Accuracy across prompts (mean ± std). "
            f"{judges[0]}: {gpt}. {judges[1]}: {gemini}."
        )
    dataset, first, second = row.rsplit(maxsplit=2)
    if number == 3:
        return (
            f"Dataset: {dataset}. Human-annotated answer correctness over 12 prompt templates. "
            f"Agreement (Fleiss’ κ): {first}. Perfect agreement: {second} of questions "
            "have identical correctness judgments across all 12 templates."
        )
    if number == 4:
        return (
            f"Dataset: {dataset}. Human–Human (Fleiss’ κ, three annotators): {first}. "
            f"Human–LLM (Cohen’s κ, majority-voted annotations vs. LLM judge): {second}."
        )
    return f"Accuracy across paraphrased prompts. {dataset}. Llama-2: {first}. Mistral: {second}."


def add_table(add, lines, number, section, caption_y, expected_rows):
    label = f"Table {number}"
    caption = join_lines([line["text"] for line in lines if line["y"] >= caption_y])
    rows = [
        line["text"] for line in lines
        if line["y"] < caption_y and re.search(r"\d\.\d{4}", line["text"])
    ]
    if not caption.startswith(label + ":") or len(rows) != expected_rows:
        raise ValueError(f"{label}: unexpected caption or number of data rows")
    for row in rows:
        add("table", f"{label}. {table_row(number, row)}", section, label)
    add("table", caption, section, label)


def reading_lines(lines):
    for line in sorted(lines, key=lambda item: (round(item["y"], 1), item["x"])):
        line["text"] = normalize(line["text"]).strip()
        if line["text"]:
            yield line


def prepare(pages):
    if len(pages) != 11:
        raise ValueError("Expected 11 pages in the EMNLP proceedings version")
    blocks = []
    section = "Front matter"
    for page, layout in enumerate(pages, 1):
        def add(kind, text, current_section, label=None):
            block = {
                "bid": f"b{len(blocks) + 1:03d}", "kind": kind,
                "section": current_section, "page": page, "text": text,
            }
            if label:
                block["label"] = label
            blocks.append(block)

        lines = list(reading_lines(layout["lines"]))
        if not lines:
            raise ValueError(f"Page {page} has no extractable text")
        lines = [line for line in lines if not (
            line["y"] > 760 and line["text"] == str(19888 + page)
        )]
        columns = [
            [line for line in lines if (line["x"] >= layout["width"] / 2) == (column == 2)]
            for column in (1, 2)
        ]
        if page == 1:
            add("text", "\n".join(line["text"] for line in lines if line["y"] < 205), section)
            columns = [[line for line in column if line["y"] >= 205] for column in columns]

        if page in FIGURES:
            number, column, bottom, figure_section = FIGURES[page]
            regions = [columns[column - 1]] if column else columns
            figure = [line for region in regions for line in region if line["y"] < bottom]
            figure.sort(key=lambda line: (round(line["y"], 1), line["x"]))
            start = next(i for i, line in enumerate(figure) if line["text"].startswith(f"Figure {number}:"))
            label = f"Figure {number}"
            add("caption", join_lines([line["text"] for line in figure[start:]]), figure_section, label)
            if start:
                body = figure[:start]
                if number == 1:
                    body.sort(key=lambda line: (line["x"] >= 310, line["y"], line["x"]))
                add("text", "\n".join(line["text"] for line in body), figure_section, label)
            for region in regions:
                region[:] = [line for line in region if line["y"] >= bottom]

        for column, column_lines in enumerate(columns, 1):
            paragraph = []
            last_y = None
            heading_suffix = ""
            emitted_tables = set()
            for line in column_lines:
                y, x, value = line["y"], line["x"], line["text"]
                table = next(
                    ((number, bounds) for number, bounds in TABLES.items()
                     if bounds[0:2] == (page, column) and bounds[2] <= y < bounds[3]),
                    None,
                )
                if table:
                    number, (_, _, top, bottom, caption_y, rows, table_section) = table
                    if number not in emitted_tables:
                        emitted_tables.add(number)
                        if paragraph:
                            add("text", join_lines(paragraph), section)
                            paragraph = []
                        add_table(add, [item for item in column_lines if top <= item["y"] < bottom],
                                  number, table_section, caption_y, rows)
                    last_y = None
                    continue
                if heading_suffix:
                    if value != heading_suffix:
                        raise ValueError(f"Expected heading continuation {heading_suffix!r}")
                    heading_suffix = ""
                    continue
                heading = HEADING.fullmatch(value) and (
                    page < 8 or value.startswith(("B Prompts", "C Heuristic", "D Human", "E Additional"))
                )
                left = (71, 306)[column - 1]
                gap = last_y is not None and y - last_y > 18
                indented = (
                    last_y is not None and y - last_y > 7 and section not in ("References", "A Diverse Prompts")
                    and left + 8 <= x <= left + 15
                )
                numbered_prompt = section == "A Diverse Prompts" and re.match(r"^\d+\.", value)
                if paragraph and (heading or gap or indented or numbered_prompt):
                    add("text", join_lines(paragraph), section)
                    paragraph = []
                if heading:
                    heading_suffix = HEADINGS.get(value, "")
                    section = f"{value} {heading_suffix}".strip()
                    add("text", section, section)
                else:
                    paragraph.append(value)
                last_y = y
            if paragraph:
                add("text", join_lines(paragraph), section)
    return {"paper_id": PAPER_ID, "title": TITLE, "blocks": blocks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--output", type=Path, default=Path(f"data/papers/{PAPER_ID}.json"))
    args = parser.parse_args()
    try:
        if hashlib.sha256(args.pdf.read_bytes()).hexdigest() != SHA256:
            raise ValueError(f"Unexpected PDF checksum. Use {URL}")
        with tempfile.TemporaryDirectory(prefix="sciaudit-swift-") as cache:
            extracted = subprocess.check_output([
                "swift", "-module-cache-path", cache, str(Path(__file__).with_name("pdf_lines.swift")),
                str(args.pdf),
            ])
        article = prepare(json.loads(extracted))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(article, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError, AttributeError, StopIteration, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Paper preparation failed: {exc}\n")


if __name__ == "__main__":
    main()
