from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher
import json
import re
import unicodedata
from urllib.parse import quote, urljoin

from bs4 import BeautifulSoup
import requests

from rt_political_bias.models import MovieCandidate, RottenTomatoesRecord


@dataclass(slots=True)
class SearchCandidate:
    title: str
    url: str
    year: str
    result_type: str = ""
    synopsis: str = ""
    genre: str = ""


@dataclass(slots=True)
class MoviePageData:
    title: str
    year: str
    critic_score: int | None
    audience_score: int | None
    synopsis: str
    genres: list[str]


class RottenTomatoesClient:
    def __init__(self, search_url_template: str, base_url: str, timeout_seconds: int, user_agent: str) -> None:
        self.search_url_template = search_url_template
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": user_agent})

    def discover_political_movies(self, queries: list[str], max_candidates: int) -> list[MovieCandidate]:
        discovered: dict[str, MovieCandidate] = {}
        for query in queries:
            for candidate in self.search_candidates(query):
                if not is_movie_candidate(candidate):
                    continue
                canonical_url = urljoin(f"{self.base_url}/", candidate.url.lstrip("/"))
                movie_id = slug_from_rt_url(canonical_url)
                if movie_id in discovered:
                    continue
                discovered[movie_id] = MovieCandidate(
                    movie_id=movie_id,
                    title=candidate.title,
                    year=candidate.year,
                    source_name="rottentomatoes_search",
                    source_context=query,
                    summary=candidate.synopsis,
                    rt_url=canonical_url,
                )
                if len(discovered) >= max_candidates:
                    return list(discovered.values())
        return list(discovered.values())

    def fetch_movie(self, movie: MovieCandidate) -> RottenTomatoesRecord:
        try:
            page_url, page_data = self.resolve_movie_page(movie)
            if not page_url or page_data is None:
                return RottenTomatoesRecord(
                    movie_id=movie.movie_id,
                    rt_match_status="not_found",
                    rt_url="",
                    rt_title="",
                    rt_year="",
                    critic_score="",
                    audience_score="",
                    synopsis="",
                    genres="",
                    not_found_reason="No search result or URL guess passed title/year matching.",
                )
            return RottenTomatoesRecord(
                movie_id=movie.movie_id,
                rt_match_status="matched",
                rt_url=page_url,
                rt_title=page_data.title or movie.title,
                rt_year=page_data.year or movie.year,
                critic_score=str(page_data.critic_score) if page_data.critic_score is not None else "",
                audience_score=str(page_data.audience_score) if page_data.audience_score is not None else "",
                synopsis=page_data.synopsis,
                genres=", ".join(page_data.genres),
                not_found_reason="",
            )
        except requests.RequestException as exc:
            return RottenTomatoesRecord(
                movie_id=movie.movie_id,
                rt_match_status="error",
                rt_url=movie.rt_url,
                rt_title="",
                rt_year="",
                critic_score="",
                audience_score="",
                synopsis="",
                genres="",
                not_found_reason=str(exc),
            )

    def resolve_movie_page(self, movie: MovieCandidate) -> tuple[str, MoviePageData | None]:
        if movie.rt_url:
            page_data = self._fetch_and_validate_page(movie, movie.rt_url)
            if page_data is not None:
                return movie.rt_url, page_data

        candidates = self.search_candidates(movie.title)
        best_match = choose_best_match(movie.title, movie.year, candidates)
        if best_match:
            page_url = urljoin(f"{self.base_url}/", best_match.url.lstrip("/"))
            page_data = self._fetch_and_validate_page(movie, page_url)
            if page_data is not None:
                return page_url, page_data

        for guess_url in build_rt_url_guesses(self.base_url, movie.title, movie.year):
            page_data = self._fetch_and_validate_page(movie, guess_url)
            if page_data is not None:
                return guess_url, page_data
        return "", None

    def search_candidates(self, query: str) -> list[SearchCandidate]:
        try:
            payload = self._search_json(query)
            candidates = extract_search_candidates(payload)
            if candidates:
                return candidates
        except (requests.RequestException, ValueError):
            pass
        return self._search_html(query)

    def _search_json(self, title: str) -> dict:
        search_url = self.search_url_template.format(query=quote(title))
        response = self.session.get(search_url, timeout=self.timeout_seconds)
        response.raise_for_status()
        return response.json()

    def _search_html(self, title: str) -> list[SearchCandidate]:
        search_url = f"{self.base_url}/search?search={quote(title)}"
        response = self.session.get(search_url, timeout=self.timeout_seconds)
        response.raise_for_status()
        return extract_search_candidates_from_html(response.text)

    def _fetch_and_validate_page(self, movie: MovieCandidate, page_url: str) -> MoviePageData | None:
        response = self.session.get(page_url, timeout=self.timeout_seconds)
        if response.status_code == 404:
            return None
        response.raise_for_status()
        page_data = parse_movie_page(response.text)
        reference_title = page_data.title or movie.title
        similarity = SequenceMatcher(None, normalize_title(movie.title), normalize_title(reference_title)).ratio()
        year_match = not movie.year or not page_data.year or movie.year == page_data.year
        if similarity >= 0.72 and year_match:
            return page_data
        return None


