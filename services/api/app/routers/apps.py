from __future__ import annotations

import csv
import datetime as dt
import io
from collections import Counter
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.db import get_db
from app.ingest import collect_reviews, enrich_apps, search_and_ingest
from app.models import App, AppSnapshot, Publisher, RankSnapshot, Review, User, PlayListing
from app.security import current_user, require_role
from app import estimates as est_mod
from app.serializers import INSUFFICIENT, app_detail, app_row

router = APIRouter(prefix="/api/apps", tags=["apps"])

SORTS = {
    "name": App.name, "rating": App.rating, "rating_count": App.rating_count, "release_date": App.release_date,
    "play_installs": PlayListing.min_installs, "updated": App.current_version_date, "price": App.price, "first_seen": App.first_seen, "last_viewed": App.last_viewed_at,
}


def _explorer_query(q: Optional[str], is_game: Optional[bool], genre_ids: List[str], exclude_genre_ids: List[str],
                    price: Optional[str], min_rating: Optional[float], max_rating: Optional[float],
                    min_reviews: Optional[int], max_reviews: Optional[int], released_after: Optional[dt.date],
                    released_before: Optional[dt.date], updated_after: Optional[dt.date],
                    publisher_id: Optional[int], ranked_in: Optional[str], match: str,
                    min_downloads: Optional[float] = None, max_downloads: Optional[float] = None, store: Optional[str] = None, min_installs: Optional[int] = None):
    dl = est_mod.latest_value_subquery("downloads_lifetime", "us")
    stmt = select(App).options(joinedload(App.publisher)).outerjoin(dl, dl.c.app_id == App.id).outerjoin(PlayListing, PlayListing.app_id == App.id)
    hard = [App.store == store] if store else []  # always AND-ed (scope filters)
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
    if min_installs is not None:
        soft.append(PlayListing.min_installs >= min_installs)
    if min_downloads is not None:
        soft.append(dl.c.value >= min_downloads)
    if max_downloads is not None:
        soft.append(dl.c.value <= max_downloads)
    if hard:
        stmt = stmt.where(and_(*hard))
    if soft:
        stmt = stmt.where(or_(*soft) if match == "any" else and_(*soft))
    return stmt, dl


def _common(q: Optional[str] = None, is_game: Optional[bool] = None, genre_id: List[str] = Query(default=[]),
            exclude_genre_id: List[str] = Query(default=[]), price: Optional[str] = Query(None, pattern="^(free|paid)$"),
            min_rating: Optional[float] = None, max_rating: Optional[float] = None, min_reviews: Optional[int] = None,
            max_reviews: Optional[int] = None, released_after: Optional[dt.date] = None,
            released_before: Optional[dt.date] = None, updated_after: Optional[dt.date] = None,
            publisher_id: Optional[int] = None, ranked_in: Optional[str] = Query(None, min_length=2, max_length=2),
            match: str = Query("all", pattern="^(all|any)$"), min_downloads: Optional[float] = None,
            max_downloads: Optional[float] = None, store: Optional[str] = Query(None, pattern="^(ios|google_play)$"), min_installs: Optional[int] = Query(None, ge=0)):
    return _explorer_query(q, is_game, genre_id, exclude_genre_id, price, min_rating, max_rating, min_reviews,
                           max_reviews, released_after, released_before, updated_after, publisher_id, ranked_in, match,
                           min_downloads, max_downloads, store, min_installs)


@router.get("")
def explorer(q_dl=Depends(_common), sort: str = Query("rating_count"), order: str = Query("desc", pattern="^(asc|desc)$"),
             page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=200),
             _: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt, dl = q_dl
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    col = dl.c.value if sort == "downloads" else SORTS.get(sort, App.rating_count)
    ordered = stmt.order_by(col.is_(None), col.desc() if order == "desc" else col.asc(), App.id)
    rows = db.scalars(ordered.offset((page - 1) * page_size).limit(page_size)).unique().all()
    from app import appgazers
    est = est_mod.load(db, [a.id for a in rows], "us")
    ag_map = appgazers.load_map(db, [a.id for a in rows])
    return {"data": [app_row(a, est=est.get(a.id), ag=ag_map.get(a.id)) for a in rows],
            "meta": {"total": total, "page": page, "page_size": page_size, "sort": sort, "order": order}}


EXPORT_COLS = ["id", "store", "play_installs_global_lower_bound", "external_id", "name", "publisher", "primary_genre", "is_game", "price", "currency", "rating",
               "rating_count", "release_date", "current_version_date", "est_downloads_lifetime_us",
               "est_downloads_lifetime_us_low", "est_downloads_lifetime_us_high", "est_confidence", "est_model",
               "revenue_30d"]


