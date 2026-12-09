"""Live-ops events from public store listings, plus rule tags read from the event text.

Sources (public, no sign-in):
- App Store: the catalog JSON apps.apple.com loads, with `include=app-events` (In-App Events: kind, title, subtitle,
  start/end, promotion start, artwork).
- Google Play: the listing's "Events & offers" cards link to /store/apps/eventdetails/<id>; that page carries the
  type (Event / Offer / Major update ...), title, description and start/end timestamps in its data blob.

Stores show only current and upcoming events, so history builds up from the first day this runs. Parsers return
nothing rather than guessing when a page changes shape.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import logging
import re
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import quote

import httpx

log = logging.getLogger("eshvyn.liveops")
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
TIMEOUT = 20.0

IOS_KINDS = {"specialEvent": "special_event", "majorUpdate": "major_update", "challenge": "challenge", "competition": "competition",
             "liveEvent": "live_event", "newSeason": "new_season", "premiere": "premiere"}
KIND_LABELS = {"special_event": "Special event", "major_update": "Major update", "challenge": "Challenge", "competition": "Competition",
               "live_event": "Live event", "new_season": "New season", "premiere": "Premiere", "offer": "Offer", "event": "Event",
               "crossover": "Crossover", "pre_registration": "Pre-registration", "other": "Other"}

# Mechanic tags: an event gets every tag whose phrase appears in its title, subtitle or description (word boundaries).
MECHANICS: Dict[str, List[str]] = {
    "tournament": ["tournament", "competition", "leaderboard", "league", "championship", "ranked", "compete"],
    "raid_boss": ["raid", "boss", "siege", "world boss"],
    "collection": ["collect", "collection", "album", "sticker", "card set", "complete the set"],
    "login_rewards": ["login reward", "log in", "login bonus", "daily reward", "daily login", "check-in", "check in"],
    "pass": ["battle pass", "season pass", "premium pass", "elite pass", "event pass", "pass"],
    "collab": ["collaboration", "collab", "crossover", "partnership", "teams up with"],
    "boost": ["double", "2x", "3x", "triple", "bonus xp", "boost", "extra rewards"],
    "new_content": ["new character", "new hero", "new map", "new level", "new levels", "new mode", "new chapter", "new world",
                    "new cars", "new car", "new weapon", "new skins", "new skin"],
    "pvp": ["pvp", "arena", "duel", "versus", "clan war", "guild war", "1v1", "battle royale"],
    "co_op": ["community day", "team up", "co-op", "coop", "together", "clan", "guild"],
    "sale": ["sale", "% off", "discount", "bundle", "deal", "half price", "special offer", "limited offer", "starter pack"],
    "story": ["story", "chapter", "quest", "storyline"],
}
SEASONS: Dict[str, List[str]] = {
    "halloween": ["halloween", "spooky", "pumpkin", "trick or treat"],
    "winter_holidays": ["christmas", "xmas", "holiday", "winter", "snow", "santa", "festive", "snowfall", "frost"],
    "new_year": ["new year", "lunar new year", "chinese new year", "spring festival"],
    "ramadan_eid": ["ramadan", "eid", "iftar", "ramazan"],
    "valentines": ["valentine", "valentine's"],
    "easter_spring": ["easter", "egg hunt", "spring"],
    "summer": ["summer", "beach", "sunshine"],
    "anniversary": ["anniversary", "birthday"],
    "black_friday": ["black friday", "cyber monday"],
    "diwali_holi": ["diwali", "holi"],
    "thanksgiving_autumn": ["thanksgiving", "autumn", "harvest"],
}
SEASON_LABELS = {"halloween": "Halloween", "winter_holidays": "Winter holidays", "new_year": "New Year", "ramadan_eid": "Ramadan & Eid",
                 "valentines": "Valentine's Day", "easter_spring": "Easter & spring", "summer": "Summer", "anniversary": "Anniversary",
                 "black_friday": "Black Friday", "diwali_holi": "Diwali & Holi", "thanksgiving_autumn": "Thanksgiving & autumn"}
MECHANIC_LABELS = {"tournament": "Tournament / leaderboard", "raid_boss": "Raid / boss", "collection": "Collection", "login_rewards": "Login rewards",
                   "pass": "Pass", "collab": "Collaboration", "boost": "Boost / multiplier", "new_content": "New content", "pvp": "PvP",
                   "co_op": "Co-op / community", "sale": "Sale / offer", "story": "Story / quest"}


def _has(text: str, phrase: str) -> bool:
    if phrase.startswith("%") or not phrase[0].isalnum():
        return phrase in text
    return re.search(r"(?<![a-z0-9])" + re.escape(phrase) + r"(?![a-z0-9])", text) is not None


def tag_text(*parts: str) -> tuple[List[str], str]:
    text = " ".join(p for p in parts if p).lower()
    mech = [k for k, phrases in MECHANICS.items() if any(_has(text, p) for p in phrases)]
    season = next((k for k, phrases in SEASONS.items() if any(_has(text, p) for p in phrases)), "")
    return mech, season


def _iso(v: Any) -> Optional[dt.datetime]:
    if not v or not isinstance(v, str):
        return None
    try:
        return dt.datetime.fromisoformat(v.replace("Z", "+00:00")).astimezone(dt.timezone.utc).replace(tzinfo=None)
    except ValueError:
        return None


def _ts(v: Any) -> Optional[dt.datetime]:
    try:
        n = int(v)
    except (TypeError, ValueError):
        return None
    if not 1_000_000_000 < n < 4_000_000_000:
        return None
    return dt.datetime.utcfromtimestamp(n)


# ------------------------------------------------------------------ App Store
def parse_ios_events(payload: dict) -> List[dict]:
    node = ((payload or {}).get("data") or [{}])[0]
    items = ((node.get("relationships") or {}).get("app-events") or {}).get("data") or []
    out = []
    for it in items:
        a = it.get("attributes") or {}
        if not it.get("id") or not a.get("name"):
            continue
        label_kind = re.sub(r"[^a-z]+", "_", (a.get("kind") or "").lower()).strip("_")
        kind = IOS_KINDS.get(a.get("eventKind") or "") or (label_kind if label_kind in KIND_LABELS else "other")
        art = ((a.get("lockupArtwork") or a.get("moduleArtwork") or {}).get("url") or "").replace("{w}x{h}{c}.{f}", "640x360bb.jpg")
        out.append({"external_id": str(it["id"]), "kind": kind, "kind_label": (a.get("kind") or KIND_LABELS.get(kind, "")).title()[:40],
                    "title": a.get("name", "")[:300], "subtitle": (a.get("subtitle") or "")[:500],
                    "description": html.unescape(re.sub(r"<[^>]+>", " ", a.get("description") or ""))[:4000] if isinstance(a.get("description"), str) else "",
                    "start_at": _iso(a.get("startDate")), "end_at": _iso(a.get("endDate")), "promo_start_at": _iso(a.get("promotionStartDate")),
                    "url": (a.get("url") or "")[:500], "image_url": art[:500] if art.startswith("https://") else ""})
    return out


def fetch_ios_events(app_id: str, country: str = "us", get: Optional[Callable] = None) -> Optional[List[dict]]:
    """None when the game is not listed in that storefront."""
    url = f"https://apps.apple.com/api/apps/v1/catalog/{country}/apps/{quote(str(app_id))}"
    params = {"platform": "iphone", "include": "app-events", "l": "en-US"}
    if get is None:
        with httpx.Client(timeout=TIMEOUT, headers={"User-Agent": UA, "Origin": "https://apps.apple.com"}) as c:
            r = c.get(url, params=params)
    else:
        r = get(url, params)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return parse_ios_events(r.json())


# ------------------------------------------------------------------ Google Play
EVENT_LINK = re.compile(r'href="/store/apps/eventdetails/(\d{6,25})"')


def play_event_ids(page_html: str) -> List[str]:
    return list(dict.fromkeys(EVENT_LINK.findall(page_html or "")))


def _data_blobs(page_html: str) -> List[Any]:
    out = []
    for m in re.finditer(r"AF_initDataCallback\(\{key: 'ds:\d+'.*?data:(.*?), sideChannel: \{\}\}\);", page_html or "", re.S):
        try:
            out.append(json.loads(m.group(1)))
        except ValueError:
            continue
    return out


def _find_event_node(node: Any, eid: str, depth: int = 0) -> Optional[list]:
    """The event is a list shaped [[id, [[[package, 7]]]], [title, description, ...], [[promo], [[[start], [end]]]], [type, ...], ...]."""
    if depth > 40 or not isinstance(node, list):
        return None
    if len(node) >= 4 and isinstance(node[0], list) and node[0] and node[0][0] == eid and isinstance(node[1], list):
        return node
    for child in node:
        hit = _find_event_node(child, eid, depth + 1)
        if hit is not None:
            return hit
    if isinstance(node, list):
        for child in node:
            if isinstance(child, dict):
                for v in child.values():
                    hit = _find_event_node(v, eid, depth + 1)
                    if hit is not None:
                        return hit
    return None


def _at(node: Any, *path) -> Any:
    for p in path:
        if isinstance(node, list) and isinstance(p, int) and -len(node) <= p < len(node):
            node = node[p]
        else:
            return None
    return node


def play_kind(label: str) -> str:
    k = re.sub(r"[^a-z]+", "_", (label or "").lower()).strip("_")
    return {"event": "event", "offer": "offer", "major_update": "major_update", "crossover": "crossover", "new_season": "new_season",
            "pre_registration_offer": "pre_registration", "pre_registration": "pre_registration", "special_event": "special_event",
            "limited_time_event": "event", "update": "major_update", "sale": "offer"}.get(k, "other" if k else "event")


def parse_play_event(page_html: str, eid: str) -> Optional[dict]:
    for blob in _data_blobs(page_html):
        n = _find_event_node(blob, eid)
        if n is None:
            continue
        title, desc = _at(n, 1, 0), _at(n, 1, 1)
        if not isinstance(title, str) or not title:
            return None
        label = _at(n, 3, 0) if isinstance(_at(n, 3, 0), str) else ""
        img = _at(n, 4, 0, 3, 2)
        kind = play_kind(label)
        return {"external_id": eid, "kind": kind, "kind_label": (label or KIND_LABELS.get(kind, "")).title()[:40], "title": title[:300], "subtitle": "",
                "description": (desc if isinstance(desc, str) else "")[:4000], "promo_start_at": _ts(_at(n, 2, 0, 0)),
                "start_at": _ts(_at(n, 2, 1, 0, 0, 0)), "end_at": _ts(_at(n, 2, 1, 0, 1, 0)),
                "url": f"https://play.google.com/store/apps/eventdetails/{eid}",
                "image_url": img[:500] if isinstance(img, str) and img.startswith("https://") else ""}
    return None


def fetch_play_events(package: str, country: str = "us", known: Optional[Dict[str, dict]] = None, get: Optional[Callable] = None,
                      max_new: int = 8) -> Optional[List[dict]]:
    """Event IDs from the listing; details are fetched only for events not stored yet (known), at most max_new per game."""
    known = known or {}
    client = None
    if get is None:
        client = httpx.Client(timeout=TIMEOUT, headers={"User-Agent": UA}, follow_redirects=True)
        get = lambda url, params: client.get(url, params=params)
    try:
        r = get("https://play.google.com/store/apps/details", {"id": package, "hl": "en", "gl": country})
        if r.status_code == 404:
            return None
        r.raise_for_status()
        out = []
        new = 0
        for eid in play_event_ids(r.text):
            if eid in known:
                out.append(known[eid])
                continue
            if new >= max_new:
                continue
            new += 1
            d = get(f"https://play.google.com/store/apps/eventdetails/{eid}", {"hl": "en", "gl": country})
            if d.status_code != 200:
                continue
            ev = parse_play_event(d.text, eid)
            if ev:
                out.append(ev)
        return out
    finally:
        if client is not None:
            client.close()
