"""Trend Finder logic: Roblox discovery collection, momentum scoring, and Google Play fit rules.

The score is a heuristic ranking of *new* games that are gaining ground now. It is not a forecast: it orders candidates
by observed momentum, freshness, scale and player approval, each shown separately so a person can judge.
"""
from __future__ import annotations

import datetime as dt
import re
import time
import uuid
from typing import Any, Callable, Dict, List, Optional

import httpx

from app.gameiq import tags_for_text

UA = "EshvynIntelligence/1.0 (+trend snapshots)"
ROBLOX_SORTS = ("up-and-coming", "top-trending", "top-playing-now")

WEIGHTS = {"momentum": 0.50, "freshness": 0.20, "scale": 0.20, "approval": 0.10}


# ---------------------------------------------------------------- Roblox (public discovery endpoints)
def parse_roblox_sorts(data: dict, wanted=ROBLOX_SORTS) -> Dict[int, dict]:
    out: Dict[int, dict] = {}
    for s in (data or {}).get("sorts") or []:
        sid = s.get("sortId")
        if sid not in wanted:
            continue
        rank = 0
        for g in s.get("games") or []:
            if g.get("isSponsored") or not g.get("universeId"):
                continue  # paid placements are not a trend signal
            rank += 1
            u = int(g["universeId"])
            row = out.setdefault(u, {"universe_id": u, "root_place_id": g.get("rootPlaceId"), "name": g.get("name") or "",
                                     "genre": g.get("genreL1") or "", "playing": g.get("playerCount"),
                                     "up_votes": g.get("totalUpVotes"), "down_votes": g.get("totalDownVotes"), "sorts": {}})
            row["sorts"][sid] = rank
    return out


def _iso(s: Optional[str]) -> Optional[dt.datetime]:
    if not s:
        return None
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


def fetch_roblox(get: Optional[Callable[[str, dict], Any]] = None, gap: float = 1.0) -> List[dict]:
    """Discovery sorts → details (created, visits, description) → icons. About 6 requests."""
    client = httpx.Client(timeout=25, headers={"User-Agent": UA})

    def _get(url, params):
        time.sleep(gap)
        r = client.get(url, params=params)
        r.raise_for_status()
        return r.json()
    get = get or _get
    games = parse_roblox_sorts(get("https://apis.roblox.com/explore-api/v1/get-sorts",
                                   {"sessionId": str(uuid.uuid4()), "device": "computer", "country": "all"}))
    ids = list(games)
    for i in range(0, len(ids), 50):
        chunk = ",".join(str(x) for x in ids[i:i + 50])
        for d in (get("https://games.roblox.com/v1/games", {"universeIds": chunk}) or {}).get("data") or []:
            g = games.get(int(d.get("id") or 0))
            if not g:
                continue
            g.update({"creator": ((d.get("creator") or {}).get("name") or "")[:200], "description": (d.get("description") or "")[:4000],
                      "created": _iso(d.get("created")), "visits": d.get("visits"), "favorites": d.get("favoritedCount"),
                      "playing": d.get("playing") if d.get("playing") is not None else g.get("playing")})
        for t in (get("https://thumbnails.roblox.com/v1/games/icons", {"universeIds": chunk, "size": "150x150", "format": "Png"}) or {}).get("data") or []:
            g = games.get(int(t.get("targetId") or 0))
            if g and t.get("imageUrl"):
                g["icon_url"] = t["imageUrl"]
    return list(games.values())


# ---------------------------------------------------------------- scoring
def percentiles(values: List[Optional[float]]) -> List[Optional[float]]:
    """0–100 rank of each value among the others (None stays None). Ties share the average rank."""
    known = sorted(v for v in values if v is not None)
    if not known:
        return [None for _ in values]
    out = []
    for v in values:
        if v is None:
            out.append(None)
            continue
        below = sum(1 for k in known if k < v)
        equal = sum(1 for k in known if k == v)
        out.append(round(100 * (below + (equal - 1) / 2) / max(1, len(known) - 1), 1) if len(known) > 1 else 50.0)
    return out


def score(cands: List[dict]) -> List[dict]:
    """Each candidate carries raw signals {momentum, freshness, scale, approval} (bigger = better). Turn them into
    within-source percentiles and a weighted 0–100 score; missing components are left out and the rest re-weighted."""
    comps = list(WEIGHTS)
    pct = {c: percentiles([x["raw"].get(c) for x in cands]) for c in comps}
    for i, x in enumerate(cands):
        parts = {c: pct[c][i] for c in comps}
        have = {c: v for c, v in parts.items() if v is not None}
        w = sum(WEIGHTS[c] for c in have)
        x["components"] = parts
        x["score"] = round(sum(WEIGHTS[c] * v for c, v in have.items()) / w) if w else None
    cands.sort(key=lambda x: -(x["score"] or 0))
    return cands


