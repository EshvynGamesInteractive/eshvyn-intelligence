"""Game IQ pages built from public data already collected: store genres, subgenres (Game IQ mechanic tags inside a
store genre), listing features, chart trends of mechanics over the stored chart history, and emerging genres.

Charts: the overall Games charts (Google Play 'GAME', App Store '6014'), Top Free + Top Grossing. A "position" is one
game in one chart snapshot. Every share is over what this database collected; nothing is projected or estimated."""
from __future__ import annotations

import datetime as dt
from collections import Counter, defaultdict
from statistics import median
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import gameiq
from app.db import get_db
from app.models import App, AppTag, RankSnapshot, User
from app.security import current_user

router = APIRouter(prefix="/api/gameiq", tags=["gameiq"])
GAME_CATS = {"google_play": "GAME", "ios": "6014"}
CHARTS = ("free", "grossing")
STORE = Query("google_play", pattern="^(google_play|ios)$")
COUNTRY = Query("pk", pattern="^[a-z]{2}$")


def daily_chart_apps(db: Session, store: str, country: str) -> Dict[dt.date, List[int]]:
    """For each day with data: the game app IDs in that day's last Top Free and Top Grossing snapshot (positions, so an
    app in both charts counts twice)."""
    cat = GAME_CATS[store]
    hours = db.execute(select(RankSnapshot.chart, RankSnapshot.captured_hour).where(
        RankSnapshot.store == store, RankSnapshot.country == country, RankSnapshot.category_id == cat,
        RankSnapshot.chart.in_(CHARTS)).distinct()).all()
    last = {}
    for chart, hour in hours:
        k = (chart, hour.date())
        if k not in last or hour > last[k]:
            last[k] = hour
    out: Dict[dt.date, List[int]] = defaultdict(list)
    for (chart, day), hour in last.items():
        out[day] += list(db.scalars(select(RankSnapshot.app_id).where(
            RankSnapshot.store == store, RankSnapshot.country == country, RankSnapshot.category_id == cat,
            RankSnapshot.chart == chart, RankSnapshot.captured_hour == hour)))
    return dict(sorted(out.items()))


def _games(db: Session, store: str) -> List[App]:
    return list(db.scalars(select(App).where(App.is_game.is_(True), App.store == store)))


def _stats(members: List[App]) -> dict:
    installs = [a.play_listing.min_installs for a in members if getattr(a, "play_listing", None) and a.play_listing.min_installs]
    ratings = [a.rating for a in members if a.rating]
    return {"median_install_bracket": median(installs) if installs else None,
            "avg_rating": round(sum(ratings) / len(ratings), 2) if ratings else None}


def share_table(groups: Dict[str, set], all_ids: List[int], chart: List[int], apps: Dict[int, App]) -> List[dict]:
    """Supply share (collected games) vs chart share (positions) per group, plus examples from the chart."""
    n_all, n_chart = max(1, len(all_ids)), max(1, len(chart))
    rows = []
    for name, ids in groups.items():
        pos = sum(1 for a in chart if a in ids)
        charting = sorted({a for a in chart if a in ids}, key=lambda i: -(apps[i].rating_count or 0) if i in apps else 0)
        sup = len(ids)
        rows.append({"name": name, "collected_games": sup, "supply_share": round(sup / n_all, 4),
                     "chart_positions": pos, "chart_share": round(pos / n_chart, 4),
                     "demand_supply_ratio": round((pos / n_chart) / (sup / n_all), 2) if sup and pos else (0.0 if sup else None),
                     **_stats([apps[i] for i in charting if i in apps]),
                     "examples": [{"id": i, "name": apps[i].name, "icon_url": apps[i].icon_url} for i in charting[:3] if i in apps]})
    return sorted(rows, key=lambda r: (-r["chart_positions"], -r["collected_games"], r["name"]))


def _latest(daily: Dict[dt.date, List[int]]) -> (Optional[dt.date], List[int]):
    if not daily:
        return None, []
    day = max(daily)
    return day, daily[day]


