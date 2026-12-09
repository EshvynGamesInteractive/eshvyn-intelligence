"""PC & Console Intelligence: daily public chart snapshots (Steam, Xbox, PlayStation), console catalog, review-based
sales estimate bands, Steamworks imports for a team's own games, and rankings / genre / market aggregates."""
from __future__ import annotations

import csv
import datetime as dt
import io
import logging
import re
from collections import Counter, defaultdict
from statistics import median
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app import pc_console as pc
from app.db import get_db
from app.ingest import _finish_job, _start_job
from app.models import (AuditLog, ConsoleProduct, DataSource, PlatformChartEntry, SteamGame, SteamworksDaily, TrackedSteamGame, User,
                        utcnow)
from app.security import current_user, require_role

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/pc", tags=["pc-console"])

OBS_NOTE = "Observed daily from the stores' public chart pages, from the first collection day on."


# ---------------------------------------------------------------- collection
def _upsert_product(db: Session, store: str, p: dict) -> ConsoleProduct:
    row = db.scalar(select(ConsoleProduct).where(ConsoleProduct.store == store, ConsoleProduct.product_id == p["product_id"]))
    if not row:
        row = ConsoleProduct(store=store, product_id=p["product_id"], first_seen=utcnow())
        db.add(row)
    for k, v in p.items():
        if k == "product_id":
            continue
        if v in (None, "", []) and getattr(row, k, None) not in (None, "", []):
            continue  # PlayStation lists carry fewer fields: keep what another source filled
        setattr(row, k, v)
    row.last_seen = utcnow()
    return row


def _enrich_steam(db: Session, appids: List[int], limit: int) -> int:
    """Store details for chart games we have never enriched (or not in a week): name, genres, developer, price, reviews."""
    from app.routers.steam import refresh_game
    from collectors.steam import SteamProvider
    week_ago = utcnow() - dt.timedelta(days=7)
    have = {g.appid: g for g in db.scalars(select(SteamGame).where(SteamGame.appid.in_(appids)))}
    todo = []
    for a in appids:
        g = have.get(a)
        if not g:
            g = SteamGame(appid=a, name=str(a))
            db.add(g)
            db.flush()
            have[a] = g
        if not g.enriched_at or g.enriched_at < week_ago:
            todo.append(g)
    db.commit()
    p, done, fails = SteamProvider(per_second=1.0), 0, 0
    for g in todo[:limit]:
        try:
            refresh_game(db, g, p)
            done += 1
            fails = 0
        except Exception as exc:  # one bad app should not stop the run
            db.rollback()
            fails += 1
            log.info("steam enrich %s: %s", g.appid, exc)
            if fails >= 5:
                break
    return done


def collect_charts(db: Session, force: bool = False, limit: int = 100, enrich_limit: int = 60,
                   fetcher: Optional[pc.Fetcher] = None, fetchers: Optional[dict] = None, enrich: bool = True) -> dict:
    today = dt.date.today()
    f = fetcher or pc.Fetcher(gap=1.0)
    fns = fetchers or pc.FETCHERS
    if not db.get(DataSource, "pc_console_charts"):
        db.add(DataSource(key="pc_console_charts", name="Steam, Xbox and PlayStation public store charts", kind="observed",
                          status="active", terms_url="", notes="Daily chart snapshots from the stores' public web endpoints."))
        db.commit()
    job = _start_job(db, "pc_console_charts", "pc_console_charts", {"force": force})
    out, errors, written = {}, [], 0
    steam_ids: List[int] = []
    for store, charts in pc.CHARTS.items():
        for chart in charts:
            done = db.scalar(select(func.count()).select_from(PlatformChartEntry).where(
                PlatformChartEntry.store == store, PlatformChartEntry.chart == chart, PlatformChartEntry.captured_on == today))
            if done and not force:
                out[f"{store}.{chart}"] = f"already captured today ({done})"
                if store == "steam":
                    steam_ids += [int(x) for x in db.scalars(select(PlatformChartEntry.product_id).where(
                        PlatformChartEntry.store == store, PlatformChartEntry.chart == chart, PlatformChartEntry.captured_on == today))]
                continue
            try:
                rows = fns[store](chart, f, limit)
            except Exception as exc:
                errors.append(f"{store}.{chart}: {exc}")
                out[f"{store}.{chart}"] = "failed"
                continue
            db.execute(delete(PlatformChartEntry).where(PlatformChartEntry.store == store, PlatformChartEntry.chart == chart,
                                                        PlatformChartEntry.captured_on == today))
            for r in rows:
                if r.get("product"):
                    _upsert_product(db, store, r["product"])
                db.add(PlatformChartEntry(store=store, chart=chart, captured_on=today, rank=r["rank"],
                                          product_id=r["product_id"], name=r["name"][:300], extra=r.get("extra") or {}))
                if store == "steam":
                    steam_ids.append(int(r["product_id"]))
            db.commit()
            written += len(rows)
            out[f"{store}.{chart}"] = len(rows)
    enriched = _enrich_steam(db, list(dict.fromkeys(steam_ids)), enrich_limit) if enrich and steam_ids else 0
    _finish_job(db, job, f.requests, written, errors)
    return {"charts": out, "rows": written, "steam_enriched": enriched, "errors": errors}


