from __future__ import annotations

import argparse
from pathlib import Path

from rt_political_bias.analysis import run_analysis
from rt_political_bias.classify import prepare_classification_review
from rt_political_bias.config import load_config, resolve_path
from rt_political_bias.csv_io import read_csv, write_csv
from rt_political_bias.models import MovieCandidate, RottenTomatoesRecord
from rt_political_bias.pipeline import load_candidates, run_pipeline
from rt_political_bias.rt import RottenTomatoesClient


def main() -> None:
    parser = argparse.ArgumentParser(description="Rotten Tomatoes political movie gap analyzer")
    parser.add_argument("--config", default="config/default.toml", help="Path to the TOML config file.")
    subparsers = parser.add_subparsers(dest="command", required=False)
    subparsers.add_parser("run")
    subparsers.add_parser("discover")
    subparsers.add_parser("fetch")
    subparsers.add_parser("classify")
    subparsers.add_parser("analyze")

    args = parser.parse_args()
    config_path = Path(args.config)
    config = load_config(config_path)
    command = args.command or "run"

    if command == "run":
        summary = run_pipeline(config_path, config)
        print(f"Political candidate movies loaded: {summary['candidate_count']}")
        print(f"Rotten Tomatoes titles matched: {summary['rt_matched_count']}")
        print(f"Movies with both critic and audience scores: {summary['matched_pairs']}")
        print(
            f"Left-leaning movies: {summary['left_count']}, average critic-audience gap: "
            f"{summary['left_avg_gap_pp'] or 'n/a'} percentage points"
        )
        print(
            f"Right-leaning movies: {summary['right_count']}, average critic-audience gap: "
            f"{summary['right_avg_gap_pp'] or 'n/a'} percentage points"
        )
        if summary["delta_gap_pp"]:
            print(f"Left minus right average gap delta: {summary['delta_gap_pp']} percentage points")
        print(f"Classification review CSV: {summary['classification_csv']}")
        print(f"Per-movie analysis CSV: {summary['analysis_movies_csv']}")
        print(f"Report: {summary['report_markdown']}")
        return
    if command == "discover":
        discover(config_path, config)
        return
    if command == "fetch":
        fetch(config_path, config)
        return
    if command == "classify":
        classify(config_path, config)
        return
    if command == "analyze":
        analyze(config_path, config)
        return


def discover(config_path: Path, config: dict) -> list[MovieCandidate]:
    candidates = load_candidates(config_path, config)
    output_path = resolve_path(config_path, config["data"]["candidates_csv"])
    write_csv(output_path, [candidate.to_dict() for candidate in candidates], list(MovieCandidate.__dataclass_fields__))
    print(f"Wrote {len(candidates)} candidates to {output_path}")
    return candidates


def fetch(config_path: Path, config: dict) -> list[RottenTomatoesRecord]:
    candidates_path = resolve_path(config_path, config["data"]["candidates_csv"])
    candidate_rows = read_csv(candidates_path)
    client = _build_client(config)
    records: list[RottenTomatoesRecord] = []
    for row in candidate_rows:
        records.append(
            client.fetch_movie(
                MovieCandidate(
                    movie_id=row["movie_id"],
                    title=row["title"],
                    year=row.get("year", ""),
                    source_name=row.get("source_name", ""),
                    source_context=row.get("source_context", ""),
                    summary=row.get("summary", ""),
                    wikipedia_title=row.get("wikipedia_title", ""),
                    rt_url=row.get("rt_url", ""),
                )
            )
        )
    output_path = resolve_path(config_path, config["data"]["rt_csv"])
    write_csv(output_path, [record.to_dict() for record in records], list(RottenTomatoesRecord.__dataclass_fields__))
    print(f"Wrote {len(records)} Rotten Tomatoes rows to {output_path}")
    return records


def classify(config_path: Path, config: dict) -> list[dict[str, str]]:
    candidates_csv = resolve_path(config_path, config["data"]["candidates_csv"])
    rt_csv = resolve_path(config_path, config["data"]["rt_csv"])
    output_csv = resolve_path(config_path, config["classification"]["output_csv"])
    rows = prepare_classification_review(
        candidates_csv=candidates_csv,
        rt_csv=rt_csv,
        output_csv=output_csv,
        rules=config["classification"]["rules"],
        allowed_labels=config["classification"]["allowed_labels"],
    )
    print(f"Wrote {len(rows)} classification rows to {output_csv}")
    return rows


def analyze(config_path: Path, config: dict) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    results = run_analysis(
        candidates_csv=resolve_path(config_path, config["data"]["candidates_csv"]),
        rt_csv=resolve_path(config_path, config["data"]["rt_csv"]),
        classification_csv=resolve_path(config_path, config["classification"]["output_csv"]),
        analysis_movies_csv=resolve_path(config_path, config["data"]["analysis_movies_csv"]),
        leaning_summary_csv=resolve_path(config_path, config["data"]["leaning_summary_csv"]),
        report_markdown=resolve_path(config_path, config["data"]["report_markdown"]),
        plots_dir=resolve_path(config_path, config["data"]["plots_dir"]),
        allowed_labels=config["classification"]["allowed_labels"],
        prefer_final_overrides=bool(config["classification"]["prefer_final_overrides"]),
    )
    print(f"Wrote analysis outputs under {resolve_path(config_path, 'data')}")
    return results


def _build_client(config: dict) -> RottenTomatoesClient:
    return RottenTomatoesClient(
        search_url_template=config["rt"]["search_url_template"],
        base_url=config["rt"]["base_url"],
        timeout_seconds=int(config["rt"]["timeout_seconds"]),
        user_agent=config["rt"]["user_agent"],
    )
