from __future__ import annotations

import unittest

from rt_political_bias.models import MovieCandidate
from rt_political_bias.pipeline import merge_candidates


class PipelineTests(unittest.TestCase):
    def test_merge_candidates_prefers_seed_rt_url_and_adds_missing_summary(self) -> None:
        merged = merge_candidates(
            [
                MovieCandidate(
                    movie_id="milk-2008",
                    title="Milk",
                    year="2008",
                    source_name="seed_csv",
                    source_context="seed",
                    summary="",
                    rt_url="https://www.rottentomatoes.com/m/milk",
                ),
                MovieCandidate(
                    movie_id="other",
                    title="Milk",
                    year="2008",
                    source_name="wikipedia",
                    source_context="American political films",
                    summary="Wikipedia summary",
                    wikipedia_title="Milk (2008 American film)",
                ),
            ]
        )
        self.assertEqual(len(merged), 1)
        row = merged[0]
        self.assertEqual(row.rt_url, "https://www.rottentomatoes.com/m/milk")
        self.assertEqual(row.summary, "Wikipedia summary")
        self.assertIn("American political films", row.source_context)


if __name__ == "__main__":
    unittest.main()
