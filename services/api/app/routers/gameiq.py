from __future__ import annotations

import datetime as dt
from collections import Counter, defaultdict
from statistics import median
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app import gameiq
from app.db import get_db
from app.models import App, AppTag, AuditLog, RankSnapshot, User
from app.security import current_user, require_role
from app.serializers import app_row

router = APIRouter(prefix="/api/gameiq", tags=["gameiq"])
PUZZLE = ("7012", "GAME_PUZZLE")


@router.get("/taxonomy")
def taxonomy(_: User = Depends(current_user), db: Session = Depends(get_db)):
    counts = dict(db.execute(select(AppTag.tag, func.count()).group_by(AppTag.tag)).all())
    return {"method": gameiq.METHOD, "schemes": {s: [{"tag": t, "phrases": p, "games": counts.get(t, 0)}
                                                     for t, p in tags.items()] for s, tags in gameiq.TAXONOMY.items()},
            "note": "Original Eshvyn taxonomy. Tags come from phrase matches in public titles/descriptions; matched phrases are stored as evidence."}


@router.post("/retag")
def retag(user: User = Depends(require_role("analyst")), db: Session = Depends(get_db)):
    n = gameiq.tag_apps(db)
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="gameiq.retag", meta={"games": n}))
    db.commit()
    return {"tagged_games": n}


def _latest_chart_apps(db: Session, store: str, country: str) -> List[int]:
    cats = ["GAME"] if store == "google_play" else ["6014"]
    ids = set()
    for chart in ("free", "grossing"):
        for cat in cats:
            hour = db.scalar(select(func.max(RankSnapshot.captured_hour)).where(
                RankSnapshot.store == store, RankSnapshot.country == country, RankSnapshot.category_id == cat,
                RankSnapshot.chart == chart))
            if hour:
                ids |= set(db.scalars(select(RankSnapshot.app_id).where(
                    RankSnapshot.store == store, RankSnapshot.country == country, RankSnapshot.category_id == cat,
                    RankSnapshot.chart == chart, RankSnapshot.captured_hour == hour)))
    return list(ids)


@router.get("/explorer")
def explorer(tag: List[str] = Query(default=[]), store: Optional[str] = Query(None, pattern="^(google_play|ios)$"),
             exclude_puzzle: bool = False, charting_in: Optional[str] = Query(None, pattern="^[a-z]{2}$"),
             page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
             _: User = Depends(current_user), db: Session = Depends(get_db)):
    q = select(App).options(joinedload(App.publisher)).where(App.is_game.is_(True))
    if store:
        q = q.where(App.store == store)
    for t in tag:  # AND across selected tags
        q = q.where(App.id.in_(select(AppTag.app_id).where(AppTag.tag == t)))
    if exclude_puzzle:
        q = q.where(App.id.notin_(select(AppTag.app_id).where(AppTag.tag == "puzzle")))
        q = q.where((App.primary_genre_id.is_(None)) | (App.primary_genre_id.notin_(PUZZLE)))
    if charting_in:
        q = q.where(App.id.in_(select(RankSnapshot.app_id).where(RankSnapshot.country == charting_in)))
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.order_by(App.rating_count.is_(None), App.rating_count.desc(), App.id)
                      .offset((page - 1) * page_size).limit(page_size)).unique().all()
    tags = gameiq.tag_map(db, [a.id for a in rows])
    return {"data": [{**app_row(a), "tags": tags.get(a.id, []),
                      "install_bracket": a.play_listing.installs if getattr(a, "play_listing", None) else None} for a in rows],
            "meta": {"total": total, "page": page, "page_size": page_size, "method": gameiq.METHOD}}


