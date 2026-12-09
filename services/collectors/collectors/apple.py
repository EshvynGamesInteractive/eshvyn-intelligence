"""Apple App Store providers using Apple's public, documented endpoints.

- iTunes RSS top charts (legacy JSON feeds): top free / paid / grossing per country & genre, max 100.
- iTunes Lookup API: app metadata (batch up to ~150 ids), developer portfolio (artist id + entity=software).
- iTunes Search API: keyword search.
- Customer reviews RSS: latest reviews, 50 per page, up to 10 pages.

All normalisers are pure functions so they can be unit-tested with fixtures (no network).
"""
from __future__ import annotations

import datetime as dt
import re
from typing import Any, Dict, Iterable, List, Optional

from collectors.base import Provider, ProviderInfo

CHART_FEEDS = {
    "free": "topfreeapplications",
    "paid": "toppaidapplications",
    "grossing": "topgrossingapplications",
    "free_new_all": "newfreeapplications",   # Apple's 'New Free Applications' feed: mixes all categories; filter games by genre
}

GAME_GENRE_ID = "6014"


def _parse_date(value: Optional[str]) -> Optional[dt.date]:
    if not value:
        return None
    try:
        return dt.datetime.fromisoformat(value.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def _parse_dt(value: Optional[str]) -> Optional[dt.datetime]:
    if not value:
        return None
    try:
        d = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        return d.astimezone(dt.timezone.utc).replace(tzinfo=None)
    except ValueError:
        return None


_ARTIST_ID = re.compile(r"/id(\d+)")


def normalize_rss_entry(entry: Dict[str, Any]) -> Dict[str, Any]:
    attrs = entry.get("id", {}).get("attributes", {})
    artist = entry.get("im:artist", {})
    artist_href = (artist.get("attributes") or {}).get("href", "")
    m = _ARTIST_ID.search(artist_href)
    cat = (entry.get("category") or {}).get("attributes", {})
    price = (entry.get("im:price") or {}).get("attributes", {})
    images = entry.get("im:image") or []
    return {
        "external_id": attrs.get("im:id"),
        "bundle_id": attrs.get("im:bundleId", ""),
        "name": (entry.get("im:name") or {}).get("label", ""),
        "publisher_name": artist.get("label", ""),
        "publisher_external_id": m.group(1) if m else None,
        "publisher_url": artist_href.split("?")[0],
        "genre_id": cat.get("im:id"),
        "genre": cat.get("label", ""),
        "price": float(price["amount"]) if price.get("amount") not in (None, "") else None,
        "currency": price.get("currency", ""),
        "icon_url": images[-1]["label"] if images else "",
        "release_date": _parse_date((entry.get("im:releaseDate") or {}).get("label")),
        "store_url": (entry.get("link") or {}).get("attributes", {}).get("href", "").split("?")[0]
        if isinstance(entry.get("link"), dict) else "",
    }


def _game_subgenre(genre_ids: List[str], genre_names: List[str]):
    """Apple reports primaryGenre=Games (6014) for games; the sub-genre (70xx) sits in genreIds."""
    for i, gid in enumerate(genre_ids):
        if gid.startswith("70") and len(gid) == 4:
            return gid, (genre_names[i] if i < len(genre_names) else "")
    return None, ""


def normalize_lookup_result(r: Dict[str, Any]) -> Dict[str, Any]:
    genre_ids = [str(g) for g in r.get("genreIds", [])]
    sub_id, sub_name = _game_subgenre(genre_ids, r.get("genres", []))
    primary_id = str(r.get("primaryGenreId")) if r.get("primaryGenreId") else None
    primary_name = r.get("primaryGenreName", "")
    if primary_id == GAME_GENRE_ID and sub_id:
        primary_id, primary_name = sub_id, sub_name or primary_name
    return {
        "external_id": str(r.get("trackId")),
        "bundle_id": r.get("bundleId", ""),
        "name": r.get("trackName", ""),
        "publisher_external_id": str(r["artistId"]) if r.get("artistId") else None,
        "publisher_name": r.get("artistName", ""),
        "seller_name": r.get("sellerName", ""),
        "publisher_url": (r.get("artistViewUrl") or "").split("?")[0],
        "website": r.get("sellerUrl") or "",
        "icon_url": r.get("artworkUrl512") or r.get("artworkUrl100") or "",
        "store_url": (r.get("trackViewUrl") or "").split("?")[0],
        "genre_id": primary_id,
        "genre": primary_name,
        "genres": r.get("genres", []),
        "is_game": GAME_GENRE_ID in genre_ids,
        "price": r.get("price"),
        "currency": r.get("currency", ""),
        "content_rating": r.get("trackContentRating") or r.get("contentAdvisoryRating", ""),
        "release_date": _parse_date(r.get("releaseDate")),
        "version": r.get("version", ""),
        "version_date": _parse_date(r.get("currentVersionReleaseDate")),
        "rating": r.get("averageUserRating") if r.get("userRatingCount") else None,  # Apple sends 0.0 when nobody rated yet
        "rating_count": r.get("userRatingCount"),
        "file_size_bytes": int(r["fileSizeBytes"]) if str(r.get("fileSizeBytes", "")).isdigit() else None,
        "min_os": r.get("minimumOsVersion", ""),
        "languages": r.get("languageCodesISO2A", []),
        "description": r.get("description", ""),
        "release_notes": r.get("releaseNotes", ""),
        "screenshots": (r.get("screenshotUrls") or [])[:10],
    }


def normalize_review(entry: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if "im:rating" not in entry:  # first entry of older feeds is the app itself
        return None
    return {
        "store_review_id": (entry.get("id") or {}).get("label", ""),
        "rating": int(entry["im:rating"]["label"]),
        "title": (entry.get("title") or {}).get("label", ""),
        "body": (entry.get("content") or {}).get("label", ""),
        "author": ((entry.get("author") or {}).get("name") or {}).get("label", ""),
        "version": (entry.get("im:version") or {}).get("label", ""),
        "posted_at": _parse_dt((entry.get("updated") or {}).get("label")),
    }


class AppleChartsProvider(Provider):
    info = ProviderInfo(
        key="apple_itunes_rss",
        name="Apple iTunes RSS top charts",
        kind="observed",
        terms_url="https://www.apple.com/legal/internet-services/itunes/",
        notes="Public JSON feeds; max 100 entries per chart/country/genre. No grossing beyond top 100.",
    )

    def fetch_chart(self, country: str, chart: str, genre_id: Optional[str] = None, limit: int = 100) -> List[Dict[str, Any]]:
        feed = CHART_FEEDS[chart]
        genre = f"/genre={genre_id}" if genre_id and genre_id != "0" else ""
        url = f"https://itunes.apple.com/{country}/rss/{feed}/limit={limit}{genre}/json"
        data = self.get_json(url) or {}
        entries = (data.get("feed") or {}).get("entry") or []
        if isinstance(entries, dict):
            entries = [entries]
        return [normalize_rss_entry(e) for e in entries]


class AppleLookupProvider(Provider):
    info = ProviderInfo(
        key="apple_itunes_lookup",
        name="Apple iTunes Search & Lookup API",
        kind="observed",
        terms_url="https://performance-partners.apple.com/search-api",
        notes="Documented public API; Apple asks for ~20 calls/min. Batch lookups of up to 150 ids.",
    )

    def lookup(self, ids: Iterable[str], country: str = "us") -> List[Dict[str, Any]]:
        ids = list(ids)
        out: List[Dict[str, Any]] = []
        for i in range(0, len(ids), 150):
            chunk = ids[i:i + 150]
            data = self.get_json("https://itunes.apple.com/lookup", {"id": ",".join(chunk), "country": country}) or {}
            out += [normalize_lookup_result(r) for r in data.get("results", []) if r.get("wrapperType") == "software"]
        return out

    def developer_apps(self, artist_id: str, country: str = "us") -> List[Dict[str, Any]]:
        data = self.get_json("https://itunes.apple.com/lookup",
                             {"id": artist_id, "entity": "software", "country": country, "limit": 200}) or {}
        return [normalize_lookup_result(r) for r in data.get("results", []) if r.get("wrapperType") == "software"]

    def search(self, term: str, country: str = "us", limit: int = 25) -> List[Dict[str, Any]]:
        data = self.get_json("https://itunes.apple.com/search",
                             {"term": term, "entity": "software", "country": country, "limit": limit}) or {}
        return [normalize_lookup_result(r) for r in data.get("results", [])]


class AppleReviewsProvider(Provider):
    info = ProviderInfo(
        key="apple_reviews_rss",
        name="Apple customer reviews RSS",
        kind="observed",
        terms_url="https://www.apple.com/legal/internet-services/itunes/",
        notes="Most recent reviews only: 50 per page, max 10 pages per country.",
    )

    def reviews(self, app_external_id: str, country: str = "us", pages: int = 1) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for page in range(1, min(pages, 10) + 1):
            url = f"https://itunes.apple.com/{country}/rss/customerreviews/page={page}/id={app_external_id}/sortby=mostrecent/json"
            data = self.get_json(url) or {}
            entries = (data.get("feed") or {}).get("entry") or []
            if isinstance(entries, dict):
                entries = [entries]
            batch = [r for r in (normalize_review(e) for e in entries) if r]
            if not batch:
                break
            out += batch
        return out
