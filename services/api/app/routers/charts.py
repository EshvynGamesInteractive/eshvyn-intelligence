from __future__ import annotations

import datetime as dt
from collections import Counter, defaultdict
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.db import get_db
from app.models import App, Category, RankSnapshot, User
from app.reference import GAME_SUBGENRES, PUZZLE_GENRE_ID
from app.security import current_user
from app import estimates as est_mod
from app.serializers import app_row

router = APIRouter(prefix="/api", tags=["charts"])


def _latest_hour(db: Session, country: str, category_id: str, chart: str, before: Optional[dt.datetime] = None):
    q = select(func.max(RankSnapshot.captured_hour)).where(
        RankSnapshot.country == country, RankSnapshot.category_id == category_id, RankSnapshot.chart == chart)
    if before:
        q = q.where(RankSnapshot.captured_hour < before)
    return db.scalar(q)


def _chart_rows(db: Session, country: str, category_id: str, chart: str, hour: dt.datetime):
    rows = db.execute(select(RankSnapshot, App).join(App, App.id == RankSnapshot.app_id)
                      .options(joinedload(App.publisher))
                      .where(RankSnapshot.country == country, RankSnapshot.category_id == category_id,
                             RankSnapshot.chart == chart, RankSnapshot.captured_hour == hour)
                      .order_by(RankSnapshot.rank)).all()
    return rows


@router.get("/charts")
def top_chart(country: str = Query("us", min_length=2, max_length=2), category_id: str = "0",
              chart: str = Query("free", pattern="^(free|paid|grossing)$"), date: Optional[dt.date] = None,
              _: User = Depends(current_user), db: Session = Depends(get_db)):
    country = country.lower()
    end = dt.datetime.combine(date + dt.timedelta(days=1), dt.time()) if date else None
    hour = _latest_hour(db, country, category_id, chart, before=end)
    if not hour:
        return {"data": [], "meta": {"captured_at": None, "message": "No snapshot collected for this chart yet."}}
    prev_hour = _latest_hour(db, country, category_id, chart, before=hour - dt.timedelta(hours=20))
    prev = {}
    if prev_hour:
        prev = dict(db.execute(select(RankSnapshot.app_id, RankSnapshot.rank).where(
            RankSnapshot.country == country, RankSnapshot.category_id == category_id, RankSnapshot.chart == chart,
            RankSnapshot.captured_hour == prev_hour)).all())
    data = []
    rows = _chart_rows(db, country, category_id, chart, hour)
    est = est_mod.load(db, [a.id for _, a in rows], country if country in ("us", "pk") else "us")
    for snap, app in rows:
        row = app_row(app, est=est.get(app.id))
        row["rank"] = snap.rank
        row["rank_change"] = (prev[app.id] - snap.rank) if app.id in prev else None
        row["is_new"] = bool(prev_hour) and app.id not in prev
        data.append(row)
    return {"data": data, "meta": {"captured_at": hour.isoformat(), "compared_to": prev_hour.isoformat() if prev_hour else None,
                                   "provenance": "observed", "source": "apple_itunes_rss", "country": country,
                                   "category_id": category_id, "chart": chart}}


