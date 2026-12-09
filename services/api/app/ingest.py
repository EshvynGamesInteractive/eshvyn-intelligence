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
PRIMARY_COUNTRY = "us"
ESTIMATE_COUNTRIES = ("us", "pk")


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
    # The US storefront is the primary metadata source; other storefronts only add per-country snapshots
    # (rating counts differ per country and drive per-country download estimates).
    primary = country == PRIMARY_COUNTRY or app.enriched_at is None or app.metadata_country == country
    fields = [("name", "name"), ("bundle_id", "bundle_id"), ("icon_url", "icon_url"),
                           ("store_url", "store_url"), ("primary_genre_id", "genre_id"), ("primary_genre", "genre"),
                           ("genres", "genres"), ("price", "price"), ("currency", "currency"),
                           ("content_rating", "content_rating"), ("release_date", "release_date"),
                           ("current_version", "version"), ("current_version_date", "version_date"),
                           ("rating", "rating"), ("rating_count", "rating_count"),
                           ("file_size_bytes", "file_size_bytes"), ("min_os", "min_os"), ("languages", "languages"),
                           ("description", "description"), ("release_notes", "release_notes"),
                           ("screenshots", "screenshots")]
    if primary:
        for f_model, f_src in fields:
            val = r.get(f_src)
            if val not in (None, ""):
                setattr(app, f_model, val)
        app.metadata_country = country
        app.enriched_at = utcnow()
    app.is_game = bool(r.get("is_game")) or app.is_game
    if pub and not app.publisher_id:
        app.publisher_id = pub.id
    elif pub and primary:
        app.publisher_id = pub.id
    app.last_seen = utcnow()
    db.flush()
    today = dt.date.today()
    snap = db.scalar(select(AppSnapshot).where(AppSnapshot.app_id == app.id, AppSnapshot.country == country,
                                               AppSnapshot.captured_on == today))
    if not snap:
        snap = AppSnapshot(app_id=app.id, country=country, captured_on=today)
        db.add(snap)
    snap.version, snap.version_date = r.get("version", ""), r.get("version_date")
    snap.release_notes, snap.rating, snap.rating_count = r.get("release_notes", ""), r.get("rating"), r.get("rating_count")
    snap.price, snap.name = r.get("price"), r.get("name", "")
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


# ----------------------------------------------------------------- estimates
def _model_version(db: Session):
    from estimation import downloads as dl
    from app.models import ModelVersion
    mv = db.scalar(select(ModelVersion).where(ModelVersion.model == dl.MODEL, ModelVersion.version == dl.VERSION))
    if not mv:
        mv = ModelVersion(model=dl.MODEL, version=dl.VERSION, metrics={"assumptions": dl.ASSUMPTIONS,
                                                                       "backtest": "not run (no ground truth yet)"},
                          status="experimental")
        db.add(mv)
        db.flush()
    return mv


def compute_download_estimates(db: Session, countries: Iterable[str] = ESTIMATE_COUNTRIES) -> CollectionJob:
    """Writes downloads_lifetime (+ downloads_30d once >= 7 days of rating history) per app per storefront."""
    from collections import defaultdict
    from estimation import downloads as dl
    from app.models import Estimate

    if not db.get(DataSource, "eshvyn_estimation"):
        db.add(DataSource(key="eshvyn_estimation", name="Eshvyn estimation engine", kind="estimated",
                          notes="Model outputs. Every value carries bounds, confidence, model version and inputs."))
        db.commit()
    job = _start_job(db, "eshvyn_estimation", "estimates", {"model": f"{dl.MODEL}:{dl.VERSION}",
                                                           "countries": list(countries)})
    mv = _model_version(db)
    today = dt.date.today()
    since = today - dt.timedelta(days=40)
    written = 0
    for cc in countries:
        db.query(Estimate).filter(Estimate.country == cc, Estimate.period_start == today,
                                  Estimate.model_version_id == mv.id).delete()
        hist = defaultdict(list)
        for app_id, d, rc in db.execute(select(AppSnapshot.app_id, AppSnapshot.captured_on, AppSnapshot.rating_count)
                                        .join(App, App.id == AppSnapshot.app_id)
                                        .where(App.store == "ios", AppSnapshot.country == cc, AppSnapshot.captured_on >= since,
                                               AppSnapshot.rating_count.isnot(None))):
            hist[app_id].append((d, rc))
        source = [f"apple_itunes_lookup:userRatingCount:{cc}"]
        for app_id, pts in hist.items():
            latest = max(pts)[1]
            for metric, est in (("downloads_lifetime", dl.lifetime(latest)), ("downloads_30d", dl.last_30_days(pts))):
                if est is None:
                    continue
                db.add(Estimate(app_id=app_id, metric=metric, country=cc,
                                granularity="lifetime" if metric == "downloads_lifetime" else "30d",
                                period_start=today, value=est.value, lower=est.lower, upper=est.upper,
                                confidence=est.confidence, model_version_id=mv.id, input_sources=source,
                                validation_status="unvalidated"))
                written += 1
        db.commit()
    return _finish_job(db, job, 0, written, [])


