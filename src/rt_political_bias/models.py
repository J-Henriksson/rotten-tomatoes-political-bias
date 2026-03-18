from __future__ import annotations

from dataclasses import asdict, dataclass
import re
from typing import Any


def slugify(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return cleaned or "movie"


@dataclass(slots=True)
class MovieCandidate:
    movie_id: str
    title: str
    year: str
    source_name: str
    source_context: str
    summary: str
    wikipedia_title: str = ""
    rt_url: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class RottenTomatoesRecord:
    movie_id: str
    rt_match_status: str
    rt_url: str
    rt_title: str
    rt_year: str
    critic_score: str
    audience_score: str
    synopsis: str = ""
    genres: str = ""
    not_found_reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class ClassificationRow:
    movie_id: str
    title: str
    year: str
    source_context: str
    suggested_political_leaning: str
    suggested_confidence: str
    suggested_rationale: str
    final_political_leaning: str = ""
    final_confidence: str = ""
    final_rationale: str = ""
    classification_status: str = "needs_review"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
