from __future__ import annotations

from pathlib import Path

from rt_political_bias.csv_io import read_csv
from rt_political_bias.models import MovieCandidate, slugify
from rt_political_bias.sources.base import CandidateCollector


class SeedCsvCollector(CandidateCollector):
    def __init__(self, csv_path: Path) -> None:
        self.csv_path = csv_path

    def collect(self, limit: int) -> list[MovieCandidate]:
        rows = read_csv(self.csv_path)
        candidates: list[MovieCandidate] = []
        for row in rows[:limit]:
            title = row["title"].strip()
            year = row.get("year", "").strip()
            movie_id = slugify(f"{title}-{year}" if year else title)
            candidates.append(
                MovieCandidate(
                    movie_id=movie_id,
                    title=title,
                    year=year,
                    source_name=row.get("source_name", "seed_csv").strip() or "seed_csv",
                    source_context=row.get("source_context", "").strip(),
                    summary=row.get("summary", "").strip(),
                    wikipedia_title=row.get("wikipedia_title", "").strip(),
                    rt_url=row.get("rt_url", "").strip(),
                )
            )
        return candidates
