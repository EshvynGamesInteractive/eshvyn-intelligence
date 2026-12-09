"""Official public ad libraries beyond Google: Meta Ad Library API and TikTok Commercial Content Library API.

Both are transparency archives run by the networks themselves (provenance: observed). Each user saves their own
credentials in the app (encrypted at rest, see secret_box.py), and both cover commercial ads shown in the EU (Meta: "Ads that did not reach any
location in the EU will only return if they are about social issues, elections or politics"; TikTok: supported
countries are European). Nothing here is an estimate: no spend, impressions or installs exist in these libraries.

References (checked 2026-12-08):
  https://developers.facebook.com/docs/graph-api/reference/ads_archive/   (v27.0)
  https://developers.facebook.com/docs/graph-api/reference/archived-ad/
  https://developers.tiktok.com/docs/en/commercial-content-api-query-ads
  https://developers.tiktok.com/docs/en/commercial-content-api-getting-started
"""
from __future__ import annotations

import datetime as dt
import re
import time
from typing import Callable, Dict, List, Optional

import httpx

META_VERSION = "v27.0"
META_URL = f"https://graph.facebook.com/{META_VERSION}/ads_archive"
META_FIELDS = ",".join(["id", "page_id", "page_name", "ad_creation_time", "ad_delivery_start_time", "ad_delivery_stop_time",
                        "ad_creative_bodies", "ad_creative_link_titles", "publisher_platforms", "languages", "eu_total_reach"])
TIKTOK_TOKEN_URL = "https://open.tiktokapis.com/v2/oauth/token/"
TIKTOK_QUERY_URL = "https://open.tiktokapis.com/v2/research/adlib/ad/query/"
TIKTOK_FIELDS = ",".join(["ad.id", "ad.first_shown_date", "ad.last_shown_date", "ad.status", "ad.videos", "ad.image_urls",
                          "ad.reach", "advertiser.business_id", "advertiser.business_name"])

NETWORKS = {"meta": "Meta", "tiktok": "TikTok"}


class LibraryError(Exception):
    """Anything that should stop this network's run (bad credentials, rate limit); the message is user-facing."""

    def __init__(self, message: str, kind: str = "error"):
        super().__init__(message)
        self.kind = kind          # auth | rate_limited | error


# ------------------------------------------------------------------ name matching
SUFFIXES = {"inc", "ltd", "llc", "limited", "pte", "co", "corp", "corporation", "gmbh", "sa", "sas", "srl", "ab", "oy", "bv",
            "plc", "sl", "kft", "as", "spa", "ag", "pty", "jsc", "company", "the"}
GENERIC = {"games", "game", "studio", "studios", "mobile", "entertainment", "interactive", "apps", "app", "digital", "media",
           "publishing", "group", "global", "technology", "technologies", "tech", "software", "labs", "play", "online"}


def tokens(name: str) -> List[str]:
    return [t for t in re.sub(r"[^0-9a-z]+", " ", (name or "").lower()).split() if t not in SUFFIXES]


def names_match(studio: str, advertiser: str) -> bool:
    """Same company name, ignoring legal suffixes; or every word of the shorter name inside the longer one when the
    shorter name has a distinctive word (so 'Dream Games' matches 'Dream Games Publishing' but 'Games' matches nothing)."""
    a, b = tokens(studio), tokens(advertiser)
    if not a or not b:
        return False
    if a == b:
        return True
    short, long_ = (a, b) if len(a) <= len(b) else (b, a)
    distinctive = [t for t in short if t not in GENERIC and len(t) >= 4]
    return bool(distinctive) and all(t in long_ for t in short)


# ------------------------------------------------------------------ Meta
def _date(v) -> Optional[str]:
    s = str(v or "")
    if re.fullmatch(r"\d{8}", s):
        s = f"{s[:4]}-{s[4:6]}-{s[6:]}"
    try:
        return dt.date.fromisoformat(s[:10]).isoformat()
    except ValueError:
        return None


