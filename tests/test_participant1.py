import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from src.paper_loader import PaperFormatError, get_block, load_paper
from src.retrieval import _tokens, retrieve

ARTICLE = Path(__file__).resolve().parents[1] / "data/papers/2025.emnlp-main.1006.json"
DEV = {
    "paper_id": "SYNTH_P01",
    "title": "Synthetic retrieval checks",
    "blocks": [
        {
            "bid": f"b{index:03d}", "kind": kind, "section": section, "page": page, "text": text,
        }
        for index, kind, section, page, text in [
            (1, "text", "Methods", 1, "We calibrate uncertainty via isotonic regression."),
            (2, "table", "Results", 2, "Cedar-Q accuracy: 86.20%; Birch-2 accuracy: 86.21%."),
            (3, "table", "Results", 2, "Cedar-Q precision: 86.21%; Birch-2 precision: 86.20%."),
            (4, "caption", "Results", 2, "Figure 1: reliability diagrams across sites."),
        ]
    ],
}


class PaperLoaderTest(unittest.TestCase):
    def test_load_and_lookup(self):
        paper = load_paper(ARTICLE)
        self.assertEqual(get_block(paper, "b042")["label"], "Table 1")
        with self.assertRaisesRegex(KeyError, "unknown"):
            get_block(paper, "unknown")

    def test_invalid_paper(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "paper.json"
            with self.assertRaises(FileNotFoundError):
                load_paper(path)
            path.write_text("{", encoding="utf-8")
            with self.assertRaisesRegex(PaperFormatError, "paper.json"):
                load_paper(path)
            for changes, error in [
                ({"bid": "b001"}, "duplicate bid"),
                ({"page": True}, "not valid"),
                ({"kind": "invalid"}, "not one of"),
            ]:
                paper = deepcopy(DEV)
                paper["blocks"][1].update(changes)
                path.write_text(json.dumps(paper), encoding="utf-8")
                with self.subTest(changes=changes), self.assertRaisesRegex(PaperFormatError, error):
                    load_paper(path)

    def test_load_preserves_reordered_article(self):
        data = ARTICLE.parents[1] / "examples"
        original = load_paper(data / "SYNTH_P01.json")
        reordered = load_paper(data / "SYNTH_P01_reordered.json")
        self.assertEqual(reordered["blocks"], original["blocks"][::-1])
        self.assertEqual(get_block(reordered, "b003"), get_block(original, "b003"))


class RetrievalTest(unittest.TestCase):
    def test_synthetic_recall_at_one(self):
        queries = [
            ("How do we calibrate uncertainty with isotonic regression?", "b001"),
            ("Cedar‑Q accuracy 86,2 %", "b002"),
            ("Birch-2 precision 86.20%", "b003"),
        ]
        for text, relevant_bid in queries:
            with self.subTest(text=text):
                claim = {"text": text, "source_location": "b004", "evidence": ["b004"]}
                candidates = retrieve(claim, DEV, 1)
                self.assertEqual(candidates, retrieve(text, DEV, 1))
                candidate, = candidates
                self.assertEqual(candidate["bid"], relevant_bid)
                original = get_block(DEV, candidate["bid"])
                self.assertEqual({key: candidate[key] for key in original}, original)
                self.assertGreater(candidate["score"], 0)

    def test_decimal_comma_before_sentence_ending(self):
        self.assertEqual(list(_tokens("accuracy 0,9626.")), list(_tokens("accuracy 0.9626.")))
        self.assertIn("gpt-4.1", list(_tokens("GPT-4.1.")))

    def test_candidate_limit_and_ties(self):
        self.assertEqual(retrieve("reliability diagrams", DEV, 1)[0]["bid"], "b004")
        self.assertEqual(retrieve("unmatched", DEV, 4), [])
        self.assertEqual(retrieve("Cedar-Q", DEV, 0), [])
        self.assertEqual([b["bid"] for b in retrieve("Cedar-Q", DEV, 9)], ["b002", "b003"])

    def test_published_article_smoke_test(self):
        paper = load_paper(ARTICLE)
        for text, expected in [
            ("greedy decoding deterministic outputs", "b037"),
            ("GPT-4.1 Gemini Judge ARC-Challenge accuracy 0.9626 ± 0.0054", "b062"),
            ("GPQA Diamond perfect agreement 52%", "b076"),
        ]:
            with self.subTest(text=text):
                result = retrieve(text, paper, 1)[0]
                self.assertEqual(result["bid"], expected)
                original = get_block(paper, result["bid"])
                self.assertEqual(result["text"], original["text"])


class ExtractedTablesTest(unittest.TestCase):
    def test_expected_rows_from_publication(self):
        paper = load_paper(ARTICLE)
        expected = [
            (1, 3, [
                ("ARC-Challenge*", "0.3036", "0.9546 (0.9187)"),
                ("OpenbookQA*", "0.4212", "0.9386 (0.7360)"),
                ("GPQA Diamond*", "0.1542", "0.8960 (0.5048)"),
                ("NarrativeQA†", "0.5927", "0.8662"),
                ("MATH", "0.9593", "0.9647"),
                ("SimpleQA", "–", "0.8121"),
            ]),
            (2, 5, [
                ("Llama-3.1", "0.8276 ± 0.0094", "0.8257 ± 0.0102"),
                ("Mistral", "0.8349 ± 0.0105", "0.8349 ± 0.0107"),
                ("Qwen2", "0.8590 ± 0.0063", "0.8592 ± 0.0059"),
                ("Gemma-2", "0.9027 ± 0.0048", "0.9027 ± 0.0046"),
                ("Gemini", "0.9590 ± 0.0050", "0.9512 ± 0.0200"),
                ("GPT-4.1", "0.9617 ± 0.0037", "0.9626 ± 0.0054"),
                ("GPT-4o", "0.9371 ± 0.0050", "0.9360 ± 0.0069"),
                ("Spearman rank correlation", "0.9621", "0.9546"),
            ]),
            (3, 5, [
                ("Arc-Challenge", "0.7654", "86%"),
                ("OpenbookQA", "0.7250", "80%"),
                ("GPQA-Diamond", "0.6708", "52%"),
                ("NarrativeQA", "0.7258", "66%"),
                ("MATH", "0.7859", "68%"),
                ("SimpleQA", "0.7881", "88%"),
                ("Combined", "0.8132", "73%"),
            ]),
        ]
        for number, page, rows in expected:
            label = f"Table {number}"
            blocks = [b for b in paper["blocks"] if b.get("label") == label]
            self.assertEqual(len(blocks), len(rows) + 1)
            self.assertTrue(all(b["page"] == page for b in blocks))
            for block, row in zip(blocks, rows):
                with self.subTest(table=number, row=row):
                    name, first, second = row
                    text = block["text"]
                    self.assertIn(name, text)
                    self.assertLess(text.index(first), text.index(second))

        table_one = [b["text"] for b in paper["blocks"] if b.get("label") == "Table 1"]
        self.assertTrue(all("value in parentheses" in row for row in table_one[:3]))
        self.assertIn("context limits", table_one[3])
        self.assertIn("not applicable", table_one[5])
        rank = get_block(paper, "b064")["text"]
        self.assertNotIn("Accuracy", rank)
        self.assertIn("Fleiss’ κ", get_block(paper, "b080")["text"])
        self.assertIn("all 12 templates", get_block(paper, "b080")["text"])


if __name__ == "__main__":
    unittest.main()
