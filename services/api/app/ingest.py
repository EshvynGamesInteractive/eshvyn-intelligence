"""Ingestion jobs: run providers, normalise, dedupe/upsert, write provenance + job records."""
from __future__ import annotations

import datetime as dt
import logging
from typing import Dict, Iterable, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import (App, AppSnapshot, CollectionJob, DataSource, Publisher, RankSnapshot, Review, utcnow)
from app.reference import GAME_SUBGENRES
from collectors.apple import AppleChartsProvider, AppleLookupProvider, AppleReviewsProvider
from collectors.base import AccessDenied, ProviderError

log = logging.getLogger("eshvyn.ingest")
STORE = "ios"


# ----------------------------------------------------------------- upserts
def upsert_publisher(db: Session, ext_id: Optional[str], name: str, url: str = "", seller: str = "",
                     website: str = "") -> Optional[Publisher]:
    if not ext_id:
        return None
    pub = db.scalar(select(Publisher).where(Publisher.store == STORE, Publisher.external_id == ext_id))
    if not pub:
        pub = Publisher(store=STORE, external_id=ext_id, name=name or "Unknown", store_url=url)
        db.add(pub)
        db.flush()
    if name:
        pub.name = name
    if url:
        pub.store_url = url
    if seller:
        pub.seller_name = seller
    if website:
        pub.website = website
    return pub


def upsert_app_from_chart(db: Session, e: Dict, chart_genre: Optional[str] = None) -> App:
    app = db.scalar(select(App).where(App.store == STORE, App.external_id == e["external_id"]))
    pub = upsert_publisher(db, e.get("publisher_external_id"), e.get("publisher_name", ""), e.get("publisher_url", ""))
    if not app:
        app = App(store=STORE, external_id=e["external_id"], name=e["name"])
        db.add(app)
    app.name = e["name"] or app.name
    app.bundle_id = e.get("bundle_id") or app.bundle_id
    app.icon_url = e.get("icon_url") or app.icon_url
    app.store_url = e.get("store_url") or app.store_url
    gid = e.get("genre_id")
    if chart_genre in GAME_SUBGENRES:
        gid = chart_genre  # listed in a sub-genre chart => that sub-genre is authoritative
    if gid:
        is_sub = gid in GAME_SUBGENRES
        # never downgrade a known game sub-genre to the generic "Games" bucket
        if is_sub or app.primary_genre_id not in GAME_SUBGENRES:
            app.primary_genre_id = gid
            if is_sub and chart_genre == gid:
                from app.reference import APPLE_GENRES
                app.primary_genre = next((n for x, n, _, _ in APPLE_GENRES if x == gid), e.get("genre", ""))
            else:
                app.primary_genre = e.get("genre", "") or app.primary_genre
        app.is_game = app.is_game or gid == "6014" or is_sub
    if e.get("release_date") and not app.release_date:
        app.release_date = e["release_date"]
    if pub:
        app.publisher_id = pub.id
    app.last_seen = utcnow()
    db.flush()
    return app


def apply_lookup(db: Session, r: Dict, country: str) -> App:
    app = db.scalar(select(App).where(App.store == STORE, App.external_id == r["external_id"]))
    pub = upsert_publisher(db, r.get("publisher_external_id"), r.get("publisher_name", ""), r.get("publisher_url", ""),
                           r.get("seller_name", ""), r.get("website", ""))
    if not app:
        app = App(store=STORE, external_id=r["external_id"], name=r["name"])
        db.add(app)
    for f_model, f_src in [("name", "name"), ("bundle_id", "bundle_id"), ("icon_url", "icon_url"),
                           ("store_url", "store_url"), ("primary_genre_id", "genre_id"), ("primary_genre", "genre"),
                           ("genres", "genres"), ("price", "price"), ("currency", "currency"),
                           ("content_rating", "content_rating"), ("release_date", "release_date"),
                           ("current_version", "version"), ("current_version_date", "version_date"),
                           ("rating", "rating"), ("rating_count", "rating_count"),
                           ("file_size_bytes", "file_size_bytes"), ("min_os", "min_os"), ("languages", "languages"),
                           ("description", "description"), ("release_notes", "release_notes"),
                           ("screenshots", "screenshots")]:
        val = r.get(f_src)
        if val not in (None, ""):
            setattr(app, f_model, val)
    app.is_game = bool(r.get("is_game")) or app.is_game
    app.metadata_country = country
    if pub:
        app.publisher_id = pub.id
    app.enriched_at = app.last_seen = utcnow()
    db.flush()
    today = dt.date.today()
    snap = db.scalar(select(AppSnapshot).where(AppSnapshot.app_id == app.id, AppSnapshot.country == country,
                                               AppSnapshot.captured_on == today))
    if not snap:
        snap = AppSnapshot(app_id=app.id, country=country, captured_on=today)
        db.add(snap)
    snap.version, snap.version_date = app.current_version, app.current_version_date
    snap.release_notes, snap.rating, snap.rating_count = app.release_notes, app.rating, app.rating_count
    snap.price, snap.name = app.price, app.name
    return app


# ----------------------------------------------------------------- jobs
def _start_job(db: Session, source: str, job_type: str, params: Dict) -> CollectionJob:
    job = CollectionJob(source_key=source, job_type=job_type, params=params, status="running", started_at=utcnow())
    db.add(job)
    db.commit()
    return job


