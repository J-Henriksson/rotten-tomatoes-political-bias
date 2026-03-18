from __future__ import annotations

import json
from pathlib import Path
import unittest

from rt_political_bias.rt.client import (
    build_rt_url_guesses,
    choose_best_match,
    extract_search_candidates,
    extract_search_candidates_from_html,
    is_movie_candidate,
    normalize_rt_slug,
    parse_movie_page,
    slug_from_rt_url,
)


FIXTURES_DIR = Path(__file__).parent / "fixtures"


class RottenTomatoesClientTests(unittest.TestCase):
    def test_extract_search_candidates(self) -> None:
        payload = json.loads((FIXTURES_DIR / "json" / "rt_search.json").read_text(encoding="utf-8"))
        candidates = extract_search_candidates(payload)
        best = choose_best_match("Milk", "2008", candidates)
        self.assertIsNotNone(best)
        assert best is not None
        self.assertEqual(best.url, "/m/milk")
        self.assertTrue(is_movie_candidate(best))
        self.assertEqual(slug_from_rt_url("https://www.rottentomatoes.com/m/milk"), "m-milk")

    def test_parse_movie_page(self) -> None:
        html = (FIXTURES_DIR / "html" / "rt_movie_page.html").read_text(encoding="utf-8")
        page = parse_movie_page(html)
        self.assertEqual(page.critic_score, 93)
        self.assertEqual(page.audience_score, 86)
        self.assertEqual(page.title, "Milk")
        self.assertEqual(page.year, "2008")
        self.assertIn("Biography", page.genres)

    def test_extract_search_candidates_from_html(self) -> None:
        html = (FIXTURES_DIR / "html" / "rt_search_page.html").read_text(encoding="utf-8")
        candidates = extract_search_candidates_from_html(html)
        self.assertEqual([candidate.url for candidate in candidates], ["/m/milk", "/m/all_the_presidents_men"])
        self.assertEqual(candidates[0].title, "Milk")
        self.assertEqual(candidates[0].year, "2008")

    def test_build_rt_url_guesses(self) -> None:
        self.assertEqual(normalize_rt_slug("All the President's Men"), "all_the_presidents_men")
        guesses = build_rt_url_guesses("https://www.rottentomatoes.com", "All the President's Men", "1976")
        self.assertIn("https://www.rottentomatoes.com/m/all_the_presidents_men", guesses)
        self.assertIn("https://www.rottentomatoes.com/m/all_the_presidents_men_1976", guesses)


if __name__ == "__main__":
    unittest.main()