def _meta(store, country, day, chart, games, extra=None):
    return {"store": store, "country": country, "chart_day": str(day) if day else None, "chart_positions": len(chart),
            "collected_games": games, "charts": "Top Free + Top Grossing (Games)", **(extra or {})}


@router.get("/genres")
def genres(store: str = STORE, country: str = COUNTRY, _: User = Depends(current_user), db: Session = Depends(get_db)):
    games = _games(db, store)
    apps = {a.id: a for a in games}
    groups: Dict[str, set] = defaultdict(set)
    for a in games:
        groups[a.primary_genre or "Unknown"].add(a.id)
    day, chart = _latest(daily_chart_apps(db, store, country))
    return {"data": share_table(groups, list(apps), [c for c in chart if c in apps], apps),
            "meta": _meta(store, country, day, chart, len(games), {
                "definition": "Store genre as the developer chose it. Supply share = genre's share of collected games; chart share = "
                              "share of today's chart positions. Ratio > 1: more charting than its supply."})}


@router.get("/subgenres")
def subgenres(store: str = STORE, country: str = COUNTRY, genre: str = Query("", max_length=100),
              _: User = Depends(current_user), db: Session = Depends(get_db)):
    games = _games(db, store)
    genre_list = sorted({a.primary_genre for a in games if a.primary_genre})
    pick = genre or (genre_list[0] if genre_list else "")
    members = [a for a in games if a.primary_genre == pick]
    apps = {a.id: a for a in members}
    tags = gameiq.tag_map(db, list(apps))
    groups: Dict[str, set] = defaultdict(set)
    for aid in apps:
        mech = [t["tag"] for t in tags.get(aid, []) if t["scheme"] == "mechanic"]
        for m in mech or ["no mechanic tag"]:
            groups[m].add(aid)
    day, chart = _latest(daily_chart_apps(db, store, country))
    chart = [c for c in chart if c in apps]
    return {"data": share_table(groups, list(apps), chart, apps), "genres": genre_list, "genre": pick,
            "meta": _meta(store, country, day, chart, len(members), {
                "definition": f"Subgenre = Game IQ mechanic tag inside the store genre '{pick}'. A game can carry several tags. "
                              "Shares are within this genre only."})}


@router.get("/features")
def features(store: str = STORE, country: str = COUNTRY, _: User = Depends(current_user), db: Session = Depends(get_db)):
    games = _games(db, store)
    apps = {a.id: a for a in games}
    groups: Dict[str, set] = defaultdict(set)
    evidence: Dict[str, Counter] = defaultdict(Counter)
    for t in db.scalars(select(AppTag).where(AppTag.scheme == "feature", AppTag.app_id.in_(list(apps)))):
        groups[t.tag].add(t.app_id)
        evidence[t.tag].update(t.matched_terms or [])
    day, chart = _latest(daily_chart_apps(db, store, country))
    rows = share_table(groups, list(apps), [c for c in chart if c in apps], apps)
    for r in rows:
        r["top_phrases"] = [p for p, _ in evidence[r["name"]].most_common(4)]
    store_facts = {"free": sum(1 for a in games if not a.price), "paid": sum(1 for a in games if a.price),
                   "iap_known_yes": sum(1 for a in games if a.has_iap is True), "iap_unknown": sum(1 for a in games if a.has_iap is None)}
    return {"data": rows, "store_facts": store_facts,
            "meta": _meta(store, country, day, chart, len(games), {
                "definition": "Features the public listing text claims (phrase match, see top phrases). Not verified by playing; "
                              "a game that has a feature but does not mention it is not counted."})}


