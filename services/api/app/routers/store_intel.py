"""Store Intelligence: featuring, country performance, market size/growth, revenue growth, segments, acquisition."""
from __future__ import annotations

import csv
import datetime as dt
import io
import re
import statistics
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app import store_intel as si
from app.db import get_db
from app.models import (App, AppgazersEstimate, AppgazersHistory, AuditLog, FeaturedPlacement, MarketSegment,
                        MarketSnapshot, OwnedAcquisition, PlayListing, Publisher, RankSnapshot, TrackedApp, User, utcnow)
from app.security import current_user, require_role
from app.serializers import publisher_brief

router = APIRouter(prefix="/api/store-intel", tags=["store-intelligence"])
STORE = Query("google_play", pattern="^(ios|google_play)$")
CC = Query("pk", pattern="^[a-z]{2}$")


def _brief(a: Optional[App]) -> Optional[dict]:
    if not a:
        return None
    return {"id": a.id, "name": a.name, "icon_url": a.icon_url, "store": a.store, "primary_genre": a.primary_genre,
            "is_game": a.is_game, "publisher": publisher_brief(a.publisher), "rating": a.rating, "rating_count": a.rating_count}


# ------------------------------------------------------------------ store featuring
@router.post("/featuring/capture")
def featuring_capture(_: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    return si.capture_featuring(db)


@router.get("/featuring")
def featuring(store: str = STORE, country: str = CC, surface: Optional[str] = Query(None, pattern="^(today|games|apps)$"),
              day: Optional[dt.date] = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    surface = surface or ("today" if store == "ios" else "games")
    days = [d for (d,) in db.execute(select(FeaturedPlacement.captured_on).where(
        FeaturedPlacement.store == store, FeaturedPlacement.country == country, FeaturedPlacement.surface == surface)
        .distinct().order_by(FeaturedPlacement.captured_on.desc()).limit(60))]
    day = day or (days[0] if days else None)
    if not day:
        return {"sections": [], "days": [], "summary": None,
                "meta": {"store": store, "country": country, "surface": surface, "day": None}}
    rows = list(db.scalars(select(FeaturedPlacement).where(
        FeaturedPlacement.store == store, FeaturedPlacement.country == country, FeaturedPlacement.surface == surface,
        FeaturedPlacement.captured_on == day).order_by(FeaturedPlacement.section_position, FeaturedPlacement.position)))
    apps = {a.id: a for a in db.scalars(select(App).options(joinedload(App.publisher)).where(
        App.id.in_([r.app_id for r in rows if r.app_id])))}
    mine = {t.app_id: t.kind for t in db.scalars(select(TrackedApp).where(TrackedApp.org_id == user.org_id))}
    # How many days each app has been featured on this surface (last 60 captured days).
    streak = dict(db.execute(select(FeaturedPlacement.external_id, func.count(func.distinct(FeaturedPlacement.captured_on)))
                             .where(FeaturedPlacement.store == store, FeaturedPlacement.country == country,
                                    FeaturedPlacement.surface == surface, FeaturedPlacement.captured_on.in_(days))
                             .group_by(FeaturedPlacement.external_id)).all())
    sections, genres = {}, {}
    for r in rows:
        s = sections.setdefault(r.section_position, {"position": r.section_position, "title": r.section, "label": r.label,
                                                     "kind": r.kind, "url": r.url, "apps": []})
        a = apps.get(r.app_id)
        s["apps"].append({"external_id": r.external_id, "name": (a.name if a else r.name) or r.external_id, "position": r.position,
                          "app": _brief(a), "tracked": mine.get(r.app_id), "days_featured": streak.get(r.external_id, 1)})
        if a:
            genres[a.primary_genre or "Other"] = genres.get(a.primary_genre or "Other", 0) + 1
    uniq = {r.external_id for r in rows}
    linked = [apps[r.app_id] for r in rows if r.app_id in apps]
    return {"sections": list(sections.values()), "days": [d.isoformat() for d in days],
            "summary": {"sections": len(sections), "placements": len(rows), "unique_apps": len(uniq),
                        "games_share": (sum(1 for a in {x.id: x for x in linked}.values() if a.is_game) / len({a.id for a in linked}))
                        if linked else None,
                        "tracked_featured": sorted({apps[r.app_id].name for r in rows if r.app_id in mine and r.app_id in apps}),
                        "genres": sorted(({"genre": g, "placements": n} for g, n in genres.items()), key=lambda x: -x["placements"])},
            "meta": {"store": store, "country": country, "surface": surface, "day": day.isoformat(),
                     "source": "App Store Today page" if store == "ios" else f"Google Play {surface} home page",
                     "provenance": "observed"}}


@router.get("/featuring/history")
def featuring_history(store: str = STORE, country: str = CC, days: int = Query(30, ge=1, le=365),
                      _: User = Depends(current_user), db: Session = Depends(get_db)):
    since = dt.date.today() - dt.timedelta(days=days)
    rows = db.execute(select(FeaturedPlacement.external_id, FeaturedPlacement.app_id, func.max(FeaturedPlacement.name),
                             func.count(func.distinct(FeaturedPlacement.captured_on)), func.count(FeaturedPlacement.id),
                             func.min(FeaturedPlacement.captured_on), func.max(FeaturedPlacement.captured_on))
                      .where(FeaturedPlacement.store == store, FeaturedPlacement.country == country,
                             FeaturedPlacement.captured_on >= since)
                      .group_by(FeaturedPlacement.external_id, FeaturedPlacement.app_id)).all()
    apps = {a.id: a for a in db.scalars(select(App).options(joinedload(App.publisher)).where(App.id.in_([r[1] for r in rows if r[1]])))}
    out = [{"external_id": e, "name": (apps[i].name if i in apps else n) or e, "app": _brief(apps.get(i)), "days": d,
            "placements": p, "first": f.isoformat(), "last": l.isoformat()} for e, i, n, d, p, f, l in rows]
    captured = db.scalar(select(func.count(func.distinct(FeaturedPlacement.captured_on))).where(
        FeaturedPlacement.store == store, FeaturedPlacement.country == country, FeaturedPlacement.captured_on >= since))
    return {"apps": sorted(out, key=lambda x: (-x["days"], -x["placements"]))[:100], "captured_days": captured or 0}


# ------------------------------------------------------------------ country performance
@router.get("/country-performance/{app_id}")
def country_performance(app_id: int, _: User = Depends(current_user), db: Session = Depends(get_db)):
    a = db.get(App, app_id, options=[joinedload(App.publisher)])
    if not a:
        raise HTTPException(404, "App not found")
    d = dict(si.country_performance(a))
    d["app"] = _brief(a)
    d["chart_ranks"] = si.chart_ranks_by_country(db, a)
    return d


# ------------------------------------------------------------------ market size
@router.get("/market-size")
def market_size(store: str = STORE, country: str = CC, _: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = si.market_rows(db, store, country)
    tot_rev = sum(r["est_revenue"] for r in rows)
    tot_dl = sum(r["est_downloads"] for r in rows)
    apps = sum(r["apps"] for r in rows)
    est = sum(r["apps_estimated"] for r in rows)
    for r in rows:
        r["revenue_share"] = r["est_revenue"] / tot_rev if tot_rev else None
        r["downloads_share"] = r["est_downloads"] / tot_dl if tot_dl else None
        r["rpd"] = r["est_revenue"] / r["est_downloads"] if r["est_downloads"] else None
    latest = db.scalar(select(func.max(RankSnapshot.captured_hour)).where(RankSnapshot.store == store, RankSnapshot.country == country))
    return {"genres": rows, "summary": {"est_revenue": tot_rev, "est_downloads": tot_dl, "apps": apps, "apps_estimated": est,
                                        "coverage": est / apps if apps else 0, "genres": len(rows),
                                        "installs_counter": sum(r["installs_counter"] for r in rows) if store == "google_play" else None},
            "meta": {"store": store, "country": country, "captured_at": latest.isoformat() if latest else None,
                     "scope": "Games in today's collected top charts (free, paid, grossing; all collected categories)",
                     "source": "AppGazers public 30-day bands (worldwide) summed by genre", "provenance": "estimated"}}


# ------------------------------------------------------------------ market growth
@router.get("/market-growth")
def market_growth(store: str = STORE, country: str = CC, days: int = Query(90, ge=7, le=365),
                  _: User = Depends(current_user), db: Session = Depends(get_db)):
    since = dt.date.today() - dt.timedelta(days=days)
    snaps = list(db.scalars(select(MarketSnapshot).where(MarketSnapshot.store == store, MarketSnapshot.country == country,
                                                          MarketSnapshot.day >= since).order_by(MarketSnapshot.day)))
    series_days = sorted({s.day for s in snaps})
    totals = [{"day": d.isoformat(), "est_revenue": sum(s.est_revenue or 0 for s in snaps if s.day == d),
               "est_downloads": sum(s.est_downloads or 0 for s in snaps if s.day == d),
               "apps": sum(s.apps for s in snaps if s.day == d)} for d in series_days]
    by_genre = {}
    for s in snaps:
        by_genre.setdefault(s.genre, {})[s.day] = s
    observed = si.observed_growth(db, store, country, days)
    genres = []
    for g, pts in by_genre.items():
        ds = sorted(pts)
        first, last = pts[ds[0]], pts[ds[-1]]
        row = {"genre": g, "est_revenue": last.est_revenue, "est_downloads": last.est_downloads, "apps": last.apps,
               "revenue_change": ((last.est_revenue - first.est_revenue) / first.est_revenue) if len(ds) > 1 and first.est_revenue else None,
               "downloads_change": ((last.est_downloads - first.est_downloads) / first.est_downloads) if len(ds) > 1 and first.est_downloads else None,
               "apps_change": last.apps - first.apps if len(ds) > 1 else None}
        o = observed.get(g)
        row.update({"observed_per_day": o["per_day"] if o else None, "observed_apps": o["apps"] if o else 0,
                    "observed_days": o["days"] if o else 0})
        genres.append(row)
    tot_obs = sum((o["per_day"] for o in observed.values()), 0.0)
    for r in genres:
        r["observed_share"] = r["observed_per_day"] / tot_obs if r["observed_per_day"] and tot_obs else None
    churn = _chart_churn(db, store, country)
    return {"totals": totals, "genres": sorted(genres, key=lambda r: -(r["observed_per_day"] or 0) - (r["est_revenue"] or 0) * 0),
            "observed": {"metric": "installs/day (public install counter)" if store == "google_play" else f"ratings/day in {country.upper()}",
                         "total_per_day": tot_obs, "days": max((o["days"] for o in observed.values()), default=0),
                         "from": min((o["from"] for o in observed.values()), default=None),
                         "to": max((o["to"] for o in observed.values()), default=None)},
            "churn": churn,
            "meta": {"store": store, "country": country, "snapshot_days": len(series_days),
                     "first_snapshot": series_days[0].isoformat() if series_days else None,
                     "source": "Daily market snapshots (AppGazers bands) + daily public counters", "provenance": "estimated+observed"}}


def _chart_churn(db: Session, store: str, country: str) -> dict:
    hours = list(db.scalars(select(RankSnapshot.captured_hour).where(RankSnapshot.store == store, RankSnapshot.country == country)
                            .distinct().order_by(RankSnapshot.captured_hour.desc()).limit(50)))
    if not hours:
        return {}
    latest = hours[0]
    prev = next((h for h in hours if latest - h >= dt.timedelta(hours=12)), None)
    if not prev:
        return {"latest": latest.isoformat(), "previous": None}
    def apps_at(h):
        return set(db.scalars(select(RankSnapshot.app_id).where(RankSnapshot.store == store, RankSnapshot.country == country,
                                                               RankSnapshot.captured_hour == h)))
    now, before = apps_at(latest), apps_at(prev)
    return {"latest": latest.isoformat(), "previous": prev.isoformat(), "entered": len(now - before),
            "dropped": len(before - now), "stayed": len(now & before)}


# ------------------------------------------------------------------ revenue growth
@router.get("/revenue-growth")
def revenue_growth(store: str = STORE, country: str = CC, category_id: Optional[str] = None,
                   _: User = Depends(current_user), db: Session = Depends(get_db)):
    cat = category_id or ("GAME" if store == "google_play" else "6014")
    hours = list(db.scalars(select(RankSnapshot.captured_hour).where(
        RankSnapshot.store == store, RankSnapshot.country == country, RankSnapshot.category_id == cat,
        RankSnapshot.chart == "grossing").distinct().order_by(RankSnapshot.captured_hour.desc()).limit(200)))
    if not hours:
        return {"apps": [], "meta": {"message": "No Top Grossing chart collected for this selection yet."}}
    latest = hours[0]
    prev = next((h for h in hours if latest - h >= dt.timedelta(hours=12)), None)
    week = next((h for h in hours if latest - h >= dt.timedelta(days=7)), hours[-1] if hours[-1] != latest else None)

    def ranks(h):
        if not h:
            return {}
        return dict(db.execute(select(RankSnapshot.app_id, RankSnapshot.rank).where(
            RankSnapshot.store == store, RankSnapshot.country == country, RankSnapshot.category_id == cat,
            RankSnapshot.chart == "grossing", RankSnapshot.captured_hour == h)).all())
    now, before, older = ranks(latest), ranks(prev), ranks(week)
    ids = list(now) + [i for i in before if i not in now]
    apps = {a.id: a for a in db.scalars(select(App).options(joinedload(App.publisher)).where(App.id.in_(ids)))}
    est = {e.app_id: e for e in db.scalars(select(AppgazersEstimate).where(AppgazersEstimate.app_id.in_(ids)))}
    hist = {}
    for h in db.scalars(select(AppgazersHistory).where(AppgazersHistory.app_id.in_(ids)).order_by(AppgazersHistory.day)):
        hist.setdefault(h.app_id, []).append(h)
    out = []
    for i in ids:
        a = apps.get(i)
        if not a:
            continue
        e = est.get(i)
        hs = [h for h in hist.get(i, []) if h.revenue_mid]
        rev_change = ((hs[-1].revenue_mid - hs[0].revenue_mid) / hs[0].revenue_mid) if len(hs) > 1 and hs[0].revenue_mid else None
        r_now, r_prev, r_old = now.get(i), before.get(i), older.get(i)
        out.append({"app": _brief(a), "rank": r_now, "previous_rank": r_prev, "rank_7d": r_old,
                    "change": (r_prev - r_now) if r_now and r_prev else None,
                    "change_7d": (r_old - r_now) if r_now and r_old else None,
                    "status": "entered" if r_now and not r_prev and before else "dropped" if r_prev and not r_now else "",
                    "revenue_display": e.revenue_display if e else "", "revenue_mid": e.revenue_mid if e else None,
                    "period": e.period_label if e else "",
                    "revenue_change": rev_change, "revenue_points": len(hs),
                    "revenue_from": hs[0].day.isoformat() if hs else None})
    risers = sorted([x for x in out if (x["change"] or 0) > 0 or x["status"] == "entered"],
                    key=lambda x: -(x["change"] or 1000))
    fallers = sorted([x for x in out if (x["change"] or 0) < 0 or x["status"] == "dropped"], key=lambda x: (x["change"] or -1000))
    return {"apps": sorted(out, key=lambda x: x["rank"] or 999), "risers": risers[:15], "fallers": fallers[:15],
            "summary": {"risers": len(risers), "fallers": len(fallers),
                        "with_revenue_history": sum(1 for x in out if x["revenue_points"] > 1),
                        "median_revenue": statistics.median([x["revenue_mid"] for x in out if x["revenue_mid"]])
                        if any(x["revenue_mid"] for x in out) else None},
            "meta": {"store": store, "country": country, "category_id": cat, "latest": latest.isoformat(),
                     "previous": prev.isoformat() if prev else None, "week_ago": week.isoformat() if week else None,
                     "source": "Observed Top Grossing rank moves + AppGazers 30-day revenue bands (one observation per day)",
                     "provenance": "observed+estimated"}}


# ------------------------------------------------------------------ custom market segments
class SegmentIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    filters: dict = Field(default_factory=dict)


FILTER_KEYS = {"store", "genres", "games_only", "keywords", "exclude_keywords", "publishers", "price", "min_ratings",
               "chart_countries", "released_after"}


def _clean_filters(f: dict) -> dict:
    out = {k: v for k, v in (f or {}).items() if k in FILTER_KEYS and v not in (None, "", [])}
    if out.get("store") not in (None, "ios", "google_play", "all"):
        raise HTTPException(422, "store must be ios, google_play or all")
    if out.get("price") not in (None, "free", "paid", "any"):
        raise HTTPException(422, "price must be free, paid or any")
    for k in ("genres", "keywords", "exclude_keywords", "chart_countries"):
        if k in out:
            if isinstance(out[k], str):
                out[k] = [x.strip() for x in out[k].split(",") if x.strip()]
            out[k] = [str(x)[:80] for x in out[k]][:30]
    if "publishers" in out:
        out["publishers"] = [int(x) for x in out["publishers"]][:50]
    if "min_ratings" in out:
        out["min_ratings"] = max(0, int(out["min_ratings"]))
    if "released_after" in out:
        dt.date.fromisoformat(str(out["released_after"]))
    return out


def segment_query(f: dict):
    q = select(App)
    if f.get("store") in ("ios", "google_play"):
        q = q.where(App.store == f["store"])
    if f.get("games_only"):
        q = q.where(App.is_game.is_(True))
    if f.get("genres"):
        q = q.where(or_(App.primary_genre.in_(f["genres"]), App.primary_genre_id.in_(f["genres"])))
    if f.get("keywords"):
        q = q.where(or_(*[or_(App.name.ilike(f"%{k}%"), App.description.ilike(f"%{k}%")) for k in f["keywords"]]))
    for k in f.get("exclude_keywords", []):
        q = q.where(~App.name.ilike(f"%{k}%"))
    if f.get("publishers"):
        q = q.where(App.publisher_id.in_(f["publishers"]))
    if f.get("price") == "free":
        q = q.where(or_(App.price.is_(None), App.price == 0))
    elif f.get("price") == "paid":
        q = q.where(App.price > 0)
    if f.get("min_ratings"):
        q = q.where(App.rating_count >= f["min_ratings"])
    if f.get("released_after"):
        q = q.where(App.release_date >= dt.date.fromisoformat(str(f["released_after"])))
    if f.get("chart_countries"):
        since = dt.datetime.utcnow() - dt.timedelta(days=3)
        q = q.where(App.id.in_(select(RankSnapshot.app_id).where(RankSnapshot.country.in_([c.lower() for c in f["chart_countries"]]),
                                                                  RankSnapshot.captured_hour >= since)))
    return q


def _seg(db, user, seg_id) -> MarketSegment:
    s = db.get(MarketSegment, seg_id)
    if not s or s.org_id != user.org_id:
        raise HTTPException(404, "Segment not found")
    return s


@router.get("/segments")
def list_segments(user: User = Depends(current_user), db: Session = Depends(get_db)):
    segs = list(db.scalars(select(MarketSegment).where(MarketSegment.org_id == user.org_id).order_by(MarketSegment.name)))
    return {"data": [{"id": s.id, "name": s.name, "filters": s.filters, "updated_at": s.updated_at.isoformat(),
                      "apps": db.scalar(select(func.count()).select_from(segment_query(s.filters).subquery()))} for s in segs]}


@router.post("/segments")
def create_segment(body: SegmentIn, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    s = MarketSegment(org_id=user.org_id, name=body.name.strip(), filters=_clean_filters(body.filters), created_by=user.id)
    db.add(s)
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="segment.create", target=body.name[:100], meta=s.filters))
    db.commit()
    return {"id": s.id, "name": s.name, "filters": s.filters}


@router.put("/segments/{seg_id}")
def update_segment(seg_id: int, body: SegmentIn, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    s = _seg(db, user, seg_id)
    s.name, s.filters, s.updated_at = body.name.strip(), _clean_filters(body.filters), utcnow()
    db.commit()
    return {"id": s.id, "name": s.name, "filters": s.filters}


@router.delete("/segments/{seg_id}")
def delete_segment(seg_id: int, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    s = _seg(db, user, seg_id)
    db.delete(s)
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="segment.delete", target=str(seg_id), meta={}))
    db.commit()
    return {"deleted": seg_id}


@router.post("/segments/preview")
def preview_segment(body: SegmentIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _segment_report(db, user, _clean_filters(body.filters), body.name)


@router.get("/segments/{seg_id}/report")
def segment_report(seg_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = _seg(db, user, seg_id)
    return {**_segment_report(db, user, s.filters, s.name), "id": s.id}


def _segment_report(db: Session, user: User, f: dict, name: str) -> dict:
    total = db.scalar(select(func.count()).select_from(segment_query(f).subquery())) or 0
    apps = list(db.scalars(segment_query(f).options(joinedload(App.publisher))
                           .order_by(App.rating_count.desc().nullslast()).limit(500)).unique())
    ids = [a.id for a in apps]
    est = {e.app_id: e for e in db.scalars(select(AppgazersEstimate).where(AppgazersEstimate.app_id.in_(ids)))}
    counters = dict(db.execute(select(PlayListing.app_id, PlayListing.max_installs).where(PlayListing.app_id.in_(ids))).all())
    since = dt.datetime.utcnow() - dt.timedelta(days=3)
    charting = dict(db.execute(select(RankSnapshot.app_id, func.min(RankSnapshot.rank)).where(
        RankSnapshot.app_id.in_(ids), RankSnapshot.captured_hour >= since).group_by(RankSnapshot.app_id)).all())
    rev = sum((est[i].revenue_mid or 0) for i in ids if i in est and est[i].status in ("estimated", "below_floor"))
    dls = sum((est[i].downloads_mid or 0) for i in ids if i in est and est[i].status in ("estimated", "below_floor"))
    pubs, genres = {}, {}
    for a in apps:
        e = est.get(a.id)
        r = (e.revenue_mid or 0) if e else 0
        key = a.publisher.name if a.publisher else "Unknown"
        p = pubs.setdefault(key, {"name": key, "id": a.publisher.id if a.publisher else None, "apps": 0, "revenue": 0.0, "ratings": 0})
        p["apps"] += 1
        p["revenue"] += r
        p["ratings"] += a.rating_count or 0
        g = genres.setdefault(a.primary_genre or "Other", {"genre": a.primary_genre or "Other", "apps": 0, "revenue": 0.0})
        g["apps"] += 1
        g["revenue"] += r
    rows = [{**_brief(a), "best_rank": charting.get(a.id), "revenue_display": est[a.id].revenue_display if a.id in est else "",
             "revenue_mid": est[a.id].revenue_mid if a.id in est else None,
             "downloads_display": est[a.id].downloads_display if a.id in est else "", "installs_counter": counters.get(a.id),
             "release_date": a.release_date.isoformat() if a.release_date else None} for a in apps]
    return {"name": name, "filters": f,
            "summary": {"apps": total, "listed": len(apps), "charting": len(charting), "est_revenue": rev, "est_downloads": dls,
                        "estimated_apps": sum(1 for i in ids if i in est and est[i].status in ("estimated", "below_floor")),
                        "total_ratings": sum(a.rating_count or 0 for a in apps),
                        "publishers": len(pubs), "play_installs": sum(v for v in counters.values() if v) or None},
            "apps": sorted(rows, key=lambda r: -(r["revenue_mid"] or 0) - (r["rating_count"] or 0) / 1e9)[:100],
            "publishers": sorted(pubs.values(), key=lambda p: (-p["revenue"], -p["ratings"]))[:20],
            "genres": sorted(genres.values(), key=lambda g: (-g["revenue"], -g["apps"]))}


# ------------------------------------------------------------------ acquisition sources (first-party)
SOURCE_ALIASES = {
    "source": "source", "traffic source": "source", "acquisition channel": "source", "channel": "source", "source type": "source",
    "downloads": "downloads", "installs": "downloads", "store listing acquirers": "downloads", "acquisitions": "downloads",
    "first-time downloads": "downloads", "first time downloads": "downloads", "installers": "downloads", "units": "downloads",
    "visitors": "visitors", "store listing visitors": "visitors", "product page views": "visitors", "impressions": "visitors",
    "date": "date", "day": "date",
}


class AcqIn(BaseModel):
    csv: str = Field(min_length=1, max_length=2000000)
    source: str = Field(default="Google Play Console · Store listing acquisition", min_length=3, max_length=100)
    preview: bool = True


@router.post("/acquisition/{app_id}/import")
def import_acquisition(app_id: int, body: AcqIn, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    own = db.get(TrackedApp, (user.org_id, app_id))
    if not own or own.kind != "own":
        raise HTTPException(404, "Add this app to My Applications as your own app first.")
    reader = csv.DictReader(io.StringIO(body.csv.lstrip("﻿")))
    cols = {SOURCE_ALIASES.get((h or "").strip().lower()): h for h in (reader.fieldnames or []) if SOURCE_ALIASES.get((h or "").strip().lower())}
    if not {"date", "source", "downloads"}.issubset(cols):
        raise HTTPException(422, "CSV needs date, source and downloads columns. Accepted names: Date; Acquisition channel / "
                                 "Traffic source / Source type; Store listing acquirers / Installs / First-time downloads / Units. "
                                 "Optional: Store listing visitors / Product page views.")
    parsed, seen = [], set()
    for i, r in enumerate(reader, 2):
        if i > 50001:
            raise HTTPException(422, "Maximum 50,000 rows per import.")
        try:
            day = dt.date.fromisoformat((r[cols["date"]] or "").strip()[:10])
            src = re.sub(r"\s+", " ", (r[cols["source"]] or "").strip())[:80]
            dl = (r[cols["downloads"]] or "").strip().replace(",", "")
            if not src or not re.fullmatch(r"\d+(\.0+)?", dl) or day >= dt.date.today():
                raise ValueError()
            vis = None
            if "visitors" in cols and (r.get(cols["visitors"]) or "").strip():
                vs = r[cols["visitors"]].strip().replace(",", "")
                if not re.fullmatch(r"\d+(\.0+)?", vs):
                    raise ValueError()
                vis = int(float(vs))
        except (ValueError, TypeError, AttributeError, KeyError):
            raise HTTPException(422, f"Invalid row {i}: use a completed past date (YYYY-MM-DD), a source name and a whole number.")
        key = (day, src.lower())
        if key in seen:
            raise HTTPException(422, f"Duplicate date and source on row {i}.")
        seen.add(key)
        parsed.append((day, src, int(float(dl)), vis))
    if not parsed:
        raise HTTPException(422, "CSV has no data rows.")
    by_src = {}
    for _, s, d, _v in parsed:
        by_src[s] = by_src.get(s, 0) + d
    summary = {"rows": len(parsed), "from": str(min(p[0] for p in parsed)), "to": str(max(p[0] for p in parsed)),
               "sources": sorted(by_src.items(), key=lambda x: -x[1]), "total": sum(by_src.values()), "source": body.source}
    if body.preview:
        return {"preview": True, **summary}
    for day, src, dl, vis in parsed:
        row = db.scalar(select(OwnedAcquisition).where(OwnedAcquisition.org_id == user.org_id, OwnedAcquisition.app_id == app_id,
                                                       OwnedAcquisition.day == day, OwnedAcquisition.source == src))
        if not row:
            row = OwnedAcquisition(org_id=user.org_id, app_id=app_id, day=day, source=src, downloads=dl)
            db.add(row)
        row.downloads, row.visitors, row.import_source, row.imported_at = dl, vis, body.source, utcnow()
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="acquisition.import", target=str(app_id),
                    meta={k: v for k, v in summary.items() if k != "sources"}))
    db.commit()
    return {"preview": False, **summary}


@router.get("/acquisition")
def acquisition_apps(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The organization's own apps with how much acquisition data each has."""
    own = list(db.scalars(select(TrackedApp).where(TrackedApp.org_id == user.org_id, TrackedApp.kind == "own")))
    stats = dict((i, (n, f, l)) for i, n, f, l in db.execute(
        select(OwnedAcquisition.app_id, func.count(OwnedAcquisition.id), func.min(OwnedAcquisition.day), func.max(OwnedAcquisition.day))
        .where(OwnedAcquisition.org_id == user.org_id).group_by(OwnedAcquisition.app_id)).all())
    apps = {a.id: a for a in db.scalars(select(App).options(joinedload(App.publisher)).where(App.id.in_([t.app_id for t in own])))}
    return {"data": [{**_brief(apps[t.app_id]), "rows": stats.get(t.app_id, (0,))[0],
                      "from": stats[t.app_id][1].isoformat() if t.app_id in stats else None,
                      "to": stats[t.app_id][2].isoformat() if t.app_id in stats else None} for t in own if t.app_id in apps]}


@router.get("/acquisition/{app_id}")
def acquisition(app_id: int, granularity: str = Query("week", pattern="^(day|week|month)$"),
                user: User = Depends(current_user), db: Session = Depends(get_db)):
    own = db.get(TrackedApp, (user.org_id, app_id))
    if not own or own.kind != "own":
        raise HTTPException(404, "Acquisition sources are available for your own apps (first-party console data).")
    rows = list(db.scalars(select(OwnedAcquisition).where(OwnedAcquisition.org_id == user.org_id,
                                                           OwnedAcquisition.app_id == app_id).order_by(OwnedAcquisition.day)))

    def bucket(d: dt.date) -> str:
        if granularity == "day":
            return d.isoformat()
        if granularity == "week":
            return (d - dt.timedelta(days=d.weekday())).isoformat()
        return d.replace(day=1).isoformat()
    series, totals, vis = {}, {}, {}
    for r in rows:
        b = series.setdefault(bucket(r.day), {})
        b[r.source] = b.get(r.source, 0) + r.downloads
        totals[r.source] = totals.get(r.source, 0) + r.downloads
        if r.visitors is not None:
            vis[r.source] = vis.get(r.source, 0) + r.visitors
    grand = sum(totals.values())
    sources = [{"source": s, "downloads": d, "share": d / grand if grand else None, "visitors": vis.get(s),
                "conversion": d / vis[s] if vis.get(s) else None} for s, d in sorted(totals.items(), key=lambda x: -x[1])]
    return {"sources": sources, "series": [{"period": k, **v} for k, v in sorted(series.items())],
            "summary": {"total": grand, "days": len({r.day for r in rows}),
                        "from": rows[0].day.isoformat() if rows else None, "to": rows[-1].day.isoformat() if rows else None,
                        "import_source": rows[-1].import_source if rows else ""},
            "meta": {"provenance": "first_party", "granularity": granularity}}
