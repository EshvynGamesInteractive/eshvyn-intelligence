"""Store Intelligence data: editorial featuring, per-country performance and daily market snapshots.

Sources (public, no sign-in):
- App Store Today page (apps.apple.com/{cc}/iphone/today): the server-rendered JSON lists every Today card
  (story title, heading such as "GAMES WE LOVE", kind) and the app lockups inside it.
- Google Play Games / Apps home (play.google.com/store/games|apps?gl=XX): featured clusters ("Big deals in great
  games", "Be the first to play"...) and the apps in each.
- iTunes Lookup per storefront and Google Play's web RPC per country (gl): local rating counts, local release date,
  local chart badge, availability.
"""
from __future__ import annotations

import concurrent.futures as cf
import datetime as dt
import html as htmlmod
import json
import re
import time
from typing import Any, Dict, List, Optional

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (App, AppgazersEstimate, AppSnapshot, FeaturedPlacement, MarketSnapshot, PlayListing,
                        RankSnapshot)

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
_cache: Dict[str, tuple] = {}


def _cached(key, ttl, fn):
    hit = _cache.get(key)
    if hit and hit[0] > time.time():
        return hit[1]
    v = fn()
    _cache[key] = (time.time() + ttl, v)
    return v


# ------------------------------------------------------------------ featuring: App Store Today
def _lockups(node, out):
    if isinstance(node, dict):
        if node.get("$kind") == "Lockup" and node.get("adamId") and node.get("title"):
            out.append((str(node["adamId"]), str(node["title"])))
        for v in node.values():
            _lockups(v, out)
    elif isinstance(node, list):
        for v in node:
            _lockups(v, out)
    return out


def parse_apple_today(page: str) -> List[dict]:
    """Today cards → [{section, label, kind, url, apps: [(adamId, name)]}] in page order."""
    m = re.search(r'<script[^>]*id="serialized-server-data"[^>]*>(.*?)</script>', page, re.S)
    if not m:
        return []
    data = json.loads(m.group(1))
    try:
        shelves = data["data"][0]["data"]["shelves"]
    except (KeyError, IndexError, TypeError):
        return []
    cards = []
    for shelf in shelves:
        if shelf.get("contentType") != "todayCard":
            continue
        for c in shelf.get("items") or []:
            apps = list(dict.fromkeys(_lockups(c, [])))
            if not apps:
                continue
            title = re.sub(r"<br\s*/?>", " ", str(c.get("title") or "")).replace(" ", " ").strip()
            title = re.sub(r"\s+", " ", title)
            click = c.get("clickAction") or {}
            cards.append({"section": title or str(c.get("shortTitle") or ""), "label": (c.get("heading") or "").strip(),
                          "kind": (c.get("media") or {}).get("kind") or "", "url": click.get("pageUrl") or click.get("url") or "",
                          "apps": apps})
    return cards


# ------------------------------------------------------------------ featuring: Google Play home clusters
def parse_play_home(page: str) -> List[dict]:
    body = re.sub(r"<script.*?</script>", "", page, flags=re.S)
    out = []
    for sec in re.split(r"<section", body)[1:]:
        heads = [htmlmod.unescape(h).strip() for h in re.findall(r">([^<>]{3,80})</(?:span|div|h2)>", sec)[:2]]
        pkgs = list(dict.fromkeys(re.findall(r"/store/apps/details\?id=([\w.]+)", sec)))
        if not heads or not pkgs:
            continue
        names = {}
        for pkg in pkgs:  # app title sits in the link's aria-label or the first text after it
            m = re.search(r'details\?id=' + re.escape(pkg) + r'[^>]*aria-label="([^"]+)"', sec)
            if m:
                names[pkg] = htmlmod.unescape(m.group(1)).split(" Rated ")[0].strip()
        # A subtitle sits before the first app link; text after it is an app title, not a section label.
        first_link = sec.find("details?id=")
        label = heads[1] if len(heads) > 1 and heads[1] != heads[0] else ""
        if label and sec.find(">" + htmlmod.escape(label, quote=False) + "<") > first_link >= 0:
            label = ""
        out.append({"section": heads[0], "label": label,
                    "kind": "cluster", "url": "", "apps": [(p, names.get(p, "")) for p in pkgs]})
    return out


