from __future__ import annotations

import csv
import datetime as dt
import io
from collections import Counter
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.db import get_db
from app.ingest import collect_reviews, enrich_apps, search_and_ingest
from app.models import App, AppSnapshot, Publisher, RankSnapshot, Review, User
from app.security import current_user, require_role
from app.serializers import INSUFFICIENT, app_detail, app_row

router = APIRouter(prefix="/api/apps", tags=["apps"])

SORTS = {
    "name": App.name, "rating": App.rating, "rating_count": App.rating_count, "release_date": App.release_date,
    "updated": App.current_version_date, "price": App.price, "first_seen": App.first_seen,
}


def _explorer_query(q: Optional[str], is_game: Optional[bool], genre_ids: List[str], exclude_genre_ids: List[str],
                    price: Optional[str], min_rating: Optional[float], max_rating: Optional[float],
                    min_reviews: Optional[int], max_reviews: Optional[int], released_after: Optional[dt.date],
                    released_before: Optional[dt.date], updated_after: Optional[dt.date],
                    publisher_id: Optional[int], ranked_in: Optional[str], match: str):
    stmt = select(App).options(joinedload(App.publisher))
    hard = []  # always AND-ed (scope filters)
    soft = []  # combined with AND (match=all) or OR (match=any)
    if q:
        like = f"%{q.lower()}%"
        hard.append(or_(func.lower(App.name).like(like), func.lower(App.bundle_id).like(like),
                        App.publisher.has(func.lower(Publisher.name).like(like))))
    if is_game is not None:
        hard.append(App.is_game.is_(is_game))
    if genre_ids:
        hard.append(App.primary_genre_id.in_(genre_ids))
    if exclude_genre_ids:
        hard.append(or_(App.primary_genre_id.is_(None), App.primary_genre_id.notin_(exclude_genre_ids)))
    if publisher_id:
        hard.append(App.publisher_id == publisher_id)
    if ranked_in:
        sub = select(RankSnapshot.app_id).where(RankSnapshot.country == ranked_in).distinct()
        hard.append(App.id.in_(sub))
    if price == "free":
        soft.append(App.price == 0)
    elif price == "paid":
        soft.append(App.price > 0)
    if min_rating is not None:
        soft.append(App.rating >= min_rating)
    if max_rating is not None:
        soft.append(App.rating <= max_rating)
    if min_reviews is not None:
        soft.append(App.rating_count >= min_reviews)
    if max_reviews is not None:
        soft.append(App.rating_count <= max_reviews)
    if released_after:
        soft.append(App.release_date >= released_after)
    if released_before:
        soft.append(App.release_date <= released_before)
    if updated_after:
        soft.append(App.current_version_date >= updated_after)
    if hard:
        stmt = stmt.where(and_(*hard))
    if soft:
        stmt = stmt.where(or_(*soft) if match == "any" else and_(*soft))
    return stmt


def _common(q: Optional[str] = None, is_game: Optional[bool] = None, genre_id: List[str] = Query(default=[]),
            exclude_genre_id: List[str] = Query(default=[]), price: Optional[str] = Query(None, pattern="^(free|paid)$"),
            min_rating: Optional[float] = None, max_rating: Optional[float] = None, min_reviews: Optional[int] = None,
            max_reviews: Optional[int] = None, released_after: Optional[dt.date] = None,
            released_before: Optional[dt.date] = None, updated_after: Optional[dt.date] = None,
            publisher_id: Optional[int] = None, ranked_in: Optional[str] = Query(None, min_length=2, max_length=2),
            match: str = Query("all", pattern="^(all|any)$")):
    return _explorer_query(q, is_game, genre_id, exclude_genre_id, price, min_rating, max_rating, min_reviews,
                           max_reviews, released_after, released_before, updated_after, publisher_id, ranked_in, match)


@router.get("")
def explorer(stmt=Depends(_common), sort: str = Query("rating_count"), order: str = Query("desc", pattern="^(asc|desc)$"),
             page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=200),
             _: User = Depends(current_user), db: Session = Depends(get_db)):
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    col = SORTS.get(sort, App.rating_count)
    ordered = stmt.order_by(col.is_(None), col.desc() if order == "desc" else col.asc(), App.id)
    rows = db.scalars(ordered.offset((page - 1) * page_size).limit(page_size)).unique().all()
    return {"data": [app_row(a) for a in rows],
            "meta": {"total": total, "page": page, "page_size": page_size, "sort": sort, "order": order}}


EXPORT_COLS = ["id", "external_id", "name", "publisher", "primary_genre", "is_game", "price", "currency", "rating",
               "rating_count", "release_date", "current_version_date", "downloads_30d", "revenue_30d"]


def _export_rows(db: Session, stmt):
    for a in db.scalars(stmt.order_by(App.rating_count.desc()).limit(50000)).unique():
        r = app_row(a)
        yield [r["id"], r["external_id"], r["name"], (r["publisher"] or {}).get("name", ""), r["primary_genre"],
               r["is_game"], r["price"], r["currency"], r["rating"], r["rating_count"], r["release_date"],
               r["current_version_date"], "Insufficient data", "Insufficient data"]


