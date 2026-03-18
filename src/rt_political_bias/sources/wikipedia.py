from __future__ import annotations

from pathlib import Path
import re
from urllib.parse import quote

import requests

from rt_political_bias.models import MovieCandidate, slugify
from rt_political_bias.sources.base import CandidateCollector


YEAR_PATTERN = re.compile(r"\((\d{4})[^)]*film[^)]*\)$")


class WikipediaCollector(CandidateCollector):
    def __init__(
        self,
        api_base: str,
        rest_summary_base: str,
        categories: list[str],
        timeout_seconds: int,
        user_agent: str,
    ) -> None:
        self.api_base = api_base
        self.rest_summary_base = rest_summary_base.rstrip("/")
        self.categories = categories
        self.timeout_seconds = timeout_seconds
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": user_agent})

    def collect(self, limit: int) -> list[MovieCandidate]:
        candidates: list[MovieCandidate] = []
        seen_titles: set[str] = set()
        for category in self.categories:
            try:
                titles = self._category_members(category)
            except requests.RequestException:
                continue
            for title in titles:
                normalized = title.casefold()
                if normalized in seen_titles:
                    continue
                seen_titles.add(normalized)
                try:
                    summary = self._fetch_summary(title)
                except requests.RequestException:
                    summary = ""
                year = _extract_year(title)
                candidates.append(
                    MovieCandidate(
                        movie_id=slugify(f"{title}-{year}" if year else title),
                        title=_clean_title(title),
                        year=year,
                        source_name="wikipedia",
                        source_context=category,
                        summary=summary,
                        wikipedia_title=title,
                    )
                )
                if len(candidates) >= limit:
                    return candidates
        return candidates

    def _category_members(self, category: str) -> list[str]:
        members: list[str] = []
        continuation: str | None = None
        while True:
            params = {
                "action": "query",
                "format": "json",
                "list": "categorymembers",
                "cmtitle": f"Category:{category}",
                "cmtype": "page",
                "cmlimit": "50",
            }
            if continuation:
                params["cmcontinue"] = continuation
            response = self.session.get(self.api_base, params=params, timeout=self.timeout_seconds)
            response.raise_for_status()
            payload = response.json()
            for item in payload.get("query", {}).get("categorymembers", []):
                title = item.get("title", "")
                if title:
                    members.append(title)
            continuation = payload.get("continue", {}).get("cmcontinue")
            if not continuation:
                return members

    def _fetch_summary(self, title: str) -> str:
        url = f"{self.rest_summary_base}/{quote(title, safe='')}"
        response = self.session.get(url, timeout=self.timeout_seconds)
        if not response.ok:
            return ""
        payload = response.json()
        return payload.get("extract", "").replace("\n", " ").strip()


def _extract_year(title: str) -> str:
    match = YEAR_PATTERN.search(title)
    return match.group(1) if match else ""


def _clean_title(title: str) -> str:
    if "(" not in title:
        return title
    return title.split("(", 1)[0].strip()
