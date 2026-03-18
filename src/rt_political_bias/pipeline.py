from __future__ import annotations

from pathlib import Path

from rt_political_bias.analysis import run_analysis
from rt_political_bias.classify import prepare_classification_review
from rt_political_bias.config import resolve_path
from rt_political_bias.csv_io import write_csv
from rt_political_bias.models import MovieCandidate, RottenTomatoesRecord, slugify
from rt_political_bias.rt import RottenTomatoesClient
from rt_political_bias.sources.seed_csv import SeedCsvCollector
from rt_political_bias.sources.wikipedia import WikipediaCollector


def run_pipeline(config_path: Path, config: dict) -> dict[str, object]:
    candidates = load_candidates(config_path, config)
    candidates_csv = resolve_path(config_path, config["data"]["candidates_csv"])
    write_csv(candidates_csv, [candidate.to_dict() for candidate in candidates], list(MovieCandidate.__dataclass_fields__))

    client = RottenTomatoesClient(
        search_url_template=config["rt"]["search_url_template"],
        base_url=config["rt"]["base_url"],
        timeout_seconds=int(config["rt"]["timeout_seconds"]),
        user_agent=config["rt"]["user_agent"],
    )
    records = [client.fetch_movie(candidate) for candidate in candidates]
    rt_csv = resolve_path(config_path, config["data"]["rt_csv"])
    write_csv(rt_csv, [record.to_dict() for record in records], list(RottenTomatoesRecord.__dataclass_fields__))

    prepare_classification_review(
        candidates_csv=candidates_csv,
        rt_csv=rt_csv,
        output_csv=resolve_path(config_path, config["classification"]["output_csv"]),
        rules=config["classification"]["rules"],
        allowed_labels=config["classification"]["allowed_labels"],
    )

    analysis_rows, summary_rows = run_analysis(
        candidates_csv=candidates_csv,
        rt_csv=rt_csv,
        classification_csv=resolve_path(config_path, config["classification"]["output_csv"]),
        analysis_movies_csv=resolve_path(config_path, config["data"]["analysis_movies_csv"]),
        leaning_summary_csv=resolve_path(config_path, config["data"]["leaning_summary_csv"]),
        report_markdown=resolve_path(config_path, config["data"]["report_markdown"]),
        plots_dir=resolve_path(config_path, config["data"]["plots_dir"]),
        allowed_labels=config["classification"]["allowed_labels"],
        prefer_final_overrides=bool(config["classification"]["prefer_final_overrides"]),
    )

    summary_lookup = {row["political_leaning"]: row for row in summary_rows}
    left_avg = summary_lookup.get("left", {}).get("mean_critic_audience_gap_pp", "")
    right_avg = summary_lookup.get("right", {}).get("mean_critic_audience_gap_pp", "")
    left_count = summary_lookup.get("left", {}).get("rows_with_both_scores", "0")
    right_count = summary_lookup.get("right", {}).get("rows_with_both_scores", "0")
    rt_matched = sum(1 for row in analysis_rows if row["rt_match_status"] == "matched")
    matched_pairs = sum(1 for row in analysis_rows if row["score_availability"] == "both")

    delta = ""
    if left_avg and right_avg:
        delta = f"{float(left_avg) - float(right_avg):.2f}"

    return {
        "candidate_count": len(candidates),
        "rt_matched_count": rt_matched,
        "matched_pairs": matched_pairs,
        "left_avg_gap_pp": left_avg,
        "right_avg_gap_pp": right_avg,
        "left_count": left_count,
        "right_count": right_count,
        "delta_gap_pp": delta,
        "classification_csv": resolve_path(config_path, config["classification"]["output_csv"]),
        "analysis_movies_csv": resolve_path(config_path, config["data"]["analysis_movies_csv"]),
        "report_markdown": resolve_path(config_path, config["data"]["report_markdown"]),
    }


def load_candidates(config_path: Path, config: dict) -> list[MovieCandidate]:
    candidates: list[MovieCandidate] = []

    seed_config = config["source"].get("seed_csv", {})
    if seed_config.get("enabled", False):
        collector = SeedCsvCollector(resolve_path(config_path, seed_config["input_csv"]))
        candidates.extend(collector.collect(int(config["run"]["max_candidates"])))

    wiki_config = config["source"].get("wikipedia", {})
    if wiki_config.get("enabled", False):
        collector = WikipediaCollector(
            api_base=wiki_config["api_base"],
            rest_summary_base=wiki_config["rest_summary_base"],
            categories=wiki_config["categories"],
            timeout_seconds=int(config["rt"]["timeout_seconds"]),
            user_agent=config["rt"]["user_agent"],
        )
        candidates.extend(collector.collect(int(config["run"]["max_candidates"])))

    merged = merge_candidates(candidates)
    return merged[: int(config["run"]["max_candidates"])]


def merge_candidates(candidates: list[MovieCandidate]) -> list[MovieCandidate]:
    merged: dict[str, MovieCandidate] = {}
    for candidate in candidates:
        key = slugify(f"{candidate.title}-{candidate.year}" if candidate.year else candidate.title)
        existing = merged.get(key)
        if existing is None:
            candidate.movie_id = key
            merged[key] = candidate
            continue
        if not existing.summary and candidate.summary:
            existing.summary = candidate.summary
        if not existing.year and candidate.year:
            existing.year = candidate.year
        if not existing.rt_url and candidate.rt_url:
            existing.rt_url = candidate.rt_url
        if candidate.source_context and candidate.source_context not in existing.source_context:
            existing.source_context = ", ".join(filter(None, [existing.source_context, candidate.source_context]))
        if candidate.wikipedia_title and not existing.wikipedia_title:
            existing.wikipedia_title = candidate.wikipedia_title
    return list(merged.values())