@router.get("/trending")
def trending(store: str = STORE, country: str = COUNTRY, scheme: str = Query("mechanic", pattern="^(mechanic|theme|feature|genre)$"),
             _: User = Depends(current_user), db: Session = Depends(get_db)):
    daily = daily_chart_apps(db, store, country)
    ids = {a for v in daily.values() for a in v}
    apps = {a.id: a for a in db.scalars(select(App).where(App.id.in_(ids)))} if ids else {}
    if scheme == "genre":
        labels = {a: [apps[a].primary_genre or "Unknown"] for a in apps}
    else:
        tm = gameiq.tag_map(db, list(apps))
        labels = {a: [t["tag"] for t in tm.get(a, []) if t["scheme"] == scheme] for a in apps}
    days = list(daily)
    series: Dict[str, List[Optional[float]]] = defaultdict(lambda: [0.0] * len(days))
    for i, d in enumerate(days):
        pos = [a for a in daily[d] if a in apps]
        c = Counter(l for a in pos for l in labels.get(a, []))
        for name, n in c.items():
            series[name][i] = round(n / max(1, len(pos)) * 100, 2)
    rows = []
    k = max(1, min(3, len(days) // 2))
    for name, vals in series.items():
        early, late = sum(vals[:k]) / k, sum(vals[-k:]) / k
        rows.append({"name": name, "series": vals, "early_share": round(early, 2), "recent_share": round(late, 2),
                     "change_pts": round(late - early, 2)})
    rows.sort(key=lambda r: -r["change_pts"])
    return {"data": rows, "days": [str(d) for d in days],
            "meta": {"store": store, "country": country, "scheme": scheme, "days_of_history": len(days), "window_days": k,
                     "charts": "Top Free + Top Grossing (Games)",
                     "definition": f"Share of each day's chart positions. Change = average of the last {k} days minus the first {k} days "
                                   "of stored history. Short history: treat as a direction, not a trend line."}}


@router.get("/emerging")
def emerging(store: str = STORE, country: str = COUNTRY, scheme: str = Query("genre", pattern="^(genre|mechanic)$"),
             days: int = Query(90, ge=30, le=365), _: User = Depends(current_user), db: Session = Depends(get_db)):
    """Where new games are appearing and charting: launches in the last N days vs the N days before, and chart positions
    held by games released in the last 2N days."""
    today = dt.date.today()
    games = [a for a in _games(db, store) if a.release_date]
    apps = {a.id: a for a in games}
    if scheme == "genre":
        labels = {a.id: [a.primary_genre or "Unknown"] for a in games}
    else:
        tm = gameiq.tag_map(db, list(apps))
        labels = {a: [t["tag"] for t in tm.get(a, []) if t["scheme"] == "mechanic"] for a in apps}
    recent, prior = Counter(), Counter()
    for a in games:
        age = (today - a.release_date).days
        for l in labels.get(a.id, []):
            if 0 <= age < days:
                recent[l] += 1
            elif days <= age < 2 * days:
                prior[l] += 1
    day, chart = _latest(daily_chart_apps(db, store, country))
    new_chart = Counter()
    examples: Dict[str, list] = defaultdict(list)
    for a in chart:
        g = apps.get(a)
        if g and (today - g.release_date).days < 2 * days:
            for l in labels.get(a, []):
                new_chart[l] += 1
                if all(e["id"] != a for e in examples[l]):
                    examples[l].append({"id": a, "name": g.name, "icon_url": g.icon_url, "release_date": str(g.release_date)})
    rows = []
    for name in set(recent) | set(prior) | set(new_chart):
        r, p = recent[name], prior[name]
        rows.append({"name": name, "launches_recent": r, "launches_prior": p,
                     "launch_growth_pct": round((r - p) / p * 100, 1) if p else None,
                     "new_games_in_chart": new_chart[name], "examples": examples[name][:3]})
    rows.sort(key=lambda x: (-x["new_games_in_chart"], -x["launches_recent"]))
    return {"data": rows,
            "meta": {**_meta(store, country, day, chart, len(games)), "scheme": scheme, "window_days": days,
                     "definition": f"Launches = collected games released in the last {days} days vs the {days} before (by store release "
                                   f"date). New games in chart = today's chart positions held by games released in the last {2*days} days. "
                                   "Only games this database collected; growth on small counts is noisy."}}
