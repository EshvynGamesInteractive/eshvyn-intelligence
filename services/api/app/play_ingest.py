"""Google Play ingestion, isolated from Apple IDs and Apple's estimation model."""
from __future__ import annotations

import datetime as dt
from urllib.parse import quote

from sqlalchemy import select

from app.models import App, AppSnapshot, Category, PlayListing, Publisher, RankSnapshot, Review, utcnow
from app.ingest import _start_job, _finish_job
from collectors.google_play import GooglePlayProvider
from collectors.base import AccessDenied, ProviderError

STORE = "google_play"
SOURCE = GooglePlayProvider.info.key
PLAY_CATEGORIES = [("APPLICATION", "All apps"), ("GAME", "All games")] + [
    ("GAME_" + key, name) for key, name in [
        ("ACTION", "Action"), ("ADVENTURE", "Adventure"), ("ARCADE", "Arcade"), ("BOARD", "Board"),
        ("CARD", "Card"), ("CASINO", "Casino"), ("CASUAL", "Casual"), ("EDUCATIONAL", "Educational"),
        ("MUSIC", "Music"), ("PUZZLE", "Puzzle"), ("RACING", "Racing"), ("ROLE_PLAYING", "Role Playing"),
        ("SIMULATION", "Simulation"), ("SPORTS", "Sports"), ("STRATEGY", "Strategy"),
        ("TRIVIA", "Trivia"), ("WORD", "Word")]]