def _export_rows(db: Session, q_dl):
    from app import appgazers
    stmt, _ = q_dl
    apps = db.scalars(stmt.order_by(App.rating_count.desc()).limit(50000)).unique().all()
    est = est_mod.load(db, [a.id for a in apps], "us")
    ag_map = appgazers.load_map(db, [a.id for a in apps])
    for a in apps:
        r = app_row(a, est=est.get(a.id), ag=ag_map.get(a.id))
        d = r["downloads_lifetime"]
        rev_disp = r["revenue_30d"].get("display") or "Insufficient data"
        yield [r["id"], r["store"], r["play_installs"].get("value") if r["store"] == "google_play" else "", r["external_id"], r["name"], (r["publisher"] or {}).get("name", ""), r["primary_genre"],
               r["is_game"], r["price"], r["currency"], r["rating"], r["rating_count"], r["release_date"],
               r["current_version_date"], d.get("value", "Insufficient data") if d["value"] is not None else "Insufficient data",
               d.get("lower", ""), d.get("upper", ""), d.get("confidence", ""), d.get("model_version", ""),
               rev_disp]


@router.get("/export")
def export(q_dl=Depends(_common), format: str = Query("csv", pattern="^(csv|xlsx)$"),
           _: User = Depends(current_user), db: Session = Depends(get_db)):
    stamp = dt.date.today().isoformat()
    if format == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(EXPORT_COLS)
        w.writerows(_export_rows(db, q_dl))
        return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                                 headers={"Content-Disposition": f'attachment; filename="eshvyn-apps-{stamp}.csv"'})
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Apps"
    ws.append(EXPORT_COLS)
    for row in _export_rows(db, q_dl):
        ws.append(row)
    ws2 = wb.create_sheet("Provenance")
    ws2.append(["Source", "Apple iTunes RSS + Lookup API and Google Play public pages (observed). Play installs are global lifetime lower bounds, not exact downloads. est_* columns: Eshvyn ratings-ratio model v0, UNCALIBRATED estimates with low/high bounds."])
    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    return StreamingResponse(out, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="eshvyn-apps-{stamp}.xlsx"'})


@router.get("/live-search")
def live_search(q: str = Query(..., min_length=2), country: str = Query("us", min_length=2, max_length=2),
                store: str = Query("ios", pattern="^(ios|google_play)$"),
                _: User = Depends(current_user), db: Session = Depends(get_db)):
    """Search Apple's public Search API and ingest results (adds new apps to our database)."""
    from app.play_ingest import search_play
    from collectors.base import ProviderError
    try:
        apps = search_play(db, q, country.lower()) if store == "google_play" else search_and_ingest(db, q, country.lower(), limit=25)
    except ProviderError as exc:
        raise HTTPException(502, str(exc))
    est = est_mod.load(db, [a.id for a in apps], "us")
    return {"data": [app_row(a, est=est.get(a.id)) for a in apps], "meta": {"source": "google_play_public" if store == "google_play" else "apple_itunes_lookup", "country": country}}


def _get_app(db: Session, app_id: int) -> App:
    a = db.get(App, app_id, options=[joinedload(App.publisher)])
    if not a:
        raise HTTPException(404, "App not found")
    return a


@router.get("/{app_id}")
def detail(app_id: int, tasks: BackgroundTasks, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = _get_app(db, app_id)
    from app.models import TrackedApp
    from app.play_ingest import capture_counter_if_stale
    from app.models import utcnow as _now
    a.last_viewed_at = _now()
    if a.store == "google_play" and (not a.release_date or not (a.play_listing and a.play_listing.max_installs)):
        # Fill release date + exact install counter now (one RPC, cached) so lifetime averages aren't "Unavailable".
        from app import store_details as sd
        from app.play_ingest import apply_brief
        try:
            cc = a.metadata_country or "us"
            apply_brief(db, a, sd.play_briefs([a.external_id], cc).get(a.external_id), cc)
        except Exception:
            pass
    db.commit()
    db.refresh(a)
    if a.store == "google_play":
        tasks.add_task(capture_counter_if_stale, a.id)
    from app import appgazers
    t = db.get(TrackedApp, (user.org_id, a.id))
    by_country = {cc: est_mod.load(db, [a.id], cc).get(a.id, {}) for cc in ("us", "pk")}
    ag_row = appgazers.get_or_fetch(db, a) if a.store in ("ios", "google_play") else None
    d = app_detail(a, est=by_country["us"], ag=ag_row)
    d["tracked_kind"] = t.kind if t else None
    d["play_lifetime_average"] = _lifetime_average(a)
    d["play_install_counter"] = a.play_listing.max_installs if a.store == "google_play" and a.play_listing else None
    d["appgazers_estimate"] = appgazers.to_dict(ag_row)
    if a.store == "google_play":
        from app import revenue_model as rm
        d["revenue_estimate"] = rm.estimate_for(db, user.org_id, a)
    d["estimates_by_country"] = {cc: {m: est_mod.metric_or_reason(e, m) for m in est_mod.METRICS}
                                 for cc, e in by_country.items()}
    latest = db.execute(
        select(RankSnapshot.country, RankSnapshot.category_id, RankSnapshot.chart, func.min(RankSnapshot.rank),
               func.max(RankSnapshot.captured_hour))
        .where(RankSnapshot.app_id == a.id).group_by(RankSnapshot.country, RankSnapshot.category_id, RankSnapshot.chart)
    ).all()
    d["chart_presence"] = [{"country": c, "category_id": g, "chart": ch, "best_rank": r, "last_seen": t.isoformat()}
                           for c, g, ch, r, t in sorted(latest, key=lambda x: x[3])]
    return d


def _fill_missing(db: Session, a: App, d: dict) -> list:
    """Backfill empty App/Publisher fields from the richer store details. Never overwrites a known value."""
    filled = []

    def day(v):
        try:
            return dt.date.fromisoformat(str(v)[:10]) if v else None
        except ValueError:
            return None
    compat = d.get("compat") or {}
    money = d.get("monetization") or {}
    pairs = [("release_date", day(d.get("released"))), ("current_version_date", day(d.get("updated"))),
             ("content_rating", ((d.get("content_rating") or {}).get("label") or "")[:20]), ("has_iap", money.get("has_iap"))]
    if a.store == "google_play":
        pairs += [("min_os", (compat.get("min_android") or "")[:20]), ("current_version", (compat.get("version") or "")[:60])]
    else:
        pairs += [("min_os", (compat.get("min_ios") or "")[:20]), ("file_size_bytes", compat.get("size_bytes")),
                  ("languages", d.get("languages") or None)]
    for field, value in pairs:
        if value not in (None, "", []) and getattr(a, field) in (None, "", []):
            setattr(a, field, value)
            filled.append(field)
    dev = d.get("developer") or {}
    pub = a.publisher
    if pub:
        if dev.get("website") and not pub.website:
            pub.website = dev["website"][:500]
            filled.append("publisher.website")
        legal = dev.get("legal_name") or dev.get("seller")
        if legal and not pub.seller_name:
            pub.seller_name = legal[:300]
            filled.append("publisher.seller_name")
        if dev.get("country") and not pub.country:
            pub.country, pub.country_source = dev["country"], "google_play_legal_address"
            filled.append("publisher.country")
    if filled:
        db.commit()
    return filled


@router.get("/{app_id}/store-details")
def store_details(app_id: int, country: Optional[str] = Query(None, min_length=2, max_length=2),
                  _: User = Depends(current_user), db: Session = Depends(get_db)):
    """Spyglass-style listing details: ratings histogram, devices, monetization, app-ads.txt, developer, privacy, availability."""
    from app import store_details as sd
    a = _get_app(db, app_id)
    cc = (country or a.metadata_country or "us").lower()
    try:
        d = sd.play_details(a.external_id, cc) if a.store == "google_play" else sd.appstore_details(a.external_id, cc)
    except Exception as exc:  # network error or store format change: report it, don't 500 the page
        raise HTTPException(502, f"Store details unavailable: {exc}")
    if not d.get("available"):
        return d
    d = dict(d)  # the cached dict is shared; annotate a copy
    website = (d.get("developer") or {}).get("website") or (a.publisher.website if a.publisher else "")
    try:
        d["app_ads"] = sd.app_ads(website)
    except Exception as exc:
        d["app_ads"] = {"state": "error", "error": str(exc)}
    d["filled_fields"] = _fill_missing(db, a, d)
    return d


@router.get("/{app_id}/store-details/availability")
def store_availability(app_id: int, _: User = Depends(current_user), db: Session = Depends(get_db)):
    """App Store storefront availability (Google Play availability already comes with store-details)."""
    from app import store_details as sd
    a = _get_app(db, app_id)
    if a.store != "ios":
        raise HTTPException(400, "Availability probe is for App Store apps; Google Play returns it in store-details")
    return sd.appstore_availability(a.external_id)


@router.get("/{app_id}/ranks")
def rank_history(app_id: int, country: str = "us", category_id: str = "0", chart: str = "free",
                 days: int = Query(90, ge=1, le=3650), _: User = Depends(current_user), db: Session = Depends(get_db)):
    a = _get_app(db, app_id)
    since = dt.datetime.utcnow() - dt.timedelta(days=days)
    rows = db.execute(select(RankSnapshot.captured_hour, RankSnapshot.rank).where(
        RankSnapshot.app_id == app_id, RankSnapshot.country == country, RankSnapshot.category_id == category_id,
        RankSnapshot.chart == chart, RankSnapshot.captured_hour >= since).order_by(RankSnapshot.captured_hour)).all()
    return {"data": [{"t": t.isoformat(), "rank": r} for t, r in rows],
            "meta": {"provenance": "observed", "source": "google_play_public" if a.store == "google_play" else "apple_itunes_rss", "note": "Only collected public chart positions are observable."}}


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
    a = _get_app(db, app_id)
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
                     "note": "Recent public review sample, not all reviews." if a.store == "google_play" else "Apple exposes only the most recent ~500 reviews per country."}}


