"""Steam (PC) intelligence from free public endpoints. Observed only: no unit-sales or revenue estimates."""
from __future__ import annotations

import datetime as dt
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.ingest import _finish_job, _start_job
from app.models import AuditLog, DataSource, SteamGame, SteamSnapshot, TrackedSteamGame, User, utcnow
from app.security import current_user, require_role
from collectors.base import ProviderError
from collectors.steam import SteamProvider

router = APIRouter(prefix="/api/steam", tags=["steam"])


def _ensure_source(db: Session) -> None:
    if not db.get(DataSource, SteamProvider.info.key):
        i = SteamProvider.info
        db.add(DataSource(key=i.key, name=i.name, kind=i.kind, status="active", terms_url=i.terms_url, notes=i.notes))
        db.commit()


def game_out(g: SteamGame) -> dict:
    return {"id": g.id, "appid": g.appid, "name": g.name, "app_type": g.app_type, "developers": g.developers, "publishers": g.publishers,
            "genres": g.genres, "categories": g.categories, "release_date": g.release_date, "coming_soon": g.coming_soon,
            "is_free": g.is_free, "price": g.price_final, "currency": g.currency, "discount_pct": g.discount_pct,
            "header_image": g.header_image, "short_description": g.short_description,
            "store_url": f"https://store.steampowered.com/app/{g.appid}/",
            "observed": {"current_players": g.current_players, "review_total": g.review_total,
                         "review_positive": g.review_positive, "review_score_desc": g.review_score_desc,
                         "positive_share": round(g.review_positive / g.review_total, 3)
                         if g.review_total and g.review_positive is not None else None},
            "unavailable": {"units_sold": "Not public on Steam; Eshvyn does not estimate it",
                            "revenue": "Not public on Steam; Eshvyn does not estimate it"},
            "enriched_at": g.enriched_at.isoformat() if g.enriched_at else None}


def refresh_game(db: Session, g: SteamGame, provider: Optional[SteamProvider] = None) -> SteamGame:
    p = provider or SteamProvider(per_second=1.0)
    d = p.details(g.appid)
    if d:
        g.app_type = d.get("type") or ""
        for k in ("name", "developers", "publishers", "genres", "categories", "release_date", "coming_soon", "is_free",
                  "price_final", "currency", "discount_pct", "header_image", "short_description"):
            setattr(g, k, d[k])
    rs = p.review_summary(g.appid)
    if rs:
        g.review_total, g.review_positive, g.review_score_desc = rs["total"], rs["positive"], rs["score_desc"]
    elif d and d.get("recommendations") is not None:
        # Fallback: public count of positive recommendations (total reviews unknown)
        g.review_positive, g.review_total, g.review_score_desc = d["recommendations"], None, "positive recommendations only"
    g.current_players = p.current_players(g.appid)
    g.enriched_at = utcnow()
    today = dt.date.today()
    snap = db.scalar(select(SteamSnapshot).where(SteamSnapshot.game_id == g.id, SteamSnapshot.captured_on == today))
    if not snap:
        snap = SteamSnapshot(game_id=g.id, captured_on=today)
        db.add(snap)
    snap.current_players, snap.review_total, snap.review_positive = g.current_players, g.review_total, g.review_positive
    snap.price_final, snap.discount_pct = g.price_final, g.discount_pct
    db.commit()
    return g


class SearchIn(BaseModel):
    query: str = Field(min_length=2, max_length=200)


@router.post("/search")
def search(body: SearchIn, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    _ensure_source(db)
    p = SteamProvider(per_second=1.0)
    job = _start_job(db, p.info.key, "steam_search", {"query": body.query})
    term = body.query.strip()
    try:
        if term.isdigit() or "store.steampowered.com/app/" in term:
            import re
            m = re.search(r"(\d+)", term.split("/app/")[-1])
            items = [{"appid": int(m.group(1)), "name": ""}] if m else []
        else:
            items = p.search(term)
        games = []
        for it in items[:15]:
            g = db.scalar(select(SteamGame).where(SteamGame.appid == it["appid"]))
            if not g:
                g = SteamGame(appid=it["appid"], name=it["name"] or str(it["appid"]), price_final=it.get("price_final"),
                              currency=it.get("currency", ""), header_image=it.get("tiny_image", ""))
                db.add(g)
                db.commit()
            games.append(g)
        for g in games[:5]:  # details for the first five results immediately
            refresh_game(db, g, p)
        _finish_job(db, job, p.requests_made, len(games), [])
    except ProviderError as exc:
        db.rollback()
        _finish_job(db, job, p.requests_made, 0, [str(exc)])
        raise HTTPException(502, "Steam request failed: " + str(exc))
    tracked = {t.game_id: t.kind for t in db.scalars(select(TrackedSteamGame).where(TrackedSteamGame.org_id == user.org_id))}
    return {"data": [{**game_out(g), "tracked_kind": tracked.get(g.id)} for g in games],
            "meta": {"source": "steam_public", "live": True, "message": "" if games else "No Steam apps matched."}}


@router.get("/games/{game_id}")
def game(game_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    g = db.get(SteamGame, game_id)
    if not g:
        raise HTTPException(404, "Game not found")
    snaps = db.scalars(select(SteamSnapshot).where(SteamSnapshot.game_id == g.id).order_by(SteamSnapshot.captured_on))
    t = db.get(TrackedSteamGame, (user.org_id, g.id))
    return {**game_out(g), "tracked_kind": t.kind if t else None,
            "history": [{"date": s.captured_on.isoformat(), "current_players": s.current_players,
                         "review_total": s.review_total, "review_positive": s.review_positive,
                         "price": s.price_final, "discount_pct": s.discount_pct} for s in snaps]}


@router.post("/games/{game_id}/refresh")
def refresh(game_id: int, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    g = db.get(SteamGame, game_id)
    if not g:
        raise HTTPException(404, "Game not found")
    try:
        refresh_game(db, g)
    except ProviderError as exc:
        raise HTTPException(502, "Steam request failed: " + str(exc))
    return game_out(g)


class TrackIn(BaseModel):
    kind: str = Field(default="competitor", pattern="^(own|competitor)$")


@router.post("/games/{game_id}/track")
def track(game_id: int, body: TrackIn, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    if not db.get(SteamGame, game_id):
        raise HTTPException(404, "Game not found")
    t = db.get(TrackedSteamGame, (user.org_id, game_id)) or TrackedSteamGame(org_id=user.org_id, game_id=game_id)
    t.kind = body.kind
    db.add(t)
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="steam.track", target=str(game_id)))
    db.commit()
    return {"ok": True}


@router.delete("/games/{game_id}/track")
def untrack(game_id: int, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    t = db.get(TrackedSteamGame, (user.org_id, game_id))
    if t:
        db.delete(t)
        db.commit()
    return {"ok": True}


@router.get("/tracked")
def tracked(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(TrackedSteamGame).where(TrackedSteamGame.org_id == user.org_id))
    return {"data": [{**game_out(t.game), "tracked_kind": t.kind} for t in rows]}


def refresh_all_tracked(db: Session) -> dict:
    p = SteamProvider(per_second=1.0)
    ids = set(db.scalars(select(TrackedSteamGame.game_id)))
    done, failed = 0, []
    for g in db.scalars(select(SteamGame).where(SteamGame.id.in_(list(ids)))).all():
        try:
            refresh_game(db, g, p)
            done += 1
        except ProviderError as exc:
            db.rollback()
            failed.append(f"{g.name}: {exc}")
    return {"refreshed": done, "failed": failed}