# ---------------------------------------------------------------- Google Play fit
FIT_RULES = [
    # (label, fit 1–3, model, phrases)
    ("Idle / tycoon", 3, "hybrid", ["idle", "tycoon", "incremental", "clicker", "afk", "earn money", "upgrade your", "simulator"]),
    ("Merge", 3, "hybrid", ["merge"]),
    ("Pet / creature collecting", 3, "iap", ["pets", "pet ", "collect all", "hatch", "eggs", "creatures", "animals"]),
    ("Obby / parkour", 3, "ads", ["obby", "parkour", "obstacle", "climb", "jump"]),
    ("Runner / arcade", 3, "ads", ["runner", "endless", "arcade", "dash", "dodge"]),
    ("Puzzle", 3, "ads", ["puzzle", "match 3", "match-3", "sort", "logic", "brain", "word"]),
    ("Tower defense", 3, "hybrid", ["tower defense", "tower defence", "td "]),
    ("Survivors-like", 3, "hybrid", ["survivors", "bullet heaven", "horde", "roguelite"]),
    ("Casual / party", 3, "ads", ["casual", "party", "minigames", "mini games", "hyper", "asmr"]),
    ("Simulation / life", 2, "hybrid", ["simulation", "life sim", "farming", "cooking", "restaurant", "shop", "store manager", "supermarket"]),
    ("Driving / racing", 2, "hybrid", ["racing", "drive", "driving", "car", "cars", "drift"]),
    ("Co-op horror", 2, "ads", ["horror", "scary", "backrooms", "monster", "escape"]),
    ("RPG / gacha", 2, "iap", ["rpg", "gacha", "summon", "anime", "heroes", "units"]),
    ("Card / deckbuilder", 2, "iap", ["deckbuilder", "deck-builder", "card", "cards"]),
    ("Strategy", 2, "iap", ["strategy", "base building", "colony", "kingdom"]),
    ("Shooter", 2, "hybrid", ["shooter", "shoot", "sniper", "snipe", "fps", "guns"]),
    ("Sandbox / survival", 2, "hybrid", ["sandbox", "survival", "craft", "crafting", "build"]),
    ("Massive multiplayer / open world", 1, "iap", ["massively multiplayer", "mmo", "open world", "open-world"]),
    ("Grand strategy / sim depth", 1, "premium", ["grand strategy", "4x", "rts", "real-time strategy", "flight sim", "city builder", "factory", "automation"]),
    ("Competitive / hardcore", 1, "premium", ["souls", "soulslike", "esports", "tactical shooter", "extraction"]),
]
MODEL_TEXT = {
    "hybrid": "Hybrid-casual: rewarded ads for boosts plus IAP (starter packs, no-ads, VIP)",
    "ads": "Ads-first: interstitials between rounds, rewarded ads for continues, a remove-ads purchase",
    "iap": "IAP-first: progression packs, gacha/collection, battle pass; ads only as rewarded",
    "premium": "Hard to bring to mobile as-is; consider a simplified free-to-play spin-off",
}
_FIT_RX = [(label, fit, model, [re.compile(r"(?<![a-z])" + re.escape(p.strip()) + r"(?![a-z])") for p in phrases])
           for label, fit, model, phrases in FIT_RULES]


def play_fit(name: str, text: str, genres: Optional[List[str]] = None, price: Optional[float] = None) -> dict:
    """How well the game's core idea fits a Google Play free-to-play game, from words in its name, genres and description."""
    blob = " ".join([name or "", " ".join(genres or []), (text or "")[:1500]]).lower()
    hits = []
    for label, fit, model, rxs in _FIT_RX:
        terms = sorted({rx.pattern.replace("(?<![a-z])", "").replace("(?![a-z])", "").replace("\\", "") for rx in rxs if rx.search(blob)})
        if terms:
            hits.append({"label": label, "fit": fit, "model": model, "terms": terms[:4]})
    mech = [t["tag"] for t in tags_for_text(name, text) if t["scheme"] == "mechanic"][:6]
    if not hits:
        return {"fit": None, "label": "Unclear", "genres": [], "model": None, "model_text": "", "reasons": [], "mechanics": mech}
    # Lead with the most specific match: lower-fit hits (open world, hardcore) cap the fit.
    best = max(hits, key=lambda h: (h["fit"], len(h["terms"])))
    fit = min(h["fit"] for h in hits) if any(h["fit"] == 1 for h in hits) else best["fit"]
    reasons = [f"{h['label']}: {', '.join(h['terms'])}" for h in hits[:4]]
    if price and price >= 40 and fit > 2:
        fit = 2   # a $40+ PC/console game is a big production: only a simplified spin-off fits a free mobile game
        reasons.append(f"Big-budget game (${price:.0f}): capped at Medium")
    return {"fit": fit, "label": {3: "High", 2: "Medium", 1: "Low"}[fit], "genres": [h["label"] for h in hits[:3]],
            "model": best["model"] if fit > 1 or best["model"] == "premium" else "premium", "model_text": MODEL_TEXT[best["model"] if fit > 1 else "premium"],
            "reasons": reasons, "mechanics": mech}


STOP = {"the", "a", "an", "of", "and", "for", "in", "on", "to", "game", "games", "edition", "simulator", "online", "new", "free",
        "with", "vs", "my", "your", "upd", "update", "release", "day", "x2", "2x", "beta", "alpha"}


def keyword_for(name: str, fit: Optional[dict] = None) -> str:
    """A search phrase for Google Play: the game's genre phrase if we have one, else its name without brackets and emoji."""
    clean = re.sub(r"\[[^\]]*\]|\([^)]*\)|[^\w\s'&-]", " ", name or "", flags=re.UNICODE)
    words = [w for w in clean.split() if w.lower() not in STOP and not w.isdigit()]
    base = " ".join(words[:4]).strip() or (name or "")[:40]
    return base.lower()[:80]


def days_since(d) -> Optional[int]:
    if d is None:
        return None
    if isinstance(d, dt.datetime):
        d = d.date()
    return max(0, (dt.date.today() - d).days)


def parse_steam_date(s: str) -> Optional[dt.date]:
    s = (s or "").strip()
    for fmt in ("%b %d, %Y", "%d %b, %Y", "%B %d, %Y", "%d %B %Y", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None
