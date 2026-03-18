from __future__ import annotations

from collections import defaultdict
from pathlib import Path
import statistics

from rt_political_bias.classify import resolve_classification
from rt_political_bias.csv_io import ensure_parent, read_csv, write_csv


ANALYSIS_FIELDS = [
    "movie_id",
    "title",
    "year",
    "rt_match_status",
    "rt_url",
    "critic_score",
    "audience_score",
    "score_availability",
    "critic_audience_gap",
    "political_leaning",
    "classification_confidence",
    "classification_rationale",
    "classification_source",
]

SUMMARY_FIELDS = [
    "political_leaning",
    "movie_count",
    "matched_rt_count",
    "rows_with_both_scores",
    "mean_critic_score",
    "mean_audience_score",
    "mean_critic_audience_gap_pp",
    "median_critic_audience_gap_pp",
]


def run_analysis(
    candidates_csv: Path,
    rt_csv: Path,
    classification_csv: Path,
    analysis_movies_csv: Path,
    leaning_summary_csv: Path,
    report_markdown: Path,
    plots_dir: Path,
    allowed_labels: list[str],
    prefer_final_overrides: bool,
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    candidates = {row["movie_id"]: row for row in read_csv(candidates_csv)}
    rt_rows = {row["movie_id"]: row for row in read_csv(rt_csv)}
    classification_rows = {row["movie_id"]: row for row in read_csv(classification_csv)}

    analysis_rows: list[dict[str, str]] = []
    for movie_id, candidate in candidates.items():
        rt_row = rt_rows.get(movie_id, {})
        classification = classification_rows.get(movie_id)
        if not classification:
            raise ValueError(f"Missing classification row for {movie_id}")
        leaning, confidence, rationale, source = resolve_classification(
            classification,
            allowed_labels,
            prefer_final_overrides=prefer_final_overrides,
        )
        critic_score = _parse_optional_int(rt_row.get("critic_score", ""))
        audience_score = _parse_optional_int(rt_row.get("audience_score", ""))
        score_availability = _score_availability(critic_score, audience_score)
        gap = critic_score - audience_score if critic_score is not None and audience_score is not None else None
        analysis_rows.append(
            {
                "movie_id": movie_id,
                "title": candidate["title"],
                "year": candidate.get("year", ""),
                "rt_match_status": rt_row.get("rt_match_status", "missing"),
                "rt_url": rt_row.get("rt_url", candidate.get("rt_url", "")),
                "critic_score": "" if critic_score is None else str(critic_score),
                "audience_score": "" if audience_score is None else str(audience_score),
                "score_availability": score_availability,
                "critic_audience_gap": "" if gap is None else str(gap),
                "political_leaning": leaning,
                "classification_confidence": f"{confidence:.2f}",
                "classification_rationale": rationale,
                "classification_source": source,
            }
        )

    summary_rows = summarize_analysis(analysis_rows)
    write_csv(analysis_movies_csv, analysis_rows, ANALYSIS_FIELDS)
    write_csv(leaning_summary_csv, summary_rows, SUMMARY_FIELDS)
    generate_plots(analysis_rows, plots_dir)
    write_report(report_markdown, analysis_rows, summary_rows, plots_dir)
    return analysis_rows, summary_rows


def summarize_analysis(analysis_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in analysis_rows:
        if "score_availability" not in row:
            critic_score = row.get("critic_score", "")
            audience_score = row.get("audience_score", "")
            row["score_availability"] = _score_availability(
                int(critic_score) if critic_score else None,
                int(audience_score) if audience_score else None,
            )
        grouped[row["political_leaning"]].append(row)

    summary_rows: list[dict[str, str]] = []
    for leaning in sorted(grouped):
        rows = grouped[leaning]
        critic_scores = [int(row["critic_score"]) for row in rows if row["critic_score"]]
        audience_scores = [int(row["audience_score"]) for row in rows if row["audience_score"]]
        gaps = [int(row["critic_audience_gap"]) for row in rows if row["critic_audience_gap"]]
        summary_rows.append(
            {
                "political_leaning": leaning,
                "movie_count": str(len(rows)),
                "matched_rt_count": str(sum(1 for row in rows if row["rt_match_status"] == "matched")),
                "rows_with_both_scores": str(sum(1 for row in rows if row["score_availability"] == "both")),
                "mean_critic_score": _format_mean(critic_scores),
                "mean_audience_score": _format_mean(audience_scores),
                "mean_critic_audience_gap_pp": _format_mean(gaps),
                "median_critic_audience_gap_pp": _format_median(gaps),
            }
        )
    return summary_rows


def generate_plots(analysis_rows: list[dict[str, str]], plots_dir: Path) -> None:
    ensure_parent(plots_dir / "placeholder.txt")
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    counts: dict[str, int] = defaultdict(int)
    gap_values: dict[str, list[int]] = defaultdict(list)
    scatter_rows: list[tuple[int, int, str]] = []

    for row in analysis_rows:
        leaning = row["political_leaning"]
        counts[leaning] += 1
        if row["critic_audience_gap"]:
            gap_values[leaning].append(int(row["critic_audience_gap"]))
        if row["critic_score"] and row["audience_score"]:
            scatter_rows.append((int(row["critic_score"]), int(row["audience_score"]), leaning))

    labels = sorted(counts)
    plt.figure(figsize=(8, 5))
    plt.bar(labels, [counts[label] for label in labels], color="#3b6fb6")
    plt.title("Political movie counts by leaning")
    plt.ylabel("Movies")
    plt.tight_layout()
    plt.savefig(plots_dir / "counts_by_leaning.png")
    plt.close()

    plt.figure(figsize=(8, 5))
    ordered = [gap_values[label] for label in labels if gap_values[label]]
    ordered_labels = [label for label in labels if gap_values[label]]
    if ordered:
        plt.boxplot(ordered, labels=ordered_labels)
        plt.title("Critic-audience gap by leaning")
        plt.ylabel("Critic score - audience score")
    else:
        plt.text(0.5, 0.5, "No matched critic/audience pairs yet", ha="center", va="center")
        plt.axis("off")
        plt.title("Critic-audience gap by leaning")
    plt.tight_layout()
    plt.savefig(plots_dir / "gap_by_leaning.png")
    plt.close()

    plt.figure(figsize=(8, 5))
    if scatter_rows:
        color_map = {
            "left": "#2f7d32",
            "right": "#c24b40",
            "mixed": "#b38b00",
            "unclear": "#6b7280",
        }
        for critic, audience, leaning in scatter_rows:
            plt.scatter(critic, audience, color=color_map.get(leaning, "#6b7280"), label=leaning, alpha=0.75)
        handles, labels_seen = plt.gca().get_legend_handles_labels()
        unique = dict(zip(labels_seen, handles))
        plt.legend(unique.values(), unique.keys())
        plt.xlabel("Critic score")
        plt.ylabel("Audience score")
    else:
        plt.text(0.5, 0.5, "No matched critic/audience pairs yet", ha="center", va="center")
        plt.axis("off")
    plt.title("Critic vs audience scores")
    plt.tight_layout()
    plt.savefig(plots_dir / "critic_vs_audience.png")
    plt.close()


def write_report(
    report_markdown: Path,
    analysis_rows: list[dict[str, str]],
    summary_rows: list[dict[str, str]],
    plots_dir: Path,
) -> None:
    ensure_parent(report_markdown)
    matched_count = sum(1 for row in analysis_rows if row["rt_match_status"] == "matched")
    total = len(analysis_rows)
    left_row = next((row for row in summary_rows if row["political_leaning"] == "left"), None)
    right_row = next((row for row in summary_rows if row["political_leaning"] == "right"), None)
    lines = [
        "# Rotten Tomatoes Political Bias Summary",
        "",
        f"- Candidate movies analyzed: {total}",
        f"- Rotten Tomatoes matches: {matched_count}",
        f"- Movies with both critic and audience scores: {sum(1 for row in analysis_rows if row['score_availability'] == 'both')}",
        "",
        "## Headline result",
        "",
        (
            f"- Left average critic-audience gap: {left_row['mean_critic_audience_gap_pp']} percentage points "
            f"across {left_row['rows_with_both_scores']} movies with both scores"
            if left_row
            else "- Left average critic-audience gap: n/a"
        ),
        (
            f"- Right average critic-audience gap: {right_row['mean_critic_audience_gap_pp']} percentage points "
            f"across {right_row['rows_with_both_scores']} movies with both scores"
            if right_row
            else "- Right average critic-audience gap: n/a"
        ),
        "",
        "## Summary by leaning",
        "",
        "| Leaning | Movies | RT matched | Both scores | Mean critic | Mean audience | Mean gap | Median gap |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in summary_rows:
        lines.append(
            f"| {row['political_leaning']} | {row['movie_count']} | {row['matched_rt_count']} | {row['rows_with_both_scores']} | "
            f"{row['mean_critic_score']} | {row['mean_audience_score']} | "
            f"{row['mean_critic_audience_gap_pp']} | {row['median_critic_audience_gap_pp']} |"
        )
    lines.extend(
        [
            "",
            "## Plots",
            "",
            f"- Counts by leaning: `{plots_dir / 'counts_by_leaning.png'}`",
            f"- Gap by leaning: `{plots_dir / 'gap_by_leaning.png'}`",
            f"- Critic vs audience scatter: `{plots_dir / 'critic_vs_audience.png'}`",
        ]
    )
    report_markdown.write_text("\n".join(lines), encoding="utf-8")


def _parse_optional_int(value: str) -> int | None:
    return int(value) if value.strip() else None


def _score_availability(critic_score: int | None, audience_score: int | None) -> str:
    if critic_score is not None and audience_score is not None:
        return "both"
    if critic_score is not None:
        return "critic_only"
    if audience_score is not None:
        return "audience_only"
    return "none"


def _format_mean(values: list[int]) -> str:
    return f"{statistics.mean(values):.2f}" if values else ""


def _format_median(values: list[int]) -> str:
    return f"{statistics.median(values):.2f}" if values else ""
