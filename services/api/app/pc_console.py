"""PC & Console public store data: Steam charts, Xbox store browse lists, PlayStation store category grid.

Every value here is observed from the stores' own public web endpoints (the ones their store pages call). Requests carry
an honest client name and only the protocol headers the endpoints require (a correlation id for Xbox, a JSON content
type and store locale for PlayStation). Ranks are the stores' own orderings; no counts are invented.

Sales and revenue for PC games are *estimated* elsewhere (review-multiplier band) and labelled so.
"""
from __future__ import annotations

import base64
import json
import time
import uuid
from typing import Any, Callable, Dict, List, Optional

import httpx

UA = "EshvynIntelligence/1.0 (+store chart snapshots)"

STEAM_CHARTS = {"most_played": "Most played (daily peak players)", "top_sellers": "Top sellers (weekly, by revenue)"}
XBOX_CHARTS = {"most_popular": "Most popular", "most_wishlisted": "Most wishlisted"}
PS_CHARTS = {"best_selling": "Best selling (last 30 days)", "most_downloaded": "Most downloaded (last 30 days)"}
CHARTS = {"steam": STEAM_CHARTS, "xbox": XBOX_CHARTS, "playstation": PS_CHARTS}
STORE_LABELS = {"steam": "Steam", "xbox": "Xbox", "playstation": "PlayStation"}

_XBOX_SORT = {"most_popular": "MostPopular desc", "most_wishlisted": "WishlistCountTotal desc"}
_PS_SORT = {"best_selling": "sales30", "most_downloaded": "downloads30"}
PS_ALL_GAMES = "28c9c2b2-cecc-415c-9a08-482a605cb104"
PS_GRID_HASH = "4ce7d410a4db2c8b635a48c1dcec375906ff63b19dadd87e073f8fd0c0481d35"


class Fetcher:
    """Small polite HTTP helper: one request per `gap` seconds, JSON only, honest user agent."""

    def __init__(self, client: Optional[httpx.Client] = None, gap: float = 1.0):
        self.client = client or httpx.Client(timeout=25, headers={"User-Agent": UA, "Accept-Language": "en-US"})
        self.gap, self._last, self.requests = gap, 0.0, 0

    def _wait(self):
        d = time.monotonic() - self._last
        if d < self.gap:
            time.sleep(self.gap - d)
        self._last = time.monotonic()

    def get(self, url: str, params: Optional[dict] = None, headers: Optional[dict] = None) -> Any:
        self._wait(); self.requests += 1
        r = self.client.get(url, params=params, headers=headers)
        r.raise_for_status()
        return r.json()

    def post(self, url: str, params: Optional[dict] = None, body: Any = None, headers: Optional[dict] = None) -> Any:
        self._wait(); self.requests += 1
        r = self.client.post(url, params=params, json=body, headers=headers)
        r.raise_for_status()
        return r.json()


# ---------------------------------------------------------------- Steam
def parse_steam_most_played(data: dict) -> List[dict]:
    ranks = ((data or {}).get("response") or {}).get("ranks") or []
    return [{"rank": int(r["rank"]), "product_id": str(r["appid"]), "name": "",
             "extra": {"peak_in_game": r.get("peak_in_game"), "last_week_rank": r.get("last_week_rank")}}
            for r in ranks if r.get("appid") and r.get("rank")]


def parse_steam_top_sellers(data: dict) -> List[dict]:
    resp = (data or {}).get("response") or {}
    out = []
    for r in resp.get("ranks") or []:
        it = r.get("item") or {}
        appid = r.get("appid") or it.get("appid") or it.get("id")
        if not appid or not r.get("rank"):
            continue
        bpo = it.get("best_purchase_option") or {}
        price = bpo.get("final_price_in_cents")
        out.append({"rank": int(r["rank"]), "product_id": str(appid), "name": it.get("name") or "",
                    "extra": {"last_week_rank": r.get("last_week_rank"),
                              "price": int(price) / 100.0 if price is not None else None,
                              "discount_pct": bpo.get("discount_pct"),
                              "week_start": resp.get("start_date")}})
    return out


def fetch_steam_chart(chart: str, f: Fetcher, limit: int = 100) -> List[dict]:
    if chart == "most_played":
        return parse_steam_most_played(f.get("https://api.steampowered.com/ISteamChartsService/GetMostPlayedGames/v1/"))[:limit]
    q = {"country_code": "US", "context": {"language": "english", "country_code": "US"}, "page_count": limit,
         "data_request": {"include_basic_info": True}}
    return parse_steam_top_sellers(f.get("https://api.steampowered.com/IStoreTopSellersService/GetWeeklyTopSellers/v1/",
                                         {"input_json": json.dumps(q)}))[:limit]


# ---------------------------------------------------------------- Xbox
def _xbox_price(p: dict):
    for sku in ((p.get("specificPrices") or {}).get("purchaseable") or []):
        lp, price = sku.get("listPrice"), sku.get("msrp")
        if lp is not None:
            return float(lp), float(price) if price is not None else float(lp), sku.get("currency") or "USD"
    return None, None, ""