def _date(value):
    if not value:
        return None
    if isinstance(value, (float, int)):
        return dt.datetime.fromtimestamp(value / 1000, dt.timezone.utc).date()
    for fmt in ("%b %d, %Y", "%d %b %Y", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(str(value), fmt).date()
        except ValueError:
            pass
    return None


def upsert(db, row, country, category=None, full=False):
    app_id = row["appId"]
    a = db.scalar(select(App).where(App.store == STORE, App.external_id == app_id))
    if not a:
        a = App(store=STORE, external_id=app_id, bundle_id=app_id, name=row["title"])
        db.add(a)
    # Don't overwrite enriched metadata with abbreviated chart/search rows.
    if full or a.enriched_at is None:
        for field, source in [("name", "title"), ("icon_url", "icon"), ("store_url", "url"),
                              ("rating", "score"), ("rating_count", "ratings"), ("price", "price"),
                              ("currency", "currency"), ("description", "description"),
                              ("current_version", "version"), ("release_notes", "recentChanges"),
                              ("content_rating", "contentRating"), ("min_os", "androidVersion"),
                              ("screenshots", "screenshots"), ("has_iap", "offersIAP")]:
            if row.get(source) is not None:
                setattr(a, field, row[source])
        gid = row.get("genreId") or category
        if gid:
            a.primary_genre_id = gid
            a.primary_genre = row.get("genre") or dict(PLAY_CATEGORIES).get(gid, gid)
            a.is_game = gid.startswith("GAME")
            if not db.scalar(select(Category).where(Category.store == STORE, Category.external_id == gid)):
                db.add(Category(store=STORE, external_id=gid, name=a.primary_genre, is_game=a.is_game))
        a.metadata_country = country
    if full:
        developer_id = str(row.get("developerId") or row.get("developer") or "")
        if developer_id:
            pub = db.scalar(select(Publisher).where(Publisher.store == STORE, Publisher.external_id == developer_id))
            if not pub:
                pub = db.scalar(select(Publisher).where(Publisher.store == STORE,
                                Publisher.external_id == row.get("developer", ""), Publisher.name == row.get("developer", "")))
                if pub:
                    pub.external_id = developer_id
            if not pub:
                pub = Publisher(store=STORE, external_id=developer_id, name=row.get("developer") or developer_id)
                db.add(pub)
                db.flush()
            pub.website = row.get("developerWebsite") or ""
            pub.store_url = row.get("developerUrl") or "https://play.google.com/store/apps/dev?id=" + quote(developer_id)
            a.publisher_id = pub.id
        a.release_date = _date(row.get("released")) or a.release_date
        a.current_version_date = _date(row.get("updated")) or a.current_version_date
        a.enriched_at = utcnow()
    a.last_seen = utcnow()
    db.flush()
    if full:
        listing = db.get(PlayListing, a.id)
        if not listing:
            listing = PlayListing(app_id=a.id)
            db.add(listing)
        listing.installs = row.get("installs") or ""
        listing.min_installs = row.get("minInstalls")
        listing.max_installs = row.get("maxInstalls")
        listing.observed_at = utcnow()
        snap = db.scalar(select(AppSnapshot).where(AppSnapshot.app_id == a.id, AppSnapshot.country == country,
                                                   AppSnapshot.captured_on == dt.date.today()))
        if not snap:
            snap = AppSnapshot(app_id=a.id, country=country, captured_on=dt.date.today(), source_key=SOURCE)
            db.add(snap)
        snap.name, snap.version = a.name, a.current_version or ""
        snap.rating, snap.rating_count, snap.price = a.rating, a.rating_count, a.price
        snap.version_date, snap.release_notes = a.current_version_date, a.release_notes or ""
        snap.min_installs, snap.installs = row.get("minInstalls"), row.get("installs") or ""
        snap.max_installs = row.get("maxInstalls")
    return a


def collect_play(db, countries=("us", "pk"), categories=("APPLICATION", "GAME"), charts=("free", "paid", "grossing"),
                 limit=50, enrich_limit=50, provider=None):
    provider = provider or GooglePlayProvider()
    job = _start_job(db, SOURCE, "play_charts", {"countries": list(countries), "categories": list(categories)})
    hour = utcnow().replace(minute=0, second=0, microsecond=0)
    errors, records, found = [], 0, {}
    denied = False
    for cc in countries:
        for category in categories:
            for chart in charts:
                try:
                    rows = provider.chart(cc, category, chart, limit)
                    # Fetch/validate before replacing an existing same-hour list.
                    db.query(RankSnapshot).filter_by(store=STORE, country=cc, category_id=category,
                                                     chart=chart, captured_hour=hour).delete()
                    for rank, row in enumerate(rows, 1):
                        a = upsert(db, row, cc, category)
                        db.add(RankSnapshot(store=STORE, country=cc, category_id=category, chart=chart,
                                            captured_hour=hour, rank=rank, app_id=a.id, device="android",
                                            price=row.get("price"), source_key=SOURCE))
                        found.setdefault(a.external_id, cc)
                    db.commit()
                    records += len(rows)
                except ProviderError as exc:
                    db.rollback()
                    errors.append(f"{cc}/{category}/{chart}: {exc}")
                    if isinstance(exc, AccessDenied):
                        denied = True
                        break
            if denied:
                break
        if denied:
            break
    # Bounded metadata budget; prioritize never-enriched apps, then oldest observations.
    candidates = list(db.scalars(select(App).where(App.store == STORE, App.external_id.in_(found))
                                .order_by(App.enriched_at.isnot(None), App.enriched_at, App.id).limit(enrich_limit)))
    if not denied:
        for a in candidates:
            try:
                upsert(db, provider.app(a.external_id, found[a.external_id]), found[a.external_id], full=True)
                db.commit()
            except ProviderError as exc:
                errors.append(f"{a.external_id}: {exc}")
                if isinstance(exc, AccessDenied):
                    break
    return _finish_job(db, job, provider.requests_made, records, errors)


def search_play(db, term, country="us", provider=None):
    provider = provider or GooglePlayProvider()
    job = _start_job(db, SOURCE, "play_search", {"term": term, "country": country})
    try:
        rows = provider.search(term, country)
        apps = [upsert(db, r, country) for r in rows]
        db.commit()
        _finish_job(db, job, provider.requests_made, len(apps), [])
        return apps
    except ProviderError as exc:
        _finish_job(db, job, provider.requests_made, 0, [str(exc)])
        raise


def refresh_play(db, a, country="us", provider=None):
    provider = provider or GooglePlayProvider()
    job = _start_job(db, SOURCE, "play_details", {"app": a.external_id, "country": country})
    count, errors = 0, []
    try:
        upsert(db, provider.app(a.external_id, country), country, full=True)
        db.commit()
        count = 1
        for r in provider.reviews(a.external_id, country):
            if db.scalar(select(Review.id).where(Review.app_id == a.id, Review.store_review_id == r["id"])):
                continue
            date = r.get("date")
            db.add(Review(app_id=a.id, store_review_id=r["id"], country=country, rating=r["score"],
                          title=r.get("title") or "", body=r.get("text") or "", author=r.get("userName") or "",
                          version=r.get("version") or "", source_key=SOURCE,
                          posted_at=dt.datetime.fromisoformat(date.replace("Z", "+00:00")).replace(tzinfo=None) if date else None))
            count += 1
        db.commit()
    except ProviderError as exc:
        errors.append(str(exc))
    return _finish_job(db, job, provider.requests_made, count, errors)


def publisher_play(db, publisher, provider=None):
    provider = provider or GooglePlayProvider()
    job = _start_job(db, SOURCE, "play_publisher", {"publisher": publisher.external_id})
    count, errors = 0, []
    try:
        for row in provider.developer(publisher.external_id):
            a = upsert(db, row, "us")
            a.publisher_id = publisher.id
            count += 1
        db.commit()
    except ProviderError as exc:
        errors.append(str(exc))
    return _finish_job(db, job, provider.requests_made, count, errors)


def refresh_counters(db, days: int = 2, limit: int = 600, provider=None):
    """Fetch full listings (incl. the public install counter) for every Play app seen in charts recently.

    One request per app at the provider's rate limit (≈1/s), so ~250 games take ~4 minutes.
    Stops early if Google denies access, preserving data already collected.
    """
    provider = provider or GooglePlayProvider()
    since = utcnow() - dt.timedelta(days=days)
    rows = db.execute(select(RankSnapshot.app_id, RankSnapshot.country).where(
        RankSnapshot.store == STORE, RankSnapshot.captured_hour >= since).distinct()).all()
    country_for = {}
    for app_id, cc in rows:
        country_for.setdefault(app_id, cc)
    viewed_since = utcnow() - dt.timedelta(days=30)
    for a in db.scalars(select(App).where(App.store == STORE, App.last_viewed_at >= viewed_since)):
        country_for.setdefault(a.id, a.metadata_country or "us")
    apps = list(db.scalars(select(App).where(App.id.in_(list(country_for)), App.store == STORE).limit(limit)))
    job = _start_job(db, SOURCE, "play_counters", {"apps": len(apps), "days": days})
    done, errors = 0, []
    for a in apps:
        try:
            upsert(db, provider.app(a.external_id, country_for[a.id]), country_for[a.id], full=True)
            db.commit()
            done += 1
        except AccessDenied as exc:
            db.rollback()
            errors.append(f"Google Play denied access ({exc}); stopped")
            break
        except ProviderError as exc:
            db.rollback()
            errors.append(f"{a.external_id}: {exc}")
    return _finish_job(db, job, provider.requests_made, done, errors)


def capture_counter_if_stale(app_id: int) -> None:
    """Background task: record today's install counter for a Play app opened in the UI (once per day)."""
    from app.db import SessionLocal
    db = SessionLocal()
    try:
        a = db.get(App, app_id)
        if not a or a.store != STORE:
            return
        if db.scalar(select(AppSnapshot.id).where(AppSnapshot.app_id == a.id, AppSnapshot.captured_on == dt.date.today(),
                                                  AppSnapshot.max_installs.isnot(None))):
            return
        try:
            upsert(db, GooglePlayProvider().app(a.external_id, a.metadata_country or "us"), a.metadata_country or "us", full=True)
            db.commit()
        except ProviderError:
            db.rollback()
    finally:
        db.close()
