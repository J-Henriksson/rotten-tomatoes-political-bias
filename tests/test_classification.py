from __future__ import annotations

import unittest

from rt_political_bias.classify import resolve_classification, suggest_classification, validate_classification_row


RULES = {
    "left": {"keywords": ["civil rights", "anti-war", "activist"]},
    "right": {"keywords": ["conservative", "republican", "patriot"]},
}


class ClassificationTests(unittest.TestCase):
    def test_suggest_classification_left(self) -> None:
        label, confidence, rationale = suggest_classification(
            {
                "title": "Selma",
                "summary": "A civil rights drama about activist organizing.",
                "source_context": "political films",
            },
            {
                "synopsis": "",
                "genres": "",
            },
            RULES,
        )
        self.assertEqual(label, "left")
        self.assertGreater(confidence, 0.5)
        self.assertIn("civil rights", rationale)

    def test_validate_rejects_invalid_final_label(self) -> None:
        with self.assertRaises(ValueError):
            validate_classification_row(
                {
                    "suggested_political_leaning": "left",
                    "suggested_confidence": "0.60",
                    "final_political_leaning": "center",
                    "final_confidence": "0.90",
                    "final_rationale": "manual",
                },
                ["left", "right", "mixed", "unclear"],
                allow_blank_final=True,
            )

    def test_resolve_prefers_final_label(self) -> None:
        label, confidence, rationale, source = resolve_classification(
            {
                "movie_id": "milk-2008",
                "suggested_political_leaning": "left",
                "suggested_confidence": "0.70",
                "suggested_rationale": "suggested",
                "final_political_leaning": "mixed",
                "final_confidence": "0.55",
                "final_rationale": "manual override",
            },
            ["left", "right", "mixed", "unclear"],
            prefer_final_overrides=True,
        )
        self.assertEqual(label, "mixed")
        self.assertEqual(confidence, 0.55)
        self.assertEqual(rationale, "manual override")
        self.assertEqual(source, "final")


if __name__ == "__main__":
    unittest.main()