@router.post("/collect")
def collect(force: bool = False, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    r = collect_charts(db, force=force)
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="pc.collect", target=str(r["rows"])))
    db.commit()
    return r


@router.get("/status")
def status(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.execute(select(PlatformChartEntry.store, PlatformChartEntry.chart, func.min(PlatformChartEntry.captured_on),
                             func.max(PlatformChartEntry.captured_on), func.count(func.distinct(PlatformChartEntry.captured_on)))
                      .group_by(PlatformChartEntry.store, PlatformChartEntry.chart)).all()
    return {"charts": [{"store": s, "chart": c, "label": pc.CHARTS.get(s, {}).get(c, c), "first": str(a), "last": str(b), "days": n}
                       for s, c, a, b, n in rows],
            "console_products": db.scalar(select(func.count()).select_from(ConsoleProduct)) or 0,
            "steam_games": db.scalar(select(func.count()).select_from(SteamGame).where(SteamGame.enriched_at.isnot(None))) or 0,
            "labels": {s: {"label": pc.STORE_LABELS[s], "charts": c} for s, c in pc.CHARTS.items()}}


# ---------------------------------------------------------------- helpers
def _days(db: Session, store: str, chart: str) -> List[dt.date]:
    return list(db.scalars(select(PlatformChartEntry.captured_on).where(PlatformChartEntry.store == store, PlatformChartEntry.chart == chart)
                           .distinct().order_by(PlatformChartEntry.captured_on.desc())))


def _entries(db: Session, store: str, chart: str, day: dt.date) -> List[PlatformChartEntry]:
    return list(db.scalars(select(PlatformChartEntry).where(PlatformChartEntry.store == store, PlatformChartEntry.chart == chart,
                                                            PlatformChartEntry.captured_on == day).order_by(PlatformChartEntry.rank)))


def review_count(g: SteamGame) -> Optional[int]:
    """Steam's public review count: the review summary total when we have it, else the store's 'recommendations' total."""
    return g.review_total if g.review_total is not None else g.review_positive


def steam_out(g: Optional[SteamGame]) -> dict:
    if not g:
        return {}
    return {"steam_id": g.id, "appid": g.appid, "name": g.name, "app_type": g.app_type, "developers": g.developers or [],
            "publishers": g.publishers or [], "genres": g.genres or [], "release_date": g.release_date, "is_free": g.is_free,
            "price": g.price_final, "currency": g.currency, "discount_pct": g.discount_pct, "image_url": g.header_image,
            "reviews": review_count(g), "current_players": g.current_players,
            "url": f"https://store.steampowered.com/app/{g.appid}/"}


def product_out(p: Optional[ConsoleProduct]) -> dict:
    if not p:
        return {}
    disc = round((1 - p.price / p.list_price) * 100) if p.price is not None and p.list_price else None
    return {"product_db_id": p.id, "store": p.store, "product_id": p.product_id, "name": p.name, "developers": [p.developer] if p.developer else [],
            "publishers": [p.publisher] if p.publisher else [], "genres": p.genres or [], "platforms": p.platforms or [],
            "release_date": p.release_date, "rating": p.rating, "rating_count": p.rating_count, "price": p.price,
            "list_price": p.list_price, "currency": p.currency, "discount_pct": disc or None, "is_free": p.price == 0,
            "content_rating": p.content_rating, "image_url": p.image_url, "url": p.url}


def _info(db: Session, store: str, ids: List[str]) -> Dict[str, dict]:
    if store == "steam":
        nums = [int(i) for i in ids if i.isdigit()]
        return {str(g.appid): steam_out(g) for g in db.scalars(select(SteamGame).where(SteamGame.appid.in_(nums)))}
    return {p.product_id: product_out(p) for p in db.scalars(select(ConsoleProduct).where(
        ConsoleProduct.store == store, ConsoleProduct.product_id.in_(ids)))}


def _store_chart(store: str, chart: Optional[str]) -> str:
    if store not in pc.CHARTS:
        raise HTTPException(422, "Unknown store")
    chart = chart or next(iter(pc.CHARTS[store]))
    if chart not in pc.CHARTS[store]:
        raise HTTPException(422, "Unknown chart for this store")
    return chart


# ---------------------------------------------------------------- chart pages (PlayStation, Xbox, Steam)
@router.get("/charts")
def charts(store: str = "playstation", chart: Optional[str] = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    chart = _store_chart(store, chart)
    days = _days(db, store, chart)
    if not days:
        return {"store": store, "chart": chart, "day": None, "rows": [], "meta": {"note": "Not collected yet: press “Collect today’s charts”."}}
    rows = _entries(db, store, chart, days[0])
    prev = {e.product_id: e.rank for e in _entries(db, store, chart, days[1])} if len(days) > 1 else {}
    info = _info(db, store, [e.product_id for e in rows])
    out = []
    for e in rows:
        i = info.get(e.product_id, {})
        last = prev.get(e.product_id) if prev else e.extra.get("last_week_rank")
        out.append({"rank": e.rank, "product_id": e.product_id, "name": e.name or i.get("name") or e.product_id, **{k: v for k, v in i.items() if k != "name"},
                    "previous_rank": last, "change": (last - e.rank) if last else None, "new": bool(prev) and e.product_id not in prev,
                    "peak_players": e.extra.get("peak_in_game"), "chart_price": e.extra.get("price")})
    # Genre and publisher mix of this chart
    genres, pubs = Counter(), Counter()
    for r in out:
        for g in r.get("genres") or []:
            genres[g] += 1
        for p in (r.get("publishers") or [])[:1]:
            pubs[p] += 1
    compare = ("previous capture " + str(days[1])) if prev else ("last week's rank (from Steam)" if store == "steam" else "")
    return {"store": store, "chart": chart, "label": pc.CHARTS[store][chart], "day": str(days[0]), "days_collected": len(days),
            "compared_to": compare, "rows": out,
            "genres": [{"name": k, "value": v} for k, v in genres.most_common(12)],
            "publishers": [{"name": k, "value": v} for k, v in pubs.most_common(12)],
            "meta": {"source": f"{pc.STORE_LABELS[store]} store (public)", "provenance": "observed", "note": OBS_NOTE}}


@router.get("/history")
def history(store: str, product_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(PlatformChartEntry).where(PlatformChartEntry.store == store, PlatformChartEntry.product_id == product_id)
                      .order_by(PlatformChartEntry.captured_on))
    by: Dict[str, dict] = defaultdict(dict)
    for e in rows:
        by[str(e.captured_on)][e.chart] = e.rank
        if e.extra.get("peak_in_game"):
            by[str(e.captured_on)]["peak_players"] = e.extra["peak_in_game"]
    return {"store": store, "product_id": product_id, "series": [{"date": d, **v} for d, v in sorted(by.items())]}


# ---------------------------------------------------------------- console explorer
@router.get("/explorer")
def explorer(store: str = "all", q: str = "", genre: str = "", platform: str = "", price: str = "any", sort: str = "rating_count",
             page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
             user: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = select(ConsoleProduct)
    if store in ("xbox", "playstation"):
        stmt = stmt.where(ConsoleProduct.store == store)
    if q.strip():
        stmt = stmt.where(or_(ConsoleProduct.name.ilike(f"%{q.strip()}%"), ConsoleProduct.publisher.ilike(f"%{q.strip()}%"),
                              ConsoleProduct.developer.ilike(f"%{q.strip()}%")))
    rows = list(db.scalars(stmt))
    if genre:
        rows = [r for r in rows if genre in (r.genres or [])]
    if platform:
        rows = [r for r in rows if platform in (r.platforms or [])]
    if price == "free":
        rows = [r for r in rows if r.price == 0]
    elif price == "paid":
        rows = [r for r in rows if r.price]
    elif price == "sale":
        rows = [r for r in rows if r.price is not None and r.list_price and r.price < r.list_price]
    key = {"rating_count": lambda r: -(r.rating_count or 0), "rating": lambda r: -(r.rating or 0),
           "price": lambda r: (r.price is None, r.price or 0), "newest": lambda r: r.release_date or "",
           "name": lambda r: r.name.lower()}.get(sort, lambda r: -(r.rating_count or 0))
    rows.sort(key=key, reverse=(sort == "newest"))
    # Latest chart ranks for context
    ranks: Dict[tuple, Dict[str, int]] = defaultdict(dict)
    for s, charts_ in (("xbox", pc.XBOX_CHARTS), ("playstation", pc.PS_CHARTS)):
        for c in charts_:
            ds = _days(db, s, c)
            if ds:
                for e in _entries(db, s, c, ds[0]):
                    ranks[(s, e.product_id)][c] = e.rank
    all_rows = list(db.scalars(select(ConsoleProduct)))
    total = len(rows)
    page_rows = rows[(page - 1) * page_size: page * page_size]
    return {"total": total, "rows": [{**product_out(r), "ranks": ranks.get((r.store, r.product_id), {})} for r in page_rows],
            "facets": {"genres": [g for g, _ in Counter(g for r in all_rows for g in r.genres or []).most_common(30)],
                       "platforms": [p for p, _ in Counter(p for r in all_rows for p in r.platforms or []).most_common()]},
            "meta": {"provenance": "observed", "note": "Games seen in the Xbox and PlayStation store lists Eshvyn collects daily. "
                     "PlayStation's list API gives name and art only; Xbox adds publisher, genres, rating and price."}}


# ---------------------------------------------------------------- sales & revenue estimates (estimated)
def _steam_scope(db: Session, user: User, scope: str) -> List[SteamGame]:
    if scope == "tracked":
        ids = list(db.scalars(select(TrackedSteamGame.game_id).where(TrackedSteamGame.org_id == user.org_id)))
        return list(db.scalars(select(SteamGame).where(SteamGame.id.in_(ids))))
    if scope == "all":
        return list(db.scalars(select(SteamGame).where(SteamGame.enriched_at.isnot(None))))
    appids = set()
    for c in pc.STEAM_CHARTS:
        ds = _days(db, "steam", c)
        if ds:
            appids |= {int(e.product_id) for e in _entries(db, "steam", c, ds[0])}
    return list(db.scalars(select(SteamGame).where(SteamGame.appid.in_(appids))))


@router.get("/estimates")
def estimates(scope: str = "charts", sort: str = "units", user: User = Depends(current_user), db: Session = Depends(get_db)):
    games = [g for g in _steam_scope(db, user, scope) if g.app_type in ("game", "")]
    own = {t.game_id: t.kind for t in db.scalars(select(TrackedSteamGame).where(TrackedSteamGame.org_id == user.org_id))}
    actual = {gid: (u, gr, n) for gid, u, gr, n in db.execute(
        select(SteamworksDaily.game_id, func.sum(SteamworksDaily.units_sold), func.sum(SteamworksDaily.gross_usd), func.sum(SteamworksDaily.net_usd))
        .where(SteamworksDaily.org_id == user.org_id).group_by(SteamworksDaily.game_id))}
    rows, free, no_reviews = [], 0, 0
    for g in games:
        band = pc.sales_band(review_count(g), g.price_final, g.is_free)
        if g.is_free:
            free += 1
        elif not review_count(g):
            no_reviews += 1
        a = actual.get(g.id)
        rows.append({**steam_out(g), "tracked_kind": own.get(g.id), "estimate": band,
                     "actual": {"units": a[0], "gross_usd": a[1], "net_usd": a[2]} if a and any(a) else None})
    key = {"units": lambda r: -((r["estimate"] or {}).get("units_mid") or 0), "revenue": lambda r: -((r["estimate"] or {}).get("gross_mid") or 0),
           "reviews": lambda r: -(r["reviews"] or 0), "price": lambda r: -(r["price"] or 0)}.get(sort)
    rows.sort(key=key or (lambda r: 0))
    est = [r["estimate"] for r in rows if r["estimate"]]
    return {"rows": rows, "summary": {"games": len(rows), "estimated": len(est), "free_to_play": free, "no_reviews": no_reviews,
                                      "units_mid": sum(e["units_mid"] for e in est),
                                      "gross_mid": sum(e.get("gross_mid") or 0 for e in est)},
            "method": {"units_per_review": pc.UNITS_PER_REVIEW, "avg_price_share": 0.6, "steam_net_share": pc.STEAM_NET_SHARE,
                       "explain": ["Lifetime units ≈ Steam reviews × 20 (low) / 30 (mid) / 60 (high). The multiplier comes from published "
                                   "comparisons of review counts with games' disclosed sales; it varies by genre, price and age.",
                                   "Gross revenue ≈ units × 60% of today's US price (discounts, regional pricing and refunds lower the average). "
                                   "Net ≈ gross × 70% after Steam's cut, before VAT, chargebacks and publisher splits.",
                                   "Free-to-play games are left out: units are not sales and in-game spending is not visible.",
                                   "Your own games show actual Steamworks numbers when you import them."]},
            "meta": {"provenance": "estimated", "source": "Steam store review counts and prices (observed) × published multiplier range"}}


# ---------------------------------------------------------------- Steamworks import (first party)
COLS = {
    "day": ["date", "datelocal", "day", "date local"],
    "wishlist_adds": ["adds", "wishlist adds", "additions"],
    "wishlist_deletes": ["deletes", "wishlist deletes", "deletions"],
    "wishlist_purchases": ["purchasesandactivations", "purchases and activations", "purchases", "wishlist purchases", "conversions"],
    "wishlist_gifts": ["gifts", "wishlist gifts"],
    "wishlist_balance": ["balance", "wishlist balance", "outstanding wishes", "outstanding wishlists", "wishlists"],
    "units_sold": ["net units sold", "net units", "units sold", "units", "gross units sold"],
    "gross_usd": ["gross steam sales (usd)", "gross revenue (usd)", "gross sales (usd)", "gross revenue", "gross sales", "gross usd"],
    "net_usd": ["net steam sales (usd)", "net revenue (usd)", "net sales (usd)", "net revenue", "net sales", "net usd"],
    "followers": ["followers", "community followers", "follower count"],
    "avg_playtime_min": ["average time played (minutes)", "average playtime (minutes)", "avg playtime min", "average playtime", "average time played"],
    "median_playtime_min": ["median time played (minutes)", "median playtime (minutes)", "median playtime min", "median playtime", "median time played"],
}
INT_COLS = {"wishlist_adds", "wishlist_deletes", "wishlist_purchases", "wishlist_gifts", "wishlist_balance", "units_sold", "followers"}
METRICS = [c for c in COLS if c != "day"]
TEMPLATE = ("Date,Adds,Deletes,PurchasesAndActivations,Gifts,Net Units Sold,Gross Steam Sales (USD),Net Steam Sales (USD),Followers,Median time played (minutes)\n"
            "2026-11-01,420,35,60,4,75,1499.25,1049.48,12840,184\n2026-11-02,388,41,52,2,63,1259.37,881.56,12910,\n")


def _norm(h: str) -> str:
    return re.sub(r"\s+", " ", h.strip().lower().replace("_", " "))


def _parse_date(s: str) -> Optional[dt.date]:
    s = s.strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%Y/%m/%d", "%b %d, %Y", "%d %b %Y"):
        try:
            return dt.datetime.strptime(s[:12].strip() if fmt == "%b %d, %Y" else s[:10], fmt).date()
        except ValueError:
            continue
    try:
        return dt.date.fromisoformat(s[:10])
    except ValueError:
        return None


def _num(s: str) -> Optional[float]:
    s = (s or "").strip().replace(",", "").replace("$", "")
    if not s or s in ("-", "—"):
        return None
    if s.endswith("min"):
        s = s[:-3].strip()
    m = re.fullmatch(r"(?:(\d+)h)?\s*(?:(\d+)m)?", s)
    if m and (m.group(1) or m.group(2)):
        return float(int(m.group(1) or 0) * 60 + int(m.group(2) or 0))
    try:
        return float(s)
    except ValueError:
        raise ValueError(f"not a number: {s!r}")


def parse_steamworks_csv(text: str) -> dict:
    text = text.lstrip("﻿")
    lines = [l for l in text.splitlines() if l.strip()]
    # Steamworks exports start with a few description lines; the header is the first line that names a date column.
    start = next((i for i, l in enumerate(lines) if any(_norm(c) in COLS["day"] for c in next(csv.reader([l])))), None)
    if start is None:
        raise HTTPException(422, "No date column found (expected Date or DateLocal)")
    reader = csv.reader(lines[start:])
    header = [_norm(h) for h in next(reader)]
    idx = {}
    for field, aliases in COLS.items():
        for a in aliases:
            if a in header:
                idx[field] = header.index(a)
                break
    found = [m for m in METRICS if m in idx]
    if not found:
        raise HTTPException(422, "No known Steamworks columns found. Recognised: " + ", ".join(sorted({a for m in METRICS for a in COLS[m][:2]})))
    rows: Dict[dt.date, dict] = {}
    today = dt.date.today()
    for n, rec in enumerate(reader, start=start + 2):
        if not rec or not rec[idx["day"]].strip():
            continue
        d = _parse_date(rec[idx["day"]])
        if not d:
            raise HTTPException(422, f"Line {n}: date {rec[idx['day']]!r} not understood")
        if d > today:
            raise HTTPException(422, f"Line {n}: {d} is in the future")
        r = rows.setdefault(d, {"day": d})
        for m in found:
            try:
                v = _num(rec[idx[m]]) if idx[m] < len(rec) else None
            except ValueError as exc:
                raise HTTPException(422, f"Line {n}, {m}: {exc}")
            if v is None:
                continue
            if m in ("wishlist_balance", "followers", "avg_playtime_min", "median_playtime_min"):
                r[m] = v                                    # point-in-time values: last one wins
            else:
                r[m] = (r.get(m) or 0) + v                  # flows: rows for the same day add up (e.g. per-country exports)
    out = []
    for d in sorted(rows):
        r = rows[d]
        out.append({k: (int(round(v)) if k in INT_COLS and v is not None else v) for k, v in r.items()})
    return {"rows": out, "columns": found}


class SteamworksImport(BaseModel):
    csv: str = Field(min_length=5, max_length=5_000_000)
    preview: bool = True


def _own_game(db: Session, user: User, game_id: int) -> SteamGame:
    g = db.get(SteamGame, game_id)
    if not g:
        raise HTTPException(404, "Steam game not found")
    return g


@router.get("/steamworks/template")
def steamworks_template(user: User = Depends(current_user)):
    return {"csv": TEMPLATE, "notes": [
        "Steamworks → Wishlists → export CSV gives Date/DateLocal, Adds, Deletes, PurchasesAndActivations, Gifts.",
        "Steamworks → Sales & Activations → Download CSV gives units and Gross/Net Steam Sales (USD).",
        "Followers and playtime: add a Followers or Median time played (minutes) column with the value you read in Steamworks.",
        "Rows for the same date are added together (flows) or the last value kept (balance, followers, playtime)."]}


@router.get("/steamworks/games")
def steamworks_games(user: User = Depends(current_user), db: Session = Depends(get_db)):
    tracked = {t.game_id: t.kind for t in db.scalars(select(TrackedSteamGame).where(TrackedSteamGame.org_id == user.org_id))}
    stats = {gid: (n, a, b) for gid, n, a, b in db.execute(
        select(SteamworksDaily.game_id, func.count(), func.min(SteamworksDaily.day), func.max(SteamworksDaily.day))
        .where(SteamworksDaily.org_id == user.org_id).group_by(SteamworksDaily.game_id))}
    ids = set(tracked) | set(stats)
    games = db.scalars(select(SteamGame).where(SteamGame.id.in_(ids))).all()
    out = [{"id": g.id, "appid": g.appid, "name": g.name, "image_url": g.header_image, "kind": tracked.get(g.id),
            "rows": stats.get(g.id, (0,))[0], "from": str(stats[g.id][1]) if g.id in stats else None,
            "to": str(stats[g.id][2]) if g.id in stats else None} for g in games]
    out.sort(key=lambda x: (x["kind"] != "own", -x["rows"], x["name"]))
    return {"data": out}


@router.post("/steamworks/{game_id}/import")
def steamworks_import(game_id: int, body: SteamworksImport, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    g = _own_game(db, user, game_id)
    parsed = parse_steamworks_csv(body.csv)
    rows = parsed["rows"]
    if not rows:
        raise HTTPException(422, "The file has no data rows")
    summary = {"rows": len(rows), "columns": parsed["columns"], "from": str(rows[0]["day"]), "to": str(rows[-1]["day"])}
    if body.preview:
        return {"preview": True, **summary, "sample": [{**r, "day": str(r["day"])} for r in rows[:5]]}
    existing = {r.day: r for r in db.scalars(select(SteamworksDaily).where(SteamworksDaily.org_id == user.org_id, SteamworksDaily.game_id == g.id))}
    new = updated = 0
    for r in rows:
        row = existing.get(r["day"])
        if row:
            updated += 1
        else:
            row = SteamworksDaily(org_id=user.org_id, game_id=g.id, day=r["day"])
            db.add(row)
            new += 1
        for k, v in r.items():
            if k != "day":
                setattr(row, k, v)   # only the columns this file has; other columns keep earlier imports
        row.imported_at = utcnow()
    if not db.get(TrackedSteamGame, (user.org_id, g.id)):
        db.add(TrackedSteamGame(org_id=user.org_id, game_id=g.id, kind="own"))
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="pc.steamworks_import", target=f"{g.id}:{len(rows)}"))
    db.commit()
    return {"preview": False, **summary, "new": new, "updated": updated}


@router.delete("/steamworks/{game_id}/data")
def steamworks_clear(game_id: int, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    n = db.execute(delete(SteamworksDaily).where(SteamworksDaily.org_id == user.org_id, SteamworksDaily.game_id == game_id)).rowcount
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="pc.steamworks_clear", target=f"{game_id}:{n}"))
    db.commit()
    return {"deleted": n}


@router.get("/steamworks/{game_id}/metrics")
def steamworks_metrics(game_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    g = _own_game(db, user, game_id)
    rows = list(db.scalars(select(SteamworksDaily).where(SteamworksDaily.org_id == user.org_id, SteamworksDaily.game_id == g.id)
                           .order_by(SteamworksDaily.day)))
    series, bal, have_flow = [], 0, False
    for r in rows:
        net = None
        if r.wishlist_adds is not None or r.wishlist_deletes is not None:
            have_flow = True
            net = (r.wishlist_adds or 0) - (r.wishlist_deletes or 0) - (r.wishlist_purchases or 0) - (r.wishlist_gifts or 0)
            bal += net
        conv = round(100 * r.wishlist_purchases / r.wishlist_adds, 2) if r.wishlist_adds and r.wishlist_purchases is not None else None
        series.append({"date": str(r.day), **{m: getattr(r, m) for m in METRICS}, "wishlist_net": net,
                       "wishlist_running": bal if have_flow else None, "conversion_pct": conv})
    tot = lambda k: sum(getattr(r, k) or 0 for r in rows) if any(getattr(r, k) is not None for r in rows) else None
    last = lambda k: next((getattr(r, k) for r in reversed(rows) if getattr(r, k) is not None), None)
    first = lambda k: next((getattr(r, k) for r in rows if getattr(r, k) is not None), None)
    adds, purch = tot("wishlist_adds"), tot("wishlist_purchases")
    pt = [r.median_playtime_min for r in rows if r.median_playtime_min is not None]
    f0, f1 = first("followers"), last("followers")
    return {"game": steam_out(g), "series": series,
            "summary": {"days": len(rows), "from": series[0]["date"] if series else None, "to": series[-1]["date"] if series else None,
                        "wishlist_adds": adds, "wishlist_deletes": tot("wishlist_deletes"), "wishlist_purchases": purch,
                        "wishlist_gifts": tot("wishlist_gifts"), "wishlist_balance": last("wishlist_balance"),
                        "wishlist_net": bal if have_flow else None,
                        "conversion_pct": round(100 * purch / adds, 2) if adds and purch is not None else None,
                        "units_sold": tot("units_sold"), "gross_usd": tot("gross_usd"), "net_usd": tot("net_usd"),
                        "followers": f1, "followers_change": (f1 - f0) if f0 is not None and f1 is not None else None,
                        "median_playtime_min": round(median(pt), 1) if pt else None, "avg_playtime_min": last("avg_playtime_min")},
            "meta": {"provenance": "first_party", "source": "Your Steamworks exports"}}


# ---------------------------------------------------------------- wishlist ranks (Xbox, observed)
@router.get("/wishlist-ranks")
def wishlist_ranks(top: int = Query(25, ge=5, le=100), user: User = Depends(current_user), db: Session = Depends(get_db)):
    days = sorted(_days(db, "xbox", "most_wishlisted"))
    if not days:
        return {"days": [], "rows": [], "meta": {"note": "Not collected yet."}}
    latest = _entries(db, "xbox", "most_wishlisted", days[-1])[:top]
    ids = [e.product_id for e in latest]
    hist: Dict[str, Dict[str, int]] = defaultdict(dict)
    for e in db.scalars(select(PlatformChartEntry).where(PlatformChartEntry.store == "xbox", PlatformChartEntry.chart == "most_wishlisted",
                                                          PlatformChartEntry.product_id.in_(ids))):
        hist[e.product_id][str(e.captured_on)] = e.rank
    info = _info(db, "xbox", ids)
    rows = []
    for e in latest:
        h = hist[e.product_id]
        first_rank = h.get(str(days[0]))
        rows.append({**info.get(e.product_id, {}), "rank": e.rank, "first_rank": first_rank, "days_on_chart": len(h),
                     "change": (first_rank - e.rank) if first_rank else None, "history": [{"date": d, "rank": r} for d, r in sorted(h.items())]})
    return {"days": [str(d) for d in days], "rows": rows,
            "meta": {"provenance": "observed", "note": "Xbox ranks games by total wishlists but does not show the counts. "
                     "Rank movement is the only public wishlist signal; Steam and PlayStation publish none."}}


# ---------------------------------------------------------------- rankings, genres, market
def _latest_chart_games(db: Session, store: str) -> List[dict]:
    """Every game on the store's charts in the latest capture, with the best rank per chart and its info."""
    agg: Dict[str, dict] = {}
    for c in pc.CHARTS[store]:
        ds = _days(db, store, c)
        if not ds:
            continue
        for e in _entries(db, store, c, ds[0]):
            a = agg.setdefault(e.product_id, {"product_id": e.product_id, "name": e.name, "ranks": {}, "peak_players": None})
            a["ranks"][c] = e.rank
            if e.extra.get("peak_in_game"):
                a["peak_players"] = e.extra["peak_in_game"]
    info = _info(db, store, list(agg))
    out = []
    for pid, a in agg.items():
        i = info.get(pid, {})
        if store == "steam" and i.get("app_type") not in (None, "", "game"):
            continue   # hardware, software and soundtracks also sell on Steam
        out.append({**i, **a, "name": a["name"] or i.get("name") or pid})
    return out


@router.get("/rankings")
def rankings(by: str = "developer", store: str = "steam", user: User = Depends(current_user), db: Session = Depends(get_db)):
    if by not in ("developer", "publisher") or store not in pc.CHARTS:
        raise HTTPException(422, "by must be developer or publisher; store steam, xbox or playstation")
    games = _latest_chart_games(db, store)
    key = "developers" if by == "developer" else "publishers"
    groups: Dict[str, dict] = {}
    unknown = 0
    for gm in games:
        names = gm.get(key) or []
        if not names:
            unknown += 1
            continue
        for n in names[:2]:
            gr = groups.setdefault(n, {"name": n, "games": [], "peak_players": 0, "best_rank": 10 ** 6, "score": 0.0})
            gr["games"].append({"name": gm["name"], "ranks": gm["ranks"], "image_url": gm.get("image_url"), "url": gm.get("url")})
            gr["peak_players"] += gm.get("peak_players") or 0
            best = min(gm["ranks"].values())
            gr["best_rank"] = min(gr["best_rank"], best)
            # Chart points: rank 1 = 100 points down to rank 100 = 1, summed over each chart a game is on.
            gr["score"] += sum(max(0, 101 - r) for r in gm["ranks"].values())
    rows = sorted(groups.values(), key=lambda g: (-g["score"], g["best_rank"]))
    for i, g in enumerate(rows, 1):
        g["position"], g["chart_games"] = i, len(g["games"])
        g["score"] = round(g["score"])
        g["peak_players"] = g["peak_players"] or None
    return {"by": by, "store": store, "rows": rows, "games_without_info": unknown,
            "method": "Chart points: a game ranked 1 earns 100 points, rank 100 earns 1, on each chart it appears in today; "
                      "a company's points are its games' points added up.",
            "meta": {"provenance": "observed", "note": OBS_NOTE + (" PlayStation's list API names no developer or publisher."
                                                                     if store == "playstation" else "")}}


@router.get("/genres")
def genres(store: str = "steam", user: User = Depends(current_user), db: Session = Depends(get_db)):
    if store not in ("steam", "xbox"):
        raise HTTPException(422, "Genres are available for Steam and Xbox (PlayStation's list API has none)")
    days = sorted({d for c in pc.CHARTS[store] for d in _days(db, store, c)})
    entries = list(db.scalars(select(PlatformChartEntry).where(PlatformChartEntry.store == store)))
    info = _info(db, store, list({e.product_id for e in entries}))
    per_day: Dict[str, Counter] = defaultdict(Counter)
    seen_day: Dict[str, set] = defaultdict(set)
    for e in entries:
        d = str(e.captured_on)
        if e.product_id in seen_day[d]:
            continue
        seen_day[d].add(e.product_id)
        i = info.get(e.product_id) or {}
        if store == "steam" and i.get("app_type") not in (None, "", "game"):
            continue
        for g in i.get("genres") or []:
            per_day[d][g] += 1
    latest = per_day.get(str(days[-1]), Counter()) if days else Counter()
    top = [g for g, _ in latest.most_common(8)]
    series = [{"date": d, **{g: per_day[d].get(g, 0) for g in top}} for d in sorted(per_day)]
    first = per_day.get(str(days[0]), Counter()) if days else Counter()
    rows = [{"genre": g, "games": n, "share_pct": round(100 * n / max(1, len(seen_day[str(days[-1])])), 1),
             "change": n - first.get(g, 0) if len(days) > 1 else None} for g, n in latest.most_common(25)]
    games = _latest_chart_games(db, store)
    for r in rows:
        r["examples"] = [g["name"] for g in games if r["genre"] in (g.get("genres") or [])][:4]
    return {"store": store, "days": [str(d) for d in days], "top": top, "series": series, "rows": rows,
            "meta": {"provenance": "observed", "note": "Games on today's charts per genre (a game can have several genres). "
                     "Trends build up as daily captures accumulate."}}


@router.get("/market")
def market(store: str = "steam", user: User = Depends(current_user), db: Session = Depends(get_db)):
    if store not in pc.CHARTS:
        raise HTTPException(422, "Unknown store")
    games = _latest_chart_games(db, store)
    with_price = [g for g in games if g.get("price") is not None]
    free = [g for g in with_price if g.get("is_free") or g.get("price") == 0]
    paid = [g for g in with_price if g.get("price")]
    on_sale = [g for g in paid if g.get("discount_pct")]
    bands = [("Free", 0, 0), ("Under $10", 0.01, 9.99), ("$10–19", 10, 19.99), ("$20–39", 20, 39.99), ("$40–59", 40, 59.99), ("$60+", 60, 10 ** 6)]
    price_bands = [{"name": n, "value": sum(1 for g in with_price if lo <= (g.get("price") or 0) <= hi)} for n, lo, hi in bands]
    years = Counter()
    for g in games:
        m = re.search(r"(19|20)\d{2}", g.get("release_date") or "")
        if m:
            years[m.group(0)] += 1
    platforms = Counter(p for g in games for p in g.get("platforms") or [])
    top_players = sorted([g for g in games if g.get("peak_players")], key=lambda g: -g["peak_players"])[:15]
    ratings = [g["rating"] for g in games if g.get("rating")]
    snaps = []
    if store == "steam":
        for d in sorted(_days(db, "steam", "most_played")):
            es = _entries(db, "steam", "most_played", d)
            snaps.append({"date": str(d), "top100_peak_players": sum(e.extra.get("peak_in_game") or 0 for e in es),
                          "top10_peak_players": sum(e.extra.get("peak_in_game") or 0 for e in es[:10])})
    return {"store": store, "games": len(games),
            "kpis": {"free_share_pct": round(100 * len(free) / len(with_price), 1) if with_price else None,
                     "median_price": round(median([g["price"] for g in paid]), 2) if paid else None,
                     "on_sale_pct": round(100 * len(on_sale) / len(paid), 1) if paid else None,
                     "median_discount": round(median([g["discount_pct"] for g in on_sale])) if on_sale else None,
                     "avg_rating": round(sum(ratings) / len(ratings), 2) if ratings else None,
                     "priced_games": len(with_price)},
            "price_bands": price_bands, "release_years": [{"name": y, "value": n} for y, n in sorted(years.items())][-12:],
            "platforms": [{"name": p, "value": n} for p, n in platforms.most_common()],
            "top_players": [{"name": g["name"], "value": g["peak_players"], "url": g.get("url")} for g in top_players],
            "player_trend": snaps,
            "meta": {"provenance": "observed", "note": "Across games on this store's charts in the latest capture. "
                     + ("PlayStation's list API gives no prices or genres." if store == "playstation" else "")}}