def parse_xbox_product(p: dict) -> Optional[dict]:
    pid = p.get("productId")
    if not pid or not p.get("title"):
        return None
    price, list_price, cur = _xbox_price(p)
    imgs = p.get("images") or {}
    img = ((imgs.get("boxArt") or imgs.get("poster") or {}).get("url")) or ""
    cr = p.get("contentRating") or {}
    return {"product_id": pid, "name": p["title"], "developer": p.get("developerName") or "",
            "publisher": p.get("publisherName") or "", "genres": list(p.get("categories") or [])[:6],
            "platforms": list(p.get("availableOn") or []), "release_date": (p.get("releaseDate") or "")[:10],
            "rating": p.get("averageRating") or None, "rating_count": p.get("ratingCount"),
            "price": price, "list_price": list_price, "currency": cur,
            "content_rating": f"{cr.get('boardName', '')} {cr.get('rating', '')}".strip()[:40],
            "image_url": img, "url": f"https://www.xbox.com/en-US/games/store/x/{pid}"}


def fetch_xbox_chart(chart: str, f: Fetcher, limit: int = 100) -> List[dict]:
    flt = base64.b64encode(json.dumps({"orderby": {"id": "orderby", "choices": [{"id": _XBOX_SORT[chart]}]}}).encode()).decode()
    body = {"Filters": flt, "ReturnFilters": False, "ChannelKeyToBeUsedInResponse": "BROWSE_CHANNELID=_FILTERS=", "ChannelId": ""}
    out: List[dict] = []
    while len(out) < limit:
        data = f.post("https://emerald.xboxservices.com/xboxcomfd/browse", {"locale": "en-US"}, body,
                      {"x-ms-api-version": "1.1", "MS-CV": uuid.uuid4().hex[:16] + ".1"})
        products = {p.get("productId"): p for p in data.get("productSummaries") or []}
        ch = next(iter((data.get("channels") or {}).values()), {}) or {}
        order = [x.get("productId") for x in ch.get("products") or []] or list(products)
        page = [parse_xbox_product(products[i]) for i in order if i in products]
        page = [p for p in page if p]
        if not page:
            break
        for p in page:
            out.append({"rank": len(out) + 1, "product_id": p["product_id"], "name": p["name"], "extra": {}, "product": p})
        ct = ch.get("encodedCT")
        if not ct:
            break
        body = {**body, "EncodedCT": ct}
    return out[:limit]


# ---------------------------------------------------------------- PlayStation
def parse_ps_concept(c: dict) -> Optional[dict]:
    if not c.get("id") or not c.get("name"):
        return None
    media = {m.get("role"): m.get("url") for m in c.get("media") or [] if m.get("type") == "IMAGE"}
    img = media.get("MASTER") or media.get("GAMEHUB_COVER_ART") or media.get("PORTRAIT_BANNER") or ""
    return {"product_id": str(c["id"]), "name": c["name"], "developer": "", "publisher": "", "genres": [], "platforms": [],
            "release_date": "", "rating": None, "rating_count": None, "price": None, "list_price": None, "currency": "",
            "content_rating": "", "image_url": img, "url": f"https://store.playstation.com/en-us/concept/{c['id']}"}


def fetch_ps_chart(chart: str, f: Fetcher, limit: int = 100) -> List[dict]:
    out: List[dict] = []
    size = 50
    while len(out) < limit:
        v = {"id": PS_ALL_GAMES, "pageArgs": {"size": size, "offset": len(out)},
             "sortBy": {"name": _PS_SORT[chart], "isAscending": False}, "filterBy": [], "facetOptions": []}
        e = {"persistedQuery": {"version": 1, "sha256Hash": PS_GRID_HASH}}
        data = f.get("https://web.np.playstation.com/api/graphql/v1/op",
                     {"operationName": "categoryGridRetrieve", "variables": json.dumps(v), "extensions": json.dumps(e)},
                     {"x-psn-store-locale-override": "en-US", "content-type": "application/json"})
        grid = ((data or {}).get("data") or {}).get("categoryGridRetrieve") or {}
        page = [p for p in (parse_ps_concept(c) for c in grid.get("concepts") or []) if p]
        if not page:
            break
        for p in page:
            out.append({"rank": len(out) + 1, "product_id": p["product_id"], "name": p["name"], "extra": {}, "product": p})
        if (grid.get("pageInfo") or {}).get("isLast"):
            break
    return out[:limit]


FETCHERS: Dict[str, Callable[[str, Fetcher, int], List[dict]]] = {
    "steam": fetch_steam_chart, "xbox": fetch_xbox_chart, "playstation": fetch_ps_chart}


# ---------------------------------------------------------------- estimates (labelled "estimated")
# Review-multiplier ("Boxleiter") method: lifetime units ≈ Steam reviews × multiplier. Published analyses of games with
# known sales put the multiplier mostly between ~20 and ~60, around 30 for recent releases. We show that band, never one
# number, and say how it was made.
UNITS_PER_REVIEW = {"low": 20, "mid": 30, "high": 60}
STEAM_NET_SHARE = 0.70   # Steam keeps 30% of gross (lower tiers above $10M/$50M are ignored here)


def sales_band(reviews: Optional[int], price: Optional[float], is_free: bool) -> Optional[dict]:
    if not reviews or is_free:
        return None
    units = {k: int(reviews * m) for k, m in UNITS_PER_REVIEW.items()}
    out: Dict[str, Any] = {"units_low": units["low"], "units_mid": units["mid"], "units_high": units["high"]}
    if price:
        # Lifetime revenue is lower than units × today's price (discounts, regional prices, refunds): we use 60% of the
        # current price as the average realised price, a common rule of thumb, and say so.
        avg = price * 0.6
        for k in ("low", "mid", "high"):
            out[f"gross_{k}"] = round(units[k] * avg)
            out[f"net_{k}"] = round(units[k] * avg * STEAM_NET_SHARE)
        out["avg_price_used"] = round(avg, 2)
    return out