@router.get("/export")
def export(stmt=Depends(_common), format: str = Query("csv", pattern="^(csv|xlsx)$"),
           _: User = Depends(current_user), db: Session = Depends(get_db)):
    stamp = dt.date.today().isoformat()
    if format == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(EXPORT_COLS)
        w.writerows(_export_rows(db, stmt))
        return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                                 headers={"Content-Disposition": f'attachment; filename="eshvyn-apps-{stamp}.csv"'})
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Apps"
    ws.append(EXPORT_COLS)
    for row in _export_rows(db, stmt):
        ws.append(row)
    ws2 = wb.create_sheet("Provenance")
    ws2.append(["Source", "Apple iTunes RSS + Lookup API (observed). Estimates: unavailable (Milestone 3)."])
    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    return StreamingResponse(out, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="eshvyn-apps-{stamp}.xlsx"'})


@router.get("/live-search")
def live_search(q: str = Query(..., min_length=2), country: str = Query("us", min_length=2, max_length=2),
                _: User = Depends(current_user), db: Session = Depends(get_db)):
    """Search Apple's public Search API and ingest results (adds new apps to our database)."""
    apps = search_and_ingest(db, q, country.lower(), limit=25)
    return {"data": [app_row(a) for a in apps], "meta": {"source": "apple_itunes_lookup", "country": country}}


def _get_app(db: Session, app_id: int) -> App:
    a = db.get(App, app_id, options=[joinedload(App.publisher)])
    if not a:
        raise HTTPException(404, "App not found")
    return a


@router.get("/{app_id}")
def detail(app_id: int, _: User = Depends(current_user), db: Session = Depends(get_db)):
    a = _get_app(db, app_id)
    d = app_detail(a)
    latest = db.execute(
        select(RankSnapshot.country, RankSnapshot.category_id, RankSnapshot.chart, func.min(RankSnapshot.rank),
               func.max(RankSnapshot.captured_hour))
        .where(RankSnapshot.app_id == a.id).group_by(RankSnapshot.country, RankSnapshot.category_id, RankSnapshot.chart)
    ).all()
    d["chart_presence"] = [{"country": c, "category_id": g, "chart": ch, "best_rank": r, "last_seen": t.isoformat()}
                           for c, g, ch, r, t in sorted(latest, key=lambda x: x[3])]
    return d


@router.get("/{app_id}/ranks")
def rank_history(app_id: int, country: str = "us", category_id: str = "0", chart: str = "free",
                 days: int = Query(90, ge=1, le=3650), _: User = Depends(current_user), db: Session = Depends(get_db)):
    since = dt.datetime.utcnow() - dt.timedelta(days=days)
    rows = db.execute(select(RankSnapshot.captured_hour, RankSnapshot.rank).where(
        RankSnapshot.app_id == app_id, RankSnapshot.country == country, RankSnapshot.category_id == category_id,
        RankSnapshot.chart == chart, RankSnapshot.captured_hour >= since).order_by(RankSnapshot.captured_hour)).all()
    return {"data": [{"t": t.isoformat(), "rank": r} for t, r in rows],
            "meta": {"provenance": "observed", "source": "apple_itunes_rss", "note": "Only ranks within the public top 100 are observable."}}


@router.get("/{app_id}/snapshots")
def snapshots(app_id: int, _: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(AppSnapshot).where(AppSnapshot.app_id == app_id).order_by(AppSnapshot.captured_on))
    return {"data": [{"date": s.captured_on.isoformat(), "country": s.country, "version": s.version,
                      "version_date": s.version_date.isoformat() if s.version_date else None,
                      "rating": s.rating, "rating_count": s.rating_count, "price": s.price, "name": s.name,
                      "release_notes": s.release_notes} for s in rows]}


@router.get("/{app_id}/reviews")
def reviews(app_id: int, rating: Optional[int] = Query(None, ge=1, le=5), page: int = Query(1, ge=1),
            page_size: int = Query(20, ge=1, le=100), _: User = Depends(current_user), db: Session = Depends(get_db)):
    base = select(Review).where(Review.app_id == app_id)
    hist = Counter(dict(db.execute(select(Review.rating, func.count()).where(Review.app_id == app_id)
                                   .group_by(Review.rating)).all()))
    if rating:
        base = base.where(Review.rating == rating)
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    rows = db.scalars(base.order_by(Review.posted_at.desc()).offset((page - 1) * page_size).limit(page_size))
    return {"data": [{"id": r.id, "rating": r.rating, "title": r.title, "body": r.body, "author": r.author,
                      "version": r.version, "country": r.country,
                      "posted_at": r.posted_at.isoformat() if r.posted_at else None} for r in rows],
            "meta": {"total": total, "page": page, "page_size": page_size,
                     "histogram": {str(k): hist.get(k, 0) for k in range(1, 6)},
                     "note": "Apple exposes only the most recent ~500 reviews per country."}}


@router.get("/{app_id}/estimates")
def estimates(app_id: int, _: User = Depends(current_user), db: Session = Depends(get_db)):
    _get_app(db, app_id)
    return {"downloads": INSUFFICIENT, "revenue": INSUFFICIENT, "ad_revenue": INSUFFICIENT, "dau": INSUFFICIENT,
            "meta": {"status": "Awaiting calibration data",
                     "detail": "Estimates require a model calibrated on first-party/licensed ground truth (Milestone 3)."}}


@router.post("/{app_id}/refresh")
def refresh(app_id: int, country: str = "us", user: User = Depends(require_role("member")),
            db: Session = Depends(get_db)):
    a = _get_app(db, app_id)
    j1 = enrich_apps(db, country=country, app_ids=[a.id])
    j2 = collect_reviews(db, a, country=country, pages=2)
    return {"jobs": [{"id": j.id, "type": j.job_type, "status": j.status, "records": j.records_written} for j in (j1, j2)]}