def extract_search_candidates(payload: dict) -> list[SearchCandidate]:
    candidates: list[SearchCandidate] = []

    def walk(node: object) -> None:
        if isinstance(node, dict):
            title = str(node.get("name") or node.get("title") or "").strip()
            url = str(node.get("url") or node.get("path") or "").strip()
            year = str(node.get("releaseYear") or node.get("year") or "").strip()
            result_type = str(node.get("type") or node.get("mediaType") or node.get("itemType") or "").strip()
            synopsis = str(node.get("synopsis") or node.get("description") or "").strip()
            genre = _flatten_genre(node.get("genre") or node.get("genres") or "")
            if title and url:
                candidates.append(
                    SearchCandidate(
                        title=title,
                        url=url,
                        year=year,
                        result_type=result_type,
                        synopsis=synopsis,
                        genre=genre,
                    )
                )
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(payload)
    seen: set[tuple[str, str, str]] = set()
    unique_candidates: list[SearchCandidate] = []
    for candidate in candidates:
        key = (candidate.title, candidate.url, candidate.year)
        if key not in seen:
            seen.add(key)
            unique_candidates.append(candidate)
    return unique_candidates


def extract_search_candidates_from_html(html: str) -> list[SearchCandidate]:
    soup = BeautifulSoup(html, "html.parser")
    candidates: list[SearchCandidate] = []
    seen_urls: set[str] = set()

    for anchor in soup.find_all("a", href=True):
        href = anchor["href"].strip()
        if not href.startswith("/m/") or href in seen_urls:
            continue
        seen_urls.add(href)
        title = _clean_search_anchor_text(anchor.get_text(" ", strip=True))
        if not title:
            continue
        context_text = ""
        parent = anchor.parent
        if parent:
            context_text = parent.get_text(" ", strip=True)
        year_match = re.search(r"\b(19|20)\d{2}\b", context_text)
        candidates.append(
            SearchCandidate(
                title=title,
                url=href,
                year=year_match.group(0) if year_match else "",
                result_type="movie",
            )
        )
    return candidates


def choose_best_match(title: str, year: str, candidates: list[SearchCandidate]) -> SearchCandidate | None:
    best_score = 0.0
    best_candidate: SearchCandidate | None = None
    for candidate in candidates:
        title_score = SequenceMatcher(None, normalize_title(title), normalize_title(candidate.title)).ratio()
        year_score = 0.2 if year and candidate.year and year == candidate.year else 0.0
        total_score = title_score + year_score
        if total_score > best_score:
            best_score = total_score
            best_candidate = candidate
    if best_score < 0.65:
        return None
    return best_candidate