def full_refresh(db: Session, countries: Optional[Iterable[str]] = None, trigger: str = "manual",
                 progress=None) -> None:
    """Charts -> metadata (US primary + PK storefront snapshots) -> download estimates."""
    def step(name):
        if progress:
            progress(name)
    from app.play_ingest import collect_play
    step("Collecting Google Play charts & listings")
    play_job = collect_play(db, countries=countries or ("us", "pk"))
    step("Collecting Apple top charts")
    collect_charts(db, countries=countries, trigger=trigger)
    for cc in ESTIMATE_COUNTRIES:
        step(f"Fetching app details & ratings ({cc.upper()} store)")
        enrich_apps(db, country=cc, only_missing=False)
    step("Computing download estimates")
    compute_download_estimates(db)
    # Tracked apps are refreshed even when they are not in any chart.
    from app import alerts, gameiq, tracking
    from app.routers.aso import refresh_keywords
    from app.routers.steam import refresh_all_tracked
    from app.play_ingest import refresh_counters
    step("Recording Google Play install counters for all charting apps")
    refresh_counters(db)
    step("Filling missing Google Play release dates and install counters")
    from app.play_ingest import backfill_play_basics
    try:
        backfill_play_basics(db)
        from app.play_ingest import backfill_publisher_countries
        backfill_publisher_countries(db)
    except Exception:
        db.rollback()
    step("Revenue/download estimates and ad-SDK scans for top game charts")
    try:
        from app.routers.app_intel import refresh_top_charts
        refresh_top_charts(db)
    except Exception:
        db.rollback()
    step("Store featuring (App Store Today, Google Play home) and daily market snapshots")
    try:
        from app import store_intel
        store_intel.capture_featuring(db)
        store_intel.capture_market(db)
    except Exception:
        db.rollback()
    step("Advertising activity of the top chart publishers (Google Ads Transparency)")
    try:
        from app.routers.publisher_intel import ads_scan
        for st in ("google_play", "ios"):
            for cc in ("pk", "us"):
                if ads_scan(store=st, country=cc, limit=15, _=None, db=db).get("stopped"):
                    break
    except Exception:
        db.rollback()
    step("Advertising library: new ad samples and previews (video, image, game, CTA)")
    try:
        from app.routers.advertising_intel import enrich_previews, refresh_samples_without_previews, sync_observed_ads
        refresh_samples_without_previews(db, limit=20)
        sync_observed_ads(db)
        enrich_previews(db, limit=300)
    except Exception:
        db.rollback()
    step("Advertising library: Meta and TikTok ad libraries (each user's own key)")
    try:
        from app.routers.advertising_intel import scan_ad_libraries
        scan_ad_libraries(db)
    except Exception:
        db.rollback()
    step("Monetization facts: contains ads, in-app purchases, top IAPs (top game charts and tracked apps)")
    try:
        from app.routers.monetization import refresh_facts
        refresh_facts(db, limit=200)
    except Exception:
        db.rollback()
    step("Live ops: App Store In-App Events and Google Play events & offers (top game charts and tracked games)")
    try:
        from app.routers.liveops import scan_events
        scan_events(db)
    except Exception:
        db.rollback()
    step("PC & Console: Steam, Xbox and PlayStation chart snapshots")
    try:
        from app.routers.pc_console import collect_charts as collect_pc_charts
        collect_pc_charts(db)
    except Exception:
        db.rollback()
    step("Trend Finder: Roblox discovery lists and Steam new releases")
    try:
        from app.routers.trend_finder import collect as collect_trends
        collect_trends(db)
    except Exception:
        db.rollback()
    step("Refreshing tracked apps (both stores)")
    tracked = tracking.refresh_tracked(db)
    step("Checking tracked keywords")
    refresh_keywords(db)
    step("Refreshing tracked Steam games")
    refresh_all_tracked(db)
    step("Tagging games (Game IQ rules)")
    gameiq.tag_apps(db, only_untagged=True)
    step("Evaluating alerts")
    alerts.evaluate_all(db)
    if tracked["failed"]:
        log.warning("tracked refresh issues: %s", tracked["failed"][:5])
    if play_job.error:
        raise ProviderError("Google Play collection incomplete: " + play_job.error[:400])