def _finish_job(db: Session, job: CollectionJob, requests: int, records: int, errors: List[str]) -> CollectionJob:
    job.requests_made, job.records_written = requests, records
    job.finished_at = utcnow()
    job.status = "succeeded" if not errors else ("partial" if records else "failed")
    job.error = "\n".join(errors[:20])
    ds = db.get(DataSource, job.source_key)
    if ds:
        if records:
            ds.last_success_at = job.finished_at
        ds.last_error = job.error
    db.commit()
    return job


def collect_charts(db: Session, countries: Optional[Iterable[str]] = None, genres: Optional[Iterable[str]] = None,
                   charts: Iterable[str] = ("free", "paid", "grossing"),
                   provider: Optional[AppleChartsProvider] = None, trigger: str = "manual") -> CollectionJob:
    s = get_settings()
    countries = list(countries or s.collect_countries)
    genres = list(genres or ["0", "6014"] + GAME_SUBGENRES)
    provider = provider or AppleChartsProvider(per_second=s.collect_requests_per_second, user_agent=s.user_agent)
    job = _start_job(db, provider.info.key, "charts", {"countries": countries, "genres": genres, "charts": list(charts), "trigger": trigger})
    hour = utcnow().replace(minute=0, second=0, microsecond=0)
    records, errors = 0, []
    for cc in countries:
        for g in genres:
            for chart in charts:
                try:
                    entries = provider.fetch_chart(cc, chart, g)
                except AccessDenied as exc:
                    errors.append(f"access denied {cc}/{g}/{chart}: {exc}")
                    continue
                except ProviderError as exc:
                    errors.append(f"{cc}/{g}/{chart}: {exc}")
                    continue
                # replace this hour's snapshot for the list (idempotent re-runs)
                db.query(RankSnapshot).filter_by(captured_hour=hour, store=STORE, country=cc, category_id=g,
                                                 chart=chart).delete()
                for rank, e in enumerate(entries, start=1):
                    if not e.get("external_id"):
                        continue
                    app = upsert_app_from_chart(db, e, chart_genre=g)
                    db.add(RankSnapshot(captured_hour=hour, store=STORE, country=cc, category_id=g, chart=chart,
                                        rank=rank, app_id=app.id, price=e.get("price"), source_key=provider.info.key))
                    records += 1
                db.commit()
    return _finish_job(db, job, provider.requests_made, records, errors)


def enrich_apps(db: Session, country: str = "us", only_missing: bool = True, limit: int = 100000,
                app_ids: Optional[List[int]] = None, provider: Optional[AppleLookupProvider] = None) -> CollectionJob:
    s = get_settings()
    provider = provider or AppleLookupProvider(per_second=min(s.collect_requests_per_second, 0.33), user_agent=s.user_agent)
    q = select(App).where(App.store == STORE)
    if app_ids:
        q = q.where(App.id.in_(app_ids))
    elif only_missing:
        q = q.where(App.enriched_at.is_(None))
    apps = list(db.scalars(q.limit(limit)))
    job = _start_job(db, provider.info.key, "lookup", {"country": country, "count": len(apps)})
    records, errors = 0, []
    try:
        results = provider.lookup([a.external_id for a in apps], country=country)
        for r in results:
            apply_lookup(db, r, country)
            records += 1
        db.commit()
    except ProviderError as exc:
        errors.append(str(exc))
    return _finish_job(db, job, provider.requests_made, records, errors)


def collect_publisher_portfolio(db: Session, publisher: Publisher, country: str = "us",
                                provider: Optional[AppleLookupProvider] = None) -> CollectionJob:
    s = get_settings()
    provider = provider or AppleLookupProvider(per_second=0.5, user_agent=s.user_agent)
    job = _start_job(db, provider.info.key, "developer_portfolio", {"publisher": publisher.external_id})
    records, errors = 0, []
    try:
        for r in provider.developer_apps(publisher.external_id, country):
            apply_lookup(db, r, country)
            records += 1
        db.commit()
    except ProviderError as exc:
        errors.append(str(exc))
    return _finish_job(db, job, provider.requests_made, records, errors)


def collect_reviews(db: Session, app: App, country: str = "us", pages: int = 2,
                    provider: Optional[AppleReviewsProvider] = None) -> CollectionJob:
    s = get_settings()
    provider = provider or AppleReviewsProvider(per_second=0.5, user_agent=s.user_agent)
    job = _start_job(db, provider.info.key, "reviews", {"app": app.external_id, "country": country, "pages": pages})
    records, errors = 0, []
    try:
        existing = set(db.scalars(select(Review.store_review_id).where(Review.app_id == app.id)))
        for r in provider.reviews(app.external_id, country, pages):
            if r["store_review_id"] in existing:
                continue
            db.add(Review(app_id=app.id, country=country, source_key=provider.info.key, **r))
            existing.add(r["store_review_id"])
            records += 1
        db.commit()
    except ProviderError as exc:
        errors.append(str(exc))
    return _finish_job(db, job, provider.requests_made, records, errors)


def search_and_ingest(db: Session, term: str, country: str = "us", limit: int = 25,
                      provider: Optional[AppleLookupProvider] = None) -> List[App]:
    provider = provider or AppleLookupProvider(per_second=0.5, user_agent=get_settings().user_agent)
    apps = [apply_lookup(db, r, country) for r in provider.search(term, country, limit)]
    db.commit()
    return apps
