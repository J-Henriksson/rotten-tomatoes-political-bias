from __future__ import annotations

import unittest

from rt_political_bias.analysis import summarize_analysis


class AnalysisTests(unittest.TestCase):
    def test_summary_computes_grouped_gap_stats(self) -> None:
        summary = summarize_analysis(
            [
                {
                    "political_leaning": "left",
                    "rt_match_status": "matched",
                    "critic_score": "90",
                    "audience_score": "80",
                    "critic_audience_gap": "10",
                },
                {
                    "political_leaning": "left",
                    "rt_match_status": "matched",
                    "critic_score": "70",
                    "audience_score": "75",
                    "critic_audience_gap": "-5",
                },
                {
                    "political_leaning": "right",
                    "rt_match_status": "not_found",
                    "critic_score": "",
                    "audience_score": "",
                    "critic_audience_gap": "",
                },
            ]
        )
        left_row = next(row for row in summary if row["political_leaning"] == "left")
        self.assertEqual(left_row["movie_count"], "2")
        self.assertEqual(left_row["rows_with_both_scores"], "2")
        self.assertEqual(left_row["mean_critic_audience_gap_pp"], "2.50")
        self.assertEqual(left_row["median_critic_audience_gap_pp"], "2.50")


if __name__ == "__main__":
    unittest.main()