@router.get("/charts/coverage")
def coverage(_: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.execute(select(RankSnapshot.country, RankSnapshot.category_id, RankSnapshot.chart,
                             func.max(RankSnapshot.captured_hour), func.count(func.distinct(RankSnapshot.captured_hour)))
                      .group_by(RankSnapshot.country, RankSnapshot.category_id, RankSnapshot.chart)).all()
    return {"data": [{"country": c, "category_id": g, "chart": ch, "latest": t.isoformat(), "snapshots": n}
                     for c, g, ch, t, n in rows]}


@router.get("/trending")
def trending(country: str = "us", category_id: str = "0", chart: str = "free", days: int = Query(7, ge=1, le=90),
             _: User = Depends(current_user), db: Session = Depends(get_db)):
    """Biggest rank gains between the oldest snapshot inside the window and the latest snapshot."""
    latest = _latest_hour(db, country, category_id, chart)
    if not latest:
        return {"data": [], "meta": {"message": "No data yet"}}
    start = db.scalar(select(func.min(RankSnapshot.captured_hour)).where(
        RankSnapshot.country == country, RankSnapshot.category_id == category_id, RankSnapshot.chart == chart,
        RankSnapshot.captured_hour >= latest - dt.timedelta(days=days)))
    if start == latest:
        return {"data": [], "meta": {"message": "Need at least two snapshots in the window; history builds up daily.",
                                     "captured_at": latest.isoformat()}}
    def ranks(h):
        return dict(db.execute(select(RankSnapshot.app_id, RankSnapshot.rank).where(
            RankSnapshot.country == country, RankSnapshot.category_id == category_id, RankSnapshot.chart == chart,
            RankSnapshot.captured_hour == h)).all())
    old, new = ranks(start), ranks(latest)
    apps = {a.id: a for a in db.scalars(select(App).options(joinedload(App.publisher)).where(App.id.in_(new.keys())))}
    movers = []
    est = est_mod.load(db, list(new.keys()), country if country in ("us", "pk") else "us")
    for app_id, r in new.items():
        before = old.get(app_id, 101)  # outside top 100 => treat as 101
        movers.append({**app_row(apps[app_id], est=est.get(app_id)), "rank": r, "previous_rank": old.get(app_id), "change": before - r})
    movers.sort(key=lambda x: -x["change"])
    return {"data": movers[:50], "meta": {"from": start.isoformat(), "to": latest.isoformat(), "provenance": "observed"}}


@router.get("/pakistan/games")
def pakistan_games(chart: str = Query("free", pattern="^(free|paid|grossing)$"), exclude_puzzle: bool = True,
                   _: User = Depends(current_user), db: Session = Depends(get_db)):
    """Pakistan App Store game charts (overall Games + all sub-genres), de-duplicated, with genre mix."""
    cats = ["6014"] + GAME_SUBGENRES
    seen = {}
    captured = None
    for cat in cats:
        hour = _latest_hour(db, "pk", cat, chart)
        if not hour:
            continue
        captured = max(captured, hour) if captured else hour
        for snap, app in _chart_rows(db, "pk", cat, chart, hour):
            if exclude_puzzle and app.primary_genre_id == PUZZLE_GENRE_ID:
                continue
            key = app.id
            entry = seen.get(key)
            label = "overall_games" if cat == "6014" else cat
            if not entry:
                seen[key] = entry = {**app_row(app), "ranks": {}}
            entry["ranks"][label] = snap.rank
    est = est_mod.load(db, list(seen.keys()), "pk")
    for app_id, entry in seen.items():
        e = est.get(app_id, {})
        entry["downloads_lifetime"] = est_mod.metric_or_reason(e, "downloads_lifetime")
        entry["downloads_30d"] = est_mod.metric_or_reason(e, "downloads_30d")
    rows = sorted(seen.values(), key=lambda r: (r["ranks"].get("overall_games", 999), min(r["ranks"].values())))
    names = {c.external_id: c.name for c in db.scalars(select(Category).where(Category.store == "ios"))}
    genre_mix = Counter(r["primary_genre"] or names.get(r["primary_genre_id"] or "", "Unknown") for r in rows)
    pub_counts = Counter((r["publisher"] or {}).get("name", "Unknown") for r in rows)
    return {"data": rows, "meta": {
        "captured_at": captured.isoformat() if captured else None, "chart": chart, "exclude_puzzle": exclude_puzzle,
        "genre_mix": genre_mix.most_common(), "top_publishers": pub_counts.most_common(15),
        "limitations": ["Shows games charting in the Pakistan App Store (top 100 per sub-genre).",
                        "Publisher country (Pakistani studios) is not exposed by Apple's public APIs; "
                        "classification requires DSA trader data or manual verification (planned).",
                        "Google Play Pakistan data awaits a licensed provider."]}}