@router.get("/performance")
def performance(store: str = Query("google_play", pattern="^(google_play|ios)$"), country: str = Query("pk", pattern="^[a-z]{2}$"),
                scheme: str = Query("mechanic"), exclude_puzzle: bool = True,
                _: User = Depends(current_user), db: Session = Depends(get_db)):
    chart_ids = _latest_chart_apps(db, store, country)
    all_ids = list(db.scalars(select(App.id).where(App.is_game.is_(True), App.store == store)))
    tags = gameiq.tag_map(db, all_ids)
    if exclude_puzzle:
        puzzle = {a for a, ts in tags.items() if any(t["tag"] == "puzzle" for t in ts)}
        chart_ids = [a for a in chart_ids if a not in puzzle]
        all_ids = [a for a in all_ids if a not in puzzle]
    rows = gameiq.opportunity(chart_ids, all_ids, tags, scheme)
    apps = {a.id: a for a in db.scalars(select(App).options(joinedload(App.play_listing)).where(App.id.in_(chart_ids)))}
    for r in rows:
        members = [apps[i] for i in chart_ids if i in apps and any(t["tag"] == r["tag"] for t in tags.get(i, []))]
        installs = [m.play_listing.min_installs for m in members if getattr(m, "play_listing", None) and m.play_listing.min_installs]
        ratings = [m.rating for m in members if m.rating]
        r["median_install_bracket_in_chart"] = median(installs) if installs else None
        r["avg_rating_in_chart"] = round(sum(ratings) / len(ratings), 2) if ratings else None
        r["examples"] = [{"id": m.id, "name": m.name} for m in sorted(members, key=lambda m: -(m.rating_count or 0))[:3]]
    return {"data": [r for r in rows if r["tag"] != "puzzle" or not exclude_puzzle],
            "meta": {"store": store, "country": country, "chart_games": len(chart_ids), "collected_games": len(all_ids),
                     "method": gameiq.METHOD,
                     "definition": "demand_supply_ratio = (share of current Top Free + Top Grossing game positions with the tag) ÷ (share of all collected games with the tag). >1 means over-represented in charts relative to supply. Heuristic, not a forecast."}}


@router.get("/concepts")
def concepts(store: str = Query("google_play", pattern="^(google_play|ios)$"), country: str = Query("pk", pattern="^[a-z]{2}$"),
             limit: int = Query(30, ge=1, le=30), _: User = Depends(current_user), db: Session = Depends(get_db)):
    """Evidence-ranked non-puzzle concept list (mechanic × theme) for a six-month production roadmap."""
    chart_ids = _latest_chart_apps(db, store, country)
    all_ids = list(db.scalars(select(App.id).where(App.is_game.is_(True), App.store == store)))
    tags = gameiq.tag_map(db, all_ids)
    excluded = {"puzzle", "match-3", "word", "trivia", "hidden-object"}

    def pairs(app_id):
        ts = tags.get(app_id, [])
        if any(t["tag"] == "puzzle" for t in ts):
            return []
        mech = [t["tag"] for t in ts if t["scheme"] == "mechanic" and t["tag"] not in excluded]
        theme = [t["tag"] for t in ts if t["scheme"] == "theme"] or ["any-theme"]
        return [(m, th) for m in mech for th in theme]
    demand = Counter(p for a in chart_ids for p in pairs(a))
    supply = Counter(p for a in all_ids for p in pairs(a))
    nc, ns = max(1, len(chart_ids)), max(1, len(all_ids))
    apps = {a.id: a for a in db.scalars(select(App).where(App.id.in_(chart_ids)))}
    ranked = []
    for pair, d in demand.items():
        if d < 2:
            continue  # require at least two charting examples as evidence
        ratio = (d / nc) / (supply[pair] / ns)
        ranked.append((ratio * min(d, 10), pair, d, supply[pair], ratio))
    ranked.sort(reverse=True)
    out = []
    for i, (score, (mech, theme), d, sup, ratio) in enumerate(ranked[:limit]):
        ex = [apps[a] for a in chart_ids if a in apps and (mech, theme) in pairs(a)]
        ex.sort(key=lambda a: -(a.rating_count or 0))
        out.append({"rank": i + 1, "concept": f"{mech.replace('-', ' ').title()} × {theme.replace('-', ' ').title()}",
                    "mechanic": mech, "theme": theme, "charting_examples": d, "collected_supply": sup,
                    "demand_supply_ratio": round(ratio, 2),
                    "suggested_slot": f"Month {min(6, 1 + i // 5)}",
                    "evidence": [{"id": a.id, "name": a.name, "rating": a.rating} for a in ex[:3]]})
    return {"data": out, "meta": {"store": store, "country": country, "excludes": sorted(excluded),
            "method": "Rank mechanic×theme pairs by chart over-representation (demand/supply ratio) weighted by number of charting examples (capped at 10). Requires ≥2 charting examples. Slots spread top concepts 5 per month over six months.",
            "caveat": "Market evidence from public charts only. It does not account for production cost, team skills or revenue."}}
