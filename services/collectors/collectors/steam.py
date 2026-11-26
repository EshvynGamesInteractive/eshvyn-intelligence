"""Steam public endpoints (no API key): store search, app details, review summary, current players."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from collectors.base import Provider, ProviderError, ProviderInfo


def normalize_details(appid: int, d: Dict[str, Any]) -> Dict[str, Any]:
    price = d.get("price_overview") or {}
    rel = d.get("release_date") or {}
    return {
        "appid": int(appid), "name": d.get("name", ""), "type": d.get("type", ""),
        "developers": d.get("developers") or [], "publishers": d.get("publishers") or [],
        "genres": [g.get("description") for g in d.get("genres") or [] if g.get("description")],
        "categories": [c.get("description") for c in d.get("categories") or [] if c.get("description")][:20],
        "release_date": rel.get("date", ""), "coming_soon": bool(rel.get("coming_soon")),
        "is_free": bool(d.get("is_free")),
        "price_final": (price.get("final") / 100.0) if price.get("final") is not None else (0.0 if d.get("is_free") else None),
        "currency": price.get("currency", ""), "discount_pct": price.get("discount_percent"),
        "header_image": d.get("header_image", ""), "short_description": d.get("short_description", ""),
        "recommendations": (d.get("recommendations") or {}).get("total"),
    }


class SteamProvider(Provider):
    info = ProviderInfo(
        key="steam_public",
        name="Steam store & Web API (public, no key)",
        kind="observed",
        terms_url="https://store.steampowered.com/subscriber_agreement/",
        notes="Store search, app details, positive recommendations and current concurrent players. "
              "Sales/units and revenue are not public; not estimated.",
    )

    def search(self, term: str, cc: str = "us") -> List[Dict[str, Any]]:
        data = self.get_json("https://store.steampowered.com/api/storesearch/",
                             {"term": term, "l": "english", "cc": cc.upper()}) or {}
        return [{"appid": int(i["id"]), "name": i.get("name", ""), "tiny_image": i.get("tiny_image", ""),
                 "price_final": (i.get("price") or {}).get("final", 0) / 100.0 if i.get("price") else None,
                 "currency": (i.get("price") or {}).get("currency", "")}
                for i in data.get("items", []) if i.get("type") == "app" and i.get("id")]

    def details(self, appid: int, cc: str = "us") -> Optional[Dict[str, Any]]:
        data = self.get_json("https://store.steampowered.com/api/appdetails", {"appids": appid, "cc": cc}) or {}
        node = data.get(str(appid)) or {}
        if not node.get("success"):
            return None
        return normalize_details(appid, node.get("data") or {})

    _reviews_unavailable = False  # set after the endpoint fails once (e.g. redirected), to save requests

    def review_summary(self, appid: int) -> Optional[Dict[str, Any]]:
        if SteamProvider._reviews_unavailable:
            return None
        try:
            data = self.get_json(f"https://store.steampowered.com/appreviews/{appid}",
                                 {"json": 1, "num_per_page": 0, "language": "all", "purchase_type": "all"})
        except ProviderError:
            SteamProvider._reviews_unavailable = True
            return None
        q = (data or {}).get("query_summary") if isinstance(data, dict) else None
        if not q or "total_reviews" not in q:
            SteamProvider._reviews_unavailable = True
            return None
        return {"total": q.get("total_reviews"), "positive": q.get("total_positive"),
                "score_desc": q.get("review_score_desc", "")}

    def current_players(self, appid: int) -> Optional[int]:
        data = self.get_json("https://api.steampowered.com/ISteamUserStats/GetNumberOfCurrentPlayers/v1/",
                             {"appid": appid}) or {}
        r = data.get("response") or {}
        return r.get("player_count") if r.get("result") == 1 else None