def fetch_featuring(store: str, country: str, surface: str) -> List[dict]:
    cc = country.lower()
    with httpx.Client(timeout=25, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"}, follow_redirects=True) as c:
        if store == "ios":
            r = c.get(f"https://apps.apple.com/{cc}/iphone/today")
            r.raise_for_status()
            return parse_apple_today(r.text)
        r = c.get(f"https://play.google.com/store/{'games' if surface == 'games' else 'apps'}", params={"hl": "en", "gl": cc.upper()})
        r.raise_for_status()
        return parse_play_home(r.text)


SURFACES = [("ios", "today"), ("google_play", "games"), ("google_play", "apps")]


def capture_featuring(db: Session, countries=("us", "pk")) -> dict:
    """Store today's editorial placements (idempotent per store/country/surface/day) and link known apps."""
    today = dt.date.today()
    counts, errors = {}, []
    for store, surface in SURFACES:
        for cc in countries:
            try:
                cards = fetch_featuring(store, cc, surface)
            except Exception as exc:  # one surface failing must not drop the others
                errors.append(f"{store}/{surface}/{cc}: {exc}")
                continue
            if not cards:
                errors.append(f"{store}/{surface}/{cc}: page format not recognised")
                continue
            db.query(FeaturedPlacement).filter_by(store=store, country=cc, surface=surface, captured_on=today).delete()
            ids = {ext for card in cards for ext, _ in card["apps"]}
            known = dict(db.execute(select(App.external_id, App.id).where(App.store == store, App.external_id.in_(ids))).all())
            n = 0
            for si, card in enumerate(cards, 1):
                for pi, (ext, name) in enumerate(card["apps"], 1):
                    db.add(FeaturedPlacement(store=store, country=cc, surface=surface, captured_on=today,
                                             section=card["section"][:200], label=card["label"][:120], kind=card["kind"][:40],
                                             section_position=si, position=pi, external_id=ext[:300], name=name[:300],
                                             app_id=known.get(ext), url=card["url"][:500]))
                    n += 1
            db.commit()
            counts[f"{store}/{surface}/{cc}"] = n
    _link_unknown_featured(db)
    return {"placements": counts, "errors": errors}


def _link_unknown_featured(db: Session) -> None:
    """Add featured apps Eshvyn hasn't seen yet (iTunes Lookup / Play RPC briefs), then link placements."""
    today = dt.date.today()
    rows = db.execute(select(FeaturedPlacement.store, FeaturedPlacement.external_id, FeaturedPlacement.country)
                      .where(FeaturedPlacement.captured_on == today, FeaturedPlacement.app_id.is_(None)).distinct()).all()
    ios = {}
    play = {}
    for store, ext, cc in rows:
        (ios if store == "ios" else play).setdefault(cc, set()).add(ext)
    try:
        if ios:
            from collectors.apple import AppleLookupProvider
            from app.ingest import apply_lookup
            prov = AppleLookupProvider()
            for cc, ids in ios.items():
                for r in prov.lookup(sorted(ids), cc):
                    apply_lookup(db, r, cc)
                db.commit()
        if play:
            from app import store_details as sd
            from app.play_ingest import apply_brief
            for cc, ids in play.items():
                briefs = sd.play_briefs(sorted(ids), cc)
                for pkg, b in briefs.items():
                    a = db.scalar(select(App).where(App.store == "google_play", App.external_id == pkg))
                    if not a:
                        a = App(store="google_play", external_id=pkg, bundle_id=pkg, name=b.get("title") or pkg,
                                icon_url=b.get("icon") or "", metadata_country=cc,
                                store_url=f"https://play.google.com/store/apps/details?id={pkg}")
                        db.add(a)
                        db.flush()
                    apply_brief(db, a, b, cc)
                db.commit()
    except Exception:
        db.rollback()
    for store in ("ios", "google_play"):
        known = dict(db.execute(select(App.external_id, App.id).where(App.store == store)).all())
        for p in db.scalars(select(FeaturedPlacement).where(FeaturedPlacement.store == store,
                                                             FeaturedPlacement.captured_on == today, FeaturedPlacement.app_id.is_(None))):
            if p.external_id in known:
                p.app_id = known[p.external_id]
    db.commit()


# ------------------------------------------------------------------ country performance
COUNTRIES = ["us", "gb", "ca", "au", "de", "fr", "it", "es", "nl", "se", "br", "mx", "ar", "in", "pk", "bd", "id", "ph",
             "vn", "th", "my", "sg", "jp", "kr", "tw", "tr", "sa", "ae", "eg", "ng", "za", "ru", "pl", "ua"]


def country_performance(app: App) -> Dict[str, Any]:
    return _cached(f"cp|{app.store}|{app.external_id}", 6 * 3600, lambda: _country_performance(app))


def _country_performance(app: App) -> Dict[str, Any]:
    rows: List[dict] = []
    if app.store == "ios":
        def one(cc):
            try:
                r = httpx.get("https://itunes.apple.com/lookup", params={"id": app.external_id, "country": cc},
                              headers={"User-Agent": UA}, timeout=15)
                res = (r.json().get("results") or []) if r.status_code == 200 else None
            except (httpx.HTTPError, ValueError):
                res = None
            if res is None:
                return {"country": cc, "listed": None}
            if not res:
                return {"country": cc, "listed": False}
            x = res[0]
            cnt = x.get("userRatingCount") or 0
            return {"country": cc, "listed": True, "ratings": cnt, "rating": x.get("averageUserRating") if cnt else None,
                    "price": x.get("formattedPrice") or "", "version": x.get("version") or "",
                    "updated": (x.get("currentVersionReleaseDate") or "")[:10]}
        with cf.ThreadPoolExecutor(5) as pool:
            rows = list(pool.map(one, COUNTRIES))
        metric = "ratings"
    else:
        from app import store_details as sd
        F = sd.F
        fields = sorted([F["ratings"], F["released"], F["chart"], F["offers"], F["iap"]])

        def one(cc):
            try:
                with httpx.Client(timeout=20) as client:
                    res = sd._batch([[None, None, [fields], sd._CTX, None, [[app.external_id, 7]]]], "en", cc, client)
            except Exception:
                return {"country": cc, "listed": None}
            read = res.get("1")
            if not callable(read):
                return {"country": cc, "listed": False if read == "not_found" else None}
            ratings, chart = read(F["ratings"]), read(F["chart"])
            price = sd._at(read(F["offers"]), 0, 0, 0, 0, 1, 0)
            return {"country": cc, "listed": True, "reviews": sd._num(sd._at(ratings, 3, 1)),
                    "rating": sd._num(sd._at(ratings, 0, 1)), "released": sd._play_date(read(F["released"])),
                    "chart": f"{sd._text(sd._at(chart, 2))} {sd._text(sd._at(chart, 0))}".strip() if sd._text(sd._at(chart, 2)) else "",
                    "price": sd._text(sd._at(price, 2)) or "Free", "iap": sd._text(sd._at(read(F["iap"]), 0))}
        with cf.ThreadPoolExecutor(6) as pool:
            rows = list(pool.map(one, COUNTRIES))
        metric = "reviews"
    listed = [r for r in rows if r.get("listed")]
    total = sum(r.get(metric) or 0 for r in listed) or 0
    for r in rows:
        r["share"] = (r.get(metric) or 0) / total if total and r.get("listed") else None
    rows.sort(key=lambda r: (r.get("listed") is not True, -(r.get(metric) or 0)))
    return {"rows": rows, "metric": metric, "total": total, "countries_checked": len(COUNTRIES),
            "listed": len(listed), "unlisted": sum(1 for r in rows if r.get("listed") is False),
            "failed": sum(1 for r in rows if r.get("listed") is None), "fetched_at": dt.datetime.utcnow().isoformat() + "Z",
            "source": "iTunes Lookup per storefront" if app.store == "ios" else "Google Play web RPC per country (gl)"}


def chart_ranks_by_country(db: Session, app: App) -> List[dict]:
    """Best rank per collected country/chart in the latest snapshot of each chart."""
    rows = db.execute(select(RankSnapshot.country, RankSnapshot.category_id, RankSnapshot.chart,
                             func.min(RankSnapshot.rank), func.max(RankSnapshot.captured_hour))
                      .where(RankSnapshot.app_id == app.id,
                             RankSnapshot.captured_hour >= dt.datetime.utcnow() - dt.timedelta(days=3))
                      .group_by(RankSnapshot.country, RankSnapshot.category_id, RankSnapshot.chart)).all()
    return [{"country": c, "category_id": g, "chart": ch, "rank": r, "at": t.isoformat()} for c, g, ch, r, t in rows]


# ------------------------------------------------------------------ market snapshots
def top_chart_app_ids(db: Session, store: str, country: str, day: Optional[dt.date] = None) -> List[int]:
    """Union of apps in the latest top free/paid/grossing charts (all collected categories) on or before `day`."""
    end = dt.datetime.combine((day or dt.date.today()) + dt.timedelta(days=1), dt.time())
    latest = db.scalar(select(func.max(RankSnapshot.captured_hour)).where(
        RankSnapshot.store == store, RankSnapshot.country == country, RankSnapshot.captured_hour < end))
    if not latest:
        return []
    day_start = dt.datetime.combine(latest.date(), dt.time())
    return list(db.scalars(select(RankSnapshot.app_id).where(
        RankSnapshot.store == store, RankSnapshot.country == country,
        RankSnapshot.captured_hour >= day_start, RankSnapshot.captured_hour < day_start + dt.timedelta(days=1)).distinct()))


def market_rows(db: Session, store: str, country: str, games_only: bool = True) -> List[dict]:
    """Current market by genre: apps in today's charts with AppGazers bands, install counters and rating counts."""
    ids = top_chart_app_ids(db, store, country)
    if not ids:
        return []
    q = select(App).where(App.id.in_(ids))
    if games_only:
        q = q.where(App.is_game.is_(True))
    apps = list(db.scalars(q))
    est = {e.app_id: e for e in db.scalars(select(AppgazersEstimate).where(AppgazersEstimate.app_id.in_([a.id for a in apps])))}
    counters = dict(db.execute(select(PlayListing.app_id, PlayListing.max_installs).where(
        PlayListing.app_id.in_([a.id for a in apps]))).all()) if store == "google_play" else {}
    by: Dict[str, dict] = {}
    for a in apps:
        g = by.setdefault(a.primary_genre or "Other", {"genre": a.primary_genre or "Other", "apps": 0, "apps_estimated": 0,
                                                       "est_revenue": 0.0, "est_downloads": 0.0, "installs_counter": 0.0,
                                                       "ratings_total": 0.0, "top_apps": []})
        g["apps"] += 1
        e = est.get(a.id)
        if e and e.status in ("estimated", "below_floor"):
            g["apps_estimated"] += 1
            g["est_revenue"] += e.revenue_mid or 0
            g["est_downloads"] += e.downloads_mid or 0
        g["installs_counter"] += counters.get(a.id) or 0
        g["ratings_total"] += a.rating_count or 0
        g["top_apps"].append({"id": a.id, "name": a.name, "icon_url": a.icon_url,
                              "revenue": (e.revenue_mid or 0) if e else 0, "revenue_display": e.revenue_display if e else ""})
    out = []
    for g in by.values():
        g["top_apps"] = sorted(g["top_apps"], key=lambda x: -x["revenue"])[:3]
        out.append(g)
    return sorted(out, key=lambda g: -g["est_revenue"])


def capture_market(db: Session, countries=("us", "pk")) -> int:
    """Write today's market snapshot per store/country/genre (idempotent per day)."""
    today = dt.date.today()
    n = 0
    for store in ("google_play", "ios"):
        for cc in countries:
            rows = market_rows(db, store, cc)
            if not rows:
                continue
            db.query(MarketSnapshot).filter_by(day=today, store=store, country=cc).delete()
            for g in rows:
                db.add(MarketSnapshot(day=today, store=store, country=cc, genre=g["genre"][:100], apps=g["apps"],
                                      apps_estimated=g["apps_estimated"], est_revenue=g["est_revenue"],
                                      est_downloads=g["est_downloads"],
                                      installs_counter=g["installs_counter"] if store == "google_play" else None,
                                      ratings_total=g["ratings_total"]))
                n += 1
            db.commit()
    return n


def observed_growth(db: Session, store: str, country: str, days: int = 30) -> Dict[str, dict]:
    """Per genre, from daily app snapshots of today's chart apps: Play installs gained / iOS ratings gained per day."""
    ids = top_chart_app_ids(db, store, country)
    if not ids:
        return {}
    since = dt.date.today() - dt.timedelta(days=days)
    genre = dict(db.execute(select(App.id, App.primary_genre).where(App.id.in_(ids), App.is_game.is_(True))).all())
    col = AppSnapshot.max_installs if store == "google_play" else AppSnapshot.rating_count
    rows = db.execute(select(AppSnapshot.app_id, AppSnapshot.captured_on, func.max(col))
                      .where(AppSnapshot.app_id.in_(list(genre)), AppSnapshot.captured_on >= since, col.isnot(None),
                             *( [AppSnapshot.country == country] if store == "ios" else []))
                      .group_by(AppSnapshot.app_id, AppSnapshot.captured_on)).all()
    series: Dict[int, List[tuple]] = {}
    for app_id, day, v in rows:
        series.setdefault(app_id, []).append((day, v))
    out: Dict[str, dict] = {}
    for app_id, pts in series.items():
        pts.sort()
        if len(pts) < 2:
            continue
        (d0, v0), (d1, v1) = pts[0], pts[-1]
        span = (d1 - d0).days or 1
        if v1 < v0:  # counter reset / store correction: skip rather than report negative growth
            continue
        g = out.setdefault(genre.get(app_id) or "Other", {"gained": 0, "apps": 0, "days": 0, "from": d0, "to": d1})
        g["gained"] += v1 - v0
        g["apps"] += 1
        g["days"] = max(g["days"], span)
        g["from"], g["to"] = min(g["from"], d0), max(g["to"], d1)
    for g in out.values():
        g["per_day"] = g["gained"] / (g["days"] or 1)
        g["from"], g["to"] = g["from"].isoformat(), g["to"].isoformat()
    return out