def normalize_title(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", title.lower())


def parse_movie_page(html: str) -> MoviePageData:
    soup = BeautifulSoup(html, "html.parser")
    scoreboard = soup.find("score-board")
    critic = None
    audience = None
    if scoreboard:
        critic = _coerce_score(scoreboard.get("tomatometerscore") or scoreboard.get("tomatometerscoreallcritics"))
        audience = _coerce_score(scoreboard.get("audiencescore"))

    title = ""
    year = ""
    synopsis = ""
    genres: list[str] = []
    script = soup.find("script", attrs={"type": "application/ld+json"})
    if script and script.string:
        try:
            payload = json.loads(script.string)
            if isinstance(payload, dict):
                title = str(payload.get("name", "")).strip()
                synopsis = str(payload.get("description", "")).strip()
                genres = _normalize_genres(payload.get("genre"))
                year = _extract_year_from_date(str(payload.get("datePublished", "")).strip())
                if critic is None:
                    critic = _coerce_score(payload.get("aggregateRating", {}).get("ratingValue"))
        except json.JSONDecodeError:
            pass

    media_scorecard = soup.find("script", attrs={"id": "media-scorecard-json", "type": "application/json"})
    if media_scorecard and media_scorecard.string:
        try:
            payload = json.loads(media_scorecard.string)
            if audience is None:
                audience = _coerce_score(payload.get("audienceScore", {}).get("score"))
            if critic is None:
                critic = _coerce_score(payload.get("criticsScore", {}).get("score"))
        except json.JSONDecodeError:
            pass

    if critic is None:
        critic_match = re.search(r'"criticsScore"\s*:\s*\{"score"\s*:\s*(\d+)', html)
        critic = int(critic_match.group(1)) if critic_match else None
    if audience is None:
        audience_match = re.search(r'"audienceScore"\s*:\s*\{"score"\s*:\s*(\d+)', html)
        audience = int(audience_match.group(1)) if audience_match else None
    if audience is None:
        audience_match = re.search(r'"audienceScoreAll"\s*:\s*\{"score"\s*:\s*(\d+)', html)
        audience = int(audience_match.group(1)) if audience_match else None
    if audience is None:
        audience_match = re.search(r'"audienceScore"\s*:\s*(\d+)', html)
        audience = int(audience_match.group(1)) if audience_match else None
    if audience is None:
        audience_match = re.search(r'audiencescore=["\'](\d+)["\']', html, re.IGNORECASE)
        audience = int(audience_match.group(1)) if audience_match else None

    return MoviePageData(
        title=title,
        year=year,
        critic_score=critic,
        audience_score=audience,
        synopsis=synopsis,
        genres=genres,
    )


def is_movie_candidate(candidate: SearchCandidate) -> bool:
    path_ok = candidate.url.startswith("/m/")
    result_type = candidate.result_type.lower()
    return path_ok and (not result_type or "movie" in result_type)


def slug_from_rt_url(url: str) -> str:
    path = url.split("://", 1)[-1].split("/", 1)[-1].strip("/")
    return path.replace("/", "-") or "movie"


def _coerce_score(value: object) -> int | None:
    if value is None:
        return None
    text = str(value).strip().replace("%", "")
    return int(text) if text.isdigit() else None


def _flatten_genre(value: object) -> str:
    if isinstance(value, list):
        return ", ".join(str(item).strip() for item in value if str(item).strip())
    return str(value).strip()


def _normalize_genres(value: object) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [part.strip() for part in value.split(",") if part.strip()]
    return []


def _extract_year_from_date(value: str) -> str:
    match = re.match(r"(\d{4})", value)
    return match.group(1) if match else ""


def _clean_search_anchor_text(text: str) -> str:
    cleaned = re.sub(r"^\d+%\s*", "", text).strip()
    cleaned = re.sub(r"\s+Link to\s+.*$", "", cleaned, flags=re.IGNORECASE).strip()
    return cleaned


def build_rt_url_guesses(base_url: str, title: str, year: str) -> list[str]:
    slug = normalize_rt_slug(title)
    collapsed = slug.replace("_", "")
    variants = [
        slug,
        collapsed,
    ]
    if year:
        variants.extend(
            [
                f"{slug}_{year}",
                f"{collapsed}_{year}",
            ]
        )
    seen: set[str] = set()
    urls: list[str] = []
    for variant in variants:
        if not variant or variant in seen:
            continue
        seen.add(variant)
        urls.append(f"{base_url}/m/{variant}")
    return urls


def normalize_rt_slug(title: str) -> str:
    ascii_title = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode("ascii")
    ascii_title = ascii_title.replace("&", " and ")
    ascii_title = ascii_title.replace("/", " ")
    ascii_title = ascii_title.replace("'", "")
    ascii_title = re.sub(r"[^a-zA-Z0-9]+", "_", ascii_title.lower())
    return ascii_title.strip("_")
