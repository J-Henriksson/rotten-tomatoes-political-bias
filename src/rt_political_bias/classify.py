from __future__ import annotations

from pathlib import Path
import re

from rt_political_bias.csv_io import read_csv, write_csv
from rt_political_bias.models import ClassificationRow


CLASSIFICATION_FIELDS = [
    "movie_id",
    "title",
    "year",
    "source_context",
    "suggested_political_leaning",
    "suggested_confidence",
    "suggested_rationale",
    "final_political_leaning",
    "final_confidence",
    "final_rationale",
    "classification_status",
]


def prepare_classification_review(
    candidates_csv: Path,
    rt_csv: Path,
    output_csv: Path,
    rules: dict,
    allowed_labels: list[str],
) -> list[dict[str, str]]:
    candidates = read_csv(candidates_csv)
    rt_rows = {row["movie_id"]: row for row in read_csv(rt_csv)}
    existing = {row["movie_id"]: row for row in read_csv(output_csv)}
    rows: list[dict[str, str]] = []
    for candidate in candidates:
        rt_row = rt_rows.get(candidate["movie_id"], {})
        suggested_label, confidence, rationale = suggest_classification(candidate, rt_row, rules)
        previous = existing.get(candidate["movie_id"], {})
        final_label = previous.get("final_political_leaning", "").strip()
        row = ClassificationRow(
            movie_id=candidate["movie_id"],
            title=candidate["title"],
            year=candidate.get("year", ""),
            source_context=candidate.get("source_context", ""),
            suggested_political_leaning=suggested_label,
            suggested_confidence=f"{confidence:.2f}",
            suggested_rationale=rationale,
            final_political_leaning=final_label,
            final_confidence=previous.get("final_confidence", "").strip(),
            final_rationale=previous.get("final_rationale", "").strip(),
            classification_status=previous.get("classification_status", "needs_review").strip() or "needs_review",
        ).to_dict()
        if final_label and row["classification_status"] == "needs_review":
            row["classification_status"] = "finalized"
        validate_classification_row(row, allowed_labels, allow_blank_final=True)
        rows.append(row)
    write_csv(output_csv, rows, CLASSIFICATION_FIELDS)
    return rows


def suggest_classification(
    candidate: dict[str, str],
    rt_row: dict[str, str],
    rules: dict,
) -> tuple[str, float, str]:
    text = " ".join(
        [
            candidate.get("title", ""),
            candidate.get("summary", ""),
            candidate.get("source_context", ""),
            rt_row.get("synopsis", ""),
            rt_row.get("genres", ""),
        ]
    ).lower()
    hits: dict[str, list[str]] = {}
    for label, config in rules.items():
        keywords = [keyword.lower() for keyword in config.get("keywords", [])]
        label_hits = [keyword for keyword in keywords if re.search(rf"\b{re.escape(keyword)}\b", text)]
        if label_hits:
            hits[label] = label_hits

    left_hits = hits.get("left", [])
    right_hits = hits.get("right", [])
    if left_hits and right_hits:
        confidence = min(0.95, 0.45 + 0.05 * (len(left_hits) + len(right_hits)))
        rationale = (
            f"Matched left keywords {', '.join(left_hits)} and right keywords {', '.join(right_hits)} "
            f"from title, query context, synopsis, or genres."
        )
        return "mixed", confidence, rationale
    if left_hits:
        confidence = min(0.95, 0.45 + 0.12 * len(left_hits))
        rationale = f"Matched left keywords {', '.join(left_hits)} from title, query context, synopsis, or genres."
        return "left", confidence, rationale
    if right_hits:
        confidence = min(0.95, 0.45 + 0.12 * len(right_hits))
        rationale = f"Matched right keywords {', '.join(right_hits)} from title, query context, synopsis, or genres."
        return "right", confidence, rationale
    return "unclear", 0.20, "No configured left/right keywords matched the title, query context, synopsis, or genres."


def validate_classification_row(
    row: dict[str, str],
    allowed_labels: list[str],
    allow_blank_final: bool = False,
) -> None:
    if row["suggested_political_leaning"] not in allowed_labels:
        raise ValueError(f"Invalid suggested classification label: {row['suggested_political_leaning']}")
    _validate_confidence(row["suggested_confidence"], "suggested_confidence")

    final_label = row.get("final_political_leaning", "").strip()
    if final_label:
        if final_label not in allowed_labels:
            raise ValueError(f"Invalid final classification label: {final_label}")
        _validate_confidence(row.get("final_confidence", ""), "final_confidence")
        if not row.get("final_rationale", "").strip():
            raise ValueError("final_rationale is required when final_political_leaning is set.")
    elif not allow_blank_final:
        raise ValueError("final_political_leaning is required when blank finals are disallowed.")


def resolve_classification(
    row: dict[str, str],
    allowed_labels: list[str],
    prefer_final_overrides: bool,
) -> tuple[str, float, str, str]:
    validate_classification_row(row, allowed_labels, allow_blank_final=True)
    final_label = row.get("final_political_leaning", "").strip()
    if final_label and prefer_final_overrides:
        return final_label, float(row["final_confidence"]), row["final_rationale"], "final"
    return (
        row["suggested_political_leaning"],
        float(row["suggested_confidence"]),
        row["suggested_rationale"],
        "suggested",
    )


def _validate_confidence(value: str, field_name: str) -> None:
    try:
        score = float(value)
    except ValueError as exc:
        raise ValueError(f"{field_name} must be numeric.") from exc
    if not 0.0 <= score <= 1.0:
        raise ValueError(f"{field_name} must be between 0.0 and 1.0.")