def meta_search(token: str, query: str, get: Callable = None, pages: int = 2, today: Optional[dt.date] = None,
                media=("VIDEO", "IMAGE"), limit: int = 50) -> List[dict]:
    """Ads in Meta's library found by keyword. Two passes (video, image) because the API returns no media type field."""
    get = get or httpx.get
    today = today or dt.date.today()
    out: Dict[str, dict] = {}
    for media in media:
        params = {"search_terms": query[:100], "search_type": "KEYWORD_EXACT_PHRASE", "ad_type": "ALL",
                  "ad_reached_countries": "['ALL']", "ad_active_status": "ALL", "media_type": media,
                  "ad_delivery_date_min": (today - dt.timedelta(days=365)).isoformat(),
                  "fields": META_FIELDS, "limit": limit, "access_token": token}
        url: Optional[str] = META_URL
        for _ in range(pages):
            if not url:
                break
            r = get(url, params=params, timeout=30)
            body = r.json() if r.content else {}
            err = body.get("error") if isinstance(body, dict) else None
            if err or r.status_code >= 400:
                code = (err or {}).get("code")
                if code == 190 or r.status_code == 401:
                    raise LibraryError("Meta access token is invalid or expired. Generate a new one and save it again.", "auth")
                if code in (4, 17, 613, 80004) or r.status_code == 429:
                    raise LibraryError("Meta Ad Library rate limit reached; the next run continues.", "rate_limited")
                if code == 10 or "permission" in str((err or {}).get("message", "")).lower():
                    raise LibraryError("This Meta token has no Ad Library API access. Confirm your identity at facebook.com/ads/library/api.", "auth")
                raise LibraryError(f"Meta Ad Library error: {(err or {}).get('message', r.status_code)}")
            for ad in body.get("data", []):
                start = _date(ad.get("ad_delivery_start_time")) or _date(ad.get("ad_creation_time"))
                if not ad.get("id") or not start:
                    continue
                stop = _date(ad.get("ad_delivery_stop_time"))
                bodies = [b for b in ad.get("ad_creative_bodies") or [] if b]
                titles = [t for t in ad.get("ad_creative_link_titles") or [] if t]
                out[str(ad["id"])] = {
                    "id": str(ad["id"]), "network": "Meta", "advertiser": ad.get("page_name") or "", "advertiser_id": str(ad.get("page_id") or ""),
                    "format": "video" if media == "VIDEO" else "image",
                    # Public Ad Library page. ad_snapshot_url is not stored: it embeds the access token.
                    "url": f"https://www.facebook.com/ads/library/?id={ad['id']}",
                    "first": start, "last": min(stop, today.isoformat()) if stop else today.isoformat(), "active": not stop or stop >= today.isoformat(),
                    "messaging": bodies[0] if bodies else "", "headline": titles[0] if titles else "",
                    "platforms": [p.title().replace("_", " ") for p in ad.get("publisher_platforms") or []],
                    "reach": ad.get("eu_total_reach"), "reach_label": "EU reach", "image": "", "video": "",
                }
            url = (body.get("paging") or {}).get("next")
            params = None          # the "next" URL already carries every parameter
            time.sleep(0.5) if get is httpx.get else None
    return list(out.values())


def meta_check(token: str, get: Callable = None) -> None:
    """One small request to confirm the token works for the Ad Library API (raises LibraryError otherwise)."""
    meta_search(token, "game", get=get, pages=1, media=("VIDEO",), limit=1)


# ------------------------------------------------------------------ TikTok
def tiktok_token(client_key: str, client_secret: str, post: Callable = None) -> str:
    post = post or httpx.post
    r = post(TIKTOK_TOKEN_URL, data={"client_key": client_key, "client_secret": client_secret, "grant_type": "client_credentials"},
             headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=30)
    body = r.json() if r.content else {}
    if r.status_code >= 400 or not body.get("access_token"):
        raise LibraryError("TikTok rejected the client key/secret. Copy them again from your approved Commercial Content API "
                           "research project.", "auth")
    return body["access_token"]


def tiktok_search(token: str, query: str, post: Callable = None, pages: int = 3, today: Optional[dt.date] = None) -> List[dict]:
    post = post or httpx.post
    today = today or dt.date.today()
    body = {"filters": {"ad_published_date_range": {"min": (today - dt.timedelta(days=364)).strftime("%Y%m%d"),
                                                      "max": today.strftime("%Y%m%d")}},
            "search_term": query[:50], "max_count": 10}
    out: Dict[str, dict] = {}
    for _ in range(pages):
        r = post(TIKTOK_QUERY_URL, params={"fields": TIKTOK_FIELDS}, json=body, timeout=30,
                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
        data = r.json() if r.content else {}
        err = data.get("error") or {}
        code = str(err.get("code") or ("ok" if r.status_code < 400 else r.status_code))
        if code != "ok":
            if r.status_code == 401 or "token" in code:
                raise LibraryError("TikTok access token was refused. Check that the research project is approved.", "auth")
            if r.status_code == 429 or "rate" in code or "quota" in code:
                raise LibraryError("TikTok Commercial Content API daily limit reached; the next run continues.", "rate_limited")
            raise LibraryError(f"TikTok library error: {err.get('message') or code}")
        d = data.get("data") or {}
        for item in d.get("ads") or []:
            ad, adv = item.get("ad") or {}, item.get("advertiser") or {}
            first, last = _date(ad.get("first_shown_date")), _date(ad.get("last_shown_date"))
            if not ad.get("id") or not first:
                continue
            videos = [v.get("url") for v in ad.get("videos") or [] if v.get("url")]
            images = [u for u in ad.get("image_urls") or [] if u]
            reach = ad.get("reach") or {}
            out[str(ad["id"])] = {
                "id": str(ad["id"]), "network": "TikTok", "advertiser": adv.get("business_name") or "",
                "advertiser_id": str(adv.get("business_id") or adv.get("buisness_id") or ""),   # the docs' example spells it both ways
                "format": "video" if videos else "image" if images else "text",
                "url": f"https://library.tiktok.com/ads/detail/?ad_id={ad['id']}",
                "first": first, "last": min(last or today.isoformat(), today.isoformat()), "active": str(ad.get("status", "")).lower() == "active",
                "messaging": "", "headline": "", "platforms": ["TikTok"],
                "reach": reach.get("unique_users_seen") or reach.get("unique_user_seen"), "reach_label": "Unique users seen",
                # Signed CDN links that expire; kept for the preview while valid, never re-hosted.
                "image": images[0] if images else "", "video": videos[0] if videos else "",
            }
        if str(d.get("has_more")).lower() != "true" or not d.get("search_id"):
            break
        body = {**body, "search_id": d["search_id"]}
        time.sleep(0.5) if post is httpx.post else None
    return list(out.values())