@router.get("/{app_id}/estimates")
def estimates(app_id: int, _: User = Depends(current_user), db: Session = Depends(get_db)):
    a = _get_app(db, app_id)
    if a.store == "google_play":
        return {"store": "google_play", "installs": app_row(a)["play_installs"], "meta": {"status": "Public install brackets are worldwide lifetime lower bounds. Country downloads, 30-day downloads and revenue are not publicly available."}}
    from estimation import downloads as dl
    by_country = {cc: {m: est_mod.metric_or_reason(est_mod.load(db, [app_id], cc).get(app_id, {}), m)
                       for m in est_mod.METRICS} for cc in ("us", "pk")}
    return {"downloads": by_country, "revenue": INSUFFICIENT, "ad_revenue": INSUFFICIENT, "dau": INSUFFICIENT,
            "meta": {"model": f"{dl.MODEL}:{dl.VERSION}", "assumptions": dl.ASSUMPTIONS,
                     "status": "Uncalibrated v0: directional only until validated against App Store Connect ground truth"}}


@router.post("/{app_id}/refresh")
def refresh(app_id: int, country: str = "us", user: User = Depends(require_role("member")),
            db: Session = Depends(get_db)):
    from app import appgazers
    a = _get_app(db, app_id)
    if a.store == "google_play":
        from app.play_ingest import refresh_play
        j = refresh_play(db, a, country.lower())
        if j.status == "failed":
            raise HTTPException(502, j.error)
        appgazers.get_or_fetch(db, a, force=True)
        return {"jobs": [{"id": j.id, "type": j.job_type, "status": j.status, "records": j.records_written, "error": j.error}]}
    j1 = enrich_apps(db, country=country, app_ids=[a.id])
    j2 = collect_reviews(db, a, country=country, pages=2)
    appgazers.get_or_fetch(db, a, force=True)
    return {"jobs": [{"id": j.id, "type": j.job_type, "status": j.status, "records": j.records_written} for j in (j1, j2)]}


@router.get("/{app_id}/history")
def app_history(app_id: int, days: int = Query(365, ge=7, le=3650), _: User = Depends(current_user),
                db: Session = Depends(get_db)):
    from app import tracking
    _get_app(db, app_id)
    h = tracking.history(db, app_id, days)
    h["ranks"] = tracking.rank_moves(db, [app_id]).get(app_id, [])
    h["meta"] = {"provenance": "observed", "note": "Daily snapshots of public listings. Values appear from the first day the app was collected; earlier history is not available from free sources."}
    return h


def _lifetime_average(a: App):
    """Observed lifetime install counter ÷ days since release × 30. An average since launch, NOT the last 30 days."""
    listing = getattr(a, "play_listing", None)
    if a.store != "google_play" or not listing or not listing.max_installs or not a.release_date:
        return None
    age = (dt.date.today() - a.release_date).days
    if age < 30:
        return None
    return {"value": round(listing.max_installs / age * 30), "counter": listing.max_installs, "age_days": age,
            "release_date": a.release_date.isoformat(), "provenance": "observed",
            "note": "Lifetime installs ÷ days since release × 30. An average over the app's whole life, not the last 30 days."}
