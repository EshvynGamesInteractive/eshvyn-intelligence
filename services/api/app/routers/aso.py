from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.discovery import discover
from app.models import App, KeywordRank, User, utcnow
from app.play_ingest import upsert
from app.serializers import app_row
from app.security import current_user, require_role
from collectors.google_play import GooglePlayProvider
from collectors.base import ProviderError

router = APIRouter(prefix="/api/aso", tags=["aso"])


class KeywordIn(BaseModel):
    term: str = Field(min_length=2, max_length=200)
    country: str = Field(default="pk", pattern="^[a-z]{2}$")
    store: str = Field(default="google_play", pattern="^(google_play|ios)$")


@router.post("/research")
def research(body: KeywordIn, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    term = body.term.strip().lower()
    if len(term) < 2 or "://" in term:
        raise HTTPException(422, "Enter a keyword, not a store link.")
    try:
        apps, meta = discover(db, term, body.store, body.country, "apps", resolve_target=False)
    except ProviderError as exc:
        raise HTTPException(502, str(exc))
    suggestions = []
    if body.store == "google_play":
        try:
            suggestions = GooglePlayProvider().suggest(term, body.country)
        except ProviderError as exc:
            meta.setdefault("warnings", []).append("Suggestions unavailable: " + str(exc))
    hour = utcnow().replace(minute=0, second=0, microsecond=0)
    # No results are not evidence that all previously observed apps disappeared.
    if apps:
        db.query(KeywordRank).filter_by(term=term, store=body.store, country=body.country, captured_hour=hour).delete()
        for position, a in enumerate(apps, 1):
            db.add(KeywordRank(term=term, store=body.store, country=body.country, captured_hour=hour,
                               app_id=a.id, position=position))
        db.commit()
    return {"data": [{**app_row(a), "position": i} for i, a in enumerate(apps, 1)], "suggestions": suggestions,
            "meta": {**meta, "term": term, "note": "Observed public search-result order (English, selected storefront). Not search volume, downloads, or a personalized-device ranking."}}


@router.get("/history")
def history(term: str = Query(..., min_length=2, max_length=200), country: str = "pk", store: str = "google_play",
            user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.execute(select(KeywordRank, App.name).join(App, App.id == KeywordRank.app_id)
                      .where(KeywordRank.term == term.strip().lower(), KeywordRank.country == country,
                             KeywordRank.store == store).order_by(KeywordRank.captured_hour.desc(), KeywordRank.position).limit(1000)).all()
    return {"data": [{"app_id": k.app_id, "name": name, "position": k.position, "captured_at": k.captured_hour.isoformat()}
                     for k, name in rows]}


@router.post("/similar/{app_id}")
def similar(app_id: int, country: str = Query("pk", pattern="^[a-z]{2}$"),
            user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    a = db.get(App, app_id)
    if not a:
        raise HTTPException(404, "App not found")
    if a.store == "google_play":
        try:
            rows = GooglePlayProvider().similar(a.external_id, country)
            apps = [upsert(db, row, country) for row in rows if row.get("appId") and row["appId"] != a.external_id]
            db.commit()
        except ProviderError as exc:
            raise HTTPException(502, str(exc))
        basis = "Google Play public similar-app recommendations"
    else:
        apps = db.scalars(select(App).where(App.store == a.store, App.primary_genre_id == a.primary_genre_id,
                                           App.id != a.id).order_by(App.rating_count.desc()).limit(20)).all()
        basis = "Collected apps in the same Apple category; not Apple's recommendations"
    return {"data": [app_row(x) for x in apps], "meta": {"basis": basis, "country": country, "fetched_at": utcnow().isoformat()}}
