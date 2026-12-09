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


_COUNTRY_ISO = {
    "pakistan": "PK", "united states": "US", "united states of america": "US", "usa": "US", "u.s.a.": "US", "u.s.": "US",
    "united kingdom": "GB", "uk": "GB", "england": "GB", "scotland": "GB", "great britain": "GB",
    "india": "IN", "china": "CN", "japan": "JP", "south korea": "KR", "korea": "KR", "republic of korea": "KR",
    "germany": "DE", "deutschland": "DE", "france": "FR", "spain": "ES", "italy": "IT", "netherlands": "NL",
    "sweden": "SE", "finland": "FI", "norway": "NO", "denmark": "DK", "switzerland": "CH", "austria": "AT",
    "ireland": "IE", "poland": "PL", "ukraine": "UA", "russia": "RU", "russian federation": "RU",
    "turkey": "TR", "türkiye": "TR", "turkiye": "TR", "cyprus": "CY", "israel": "IL",
    "united arab emirates": "AE", "uae": "AE", "saudi arabia": "SA", "egypt": "EG", "qatar": "QA",
    "singapore": "SG", "hong kong": "HK", "taiwan": "TW", "vietnam": "VN", "viet nam": "VN",
    "thailand": "TH", "malaysia": "MY", "indonesia": "ID", "philippines": "PH", "bangladesh": "BD",
    "canada": "CA", "australia": "AU", "new zealand": "NZ", "brazil": "BR", "mexico": "MX",
    "argentina": "AR", "colombia": "CO", "chile": "CL", "south africa": "ZA", "nigeria": "NG",
    "portugal": "PT", "belgium": "BE", "czech republic": "CZ", "czechia": "CZ", "romania": "RO",
    "greece": "GR", "hungary": "HU", "bulgaria": "BG", "croatia": "HR", "slovakia": "SK",
    "lithuania": "LT", "latvia": "LV", "estonia": "EE", "belarus": "BY", "kazakhstan": "KZ",
    "luxembourg": "LU", "malta": "MT", "iceland": "IS", "jordan": "JO", "lebanon": "LB", "morocco": "MA",
}


def _extract_country(address: str | None) -> str | None:
    if not address:
        return None
    parts = [p.strip(" .") for p in address.replace("\n", ",").split(",") if p.strip(" .")]
    for tok in reversed(parts[-2:]):
        low = tok.lower()
        if low in _COUNTRY_ISO:
            return _COUNTRY_ISO[low]
        if len(tok) == 2 and tok.isalpha():
            return "GB" if tok.upper() == "UK" else tok.upper()
    return None


_COUNTRY_ISO = {
    "pakistan": "PK", "united states": "US", "united states of america": "US", "usa": "US", "u.s.a.": "US", "u.s.": "US",
    "united kingdom": "GB", "uk": "GB", "england": "GB", "scotland": "GB", "great britain": "GB",
    "india": "IN", "china": "CN", "japan": "JP", "south korea": "KR", "korea": "KR", "republic of korea": "KR",
    "germany": "DE", "deutschland": "DE", "france": "FR", "spain": "ES", "italy": "IT", "netherlands": "NL",
    "sweden": "SE", "finland": "FI", "norway": "NO", "denmark": "DK", "switzerland": "CH", "austria": "AT",
    "ireland": "IE", "poland": "PL", "ukraine": "UA", "russia": "RU", "russian federation": "RU",
    "turkey": "TR", "türkiye": "TR", "turkiye": "TR", "cyprus": "CY", "israel": "IL",
    "united arab emirates": "AE", "uae": "AE", "saudi arabia": "SA", "egypt": "EG", "qatar": "QA",
    "singapore": "SG", "hong kong": "HK", "taiwan": "TW", "vietnam": "VN", "viet nam": "VN",
    "thailand": "TH", "malaysia": "MY", "indonesia": "ID", "philippines": "PH", "bangladesh": "BD",
    "canada": "CA", "australia": "AU", "new zealand": "NZ", "brazil": "BR", "mexico": "MX",
    "argentina": "AR", "colombia": "CO", "chile": "CL", "south africa": "ZA", "nigeria": "NG",
    "portugal": "PT", "belgium": "BE", "czech republic": "CZ", "czechia": "CZ", "romania": "RO",
    "greece": "GR", "hungary": "HU", "bulgaria": "BG", "croatia": "HR", "slovakia": "SK",
    "lithuania": "LT", "latvia": "LV", "estonia": "EE", "belarus": "BY", "kazakhstan": "KZ",
    "luxembourg": "LU", "malta": "MT", "iceland": "IS", "jordan": "JO", "lebanon": "LB", "morocco": "MA",
}


def _extract_country(address: str | None) -> str | None:
    if not address:
        return None
    parts = [p.strip(" .") for p in address.replace("\n", ",").split(",") if p.strip(" .")]
    for tok in reversed(parts[-2:]):
        low = tok.lower()
        if low in _COUNTRY_ISO:
            return _COUNTRY_ISO[low]
        if len(tok) == 2 and tok.isalpha():
            return "GB" if tok.upper() == "UK" else tok.upper()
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
            if row.get("developerLegalName"):
                pub.seller_name = row["developerLegalName"]
            legal_cc = _extract_country(row.get("developerLegalAddress"))
            addr_cc = _extract_country(row.get("developerAddress"))
            if legal_cc:
                pub.country, pub.country_source = legal_cc, "google_play_legal_address"
            elif addr_cc:
                pub.country, pub.country_source = addr_cc, "google_play_address"
            a.publisher_id = pub.id
        cats = [c.get("name") for c in (row.get("categories") or []) if isinstance(c, dict) and c.get("name")]
        genres = []
        for g in [row.get("genre"), *cats]:
            if g and g not in genres:
                genres.append(g)
        if genres:
            a.genres = genres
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
        RankSnapshot.store == STORE, RankSnapshot.captured_hour >= since,
        RankSnapshot.category_id.in_(("GAME", "APPLICATION"))).distinct()).all()   # sub-genre lists get batched counters (Trend Finder)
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


def apply_brief(db, a, b, country="us"):
    """Merge a store_details.play_briefs() row into an App: fill empty fields, record today's public install counter."""
    if not b:
        return a
    day = lambda v: dt.date.fromisoformat(v) if v else None
    if not a.release_date and b.get("released"):
        a.release_date = day(b["released"])
    if not a.current_version_date and b.get("updated"):
        a.current_version_date = day(b["updated"])
    if b.get("rating") is not None:
        a.rating = b["rating"]
    if b.get("rating_count") is not None:
        a.rating_count = int(b["rating_count"])
    if a.has_iap is None:
        a.has_iap = b.get("has_iap")
    if not a.icon_url and b.get("icon"):
        a.icon_url = b["icon"]
    gid = b.get("category_id")
    if gid and not a.primary_genre_id:
        a.primary_genre_id, a.primary_genre, a.is_game = gid, b.get("category") or gid, gid.startswith("GAME")
    if b.get("developer_id") and not a.publisher_id:
        pub = db.scalar(select(Publisher).where(Publisher.store == STORE, Publisher.external_id == b["developer_id"]))
        if not pub:
            pub = Publisher(store=STORE, external_id=b["developer_id"], name=b.get("developer") or b["developer_id"],
                            store_url="https://play.google.com/store/apps/dev?id=" + quote(b["developer_id"]))
            db.add(pub)
            db.flush()
        a.publisher_id = pub.id
    pub = db.get(Publisher, a.publisher_id) if a.publisher_id else None
    if pub:
        if b.get("developer_country") and not pub.country:
            pub.country, pub.country_source = b["developer_country"], "google_play_legal_address"
        if b.get("developer_website") and not pub.website:
            pub.website = b["developer_website"][:500]
        if b.get("developer_legal_name") and not pub.seller_name:
            pub.seller_name = b["developer_legal_name"][:300]
    if b.get("installs_exact"):
        listing = db.get(PlayListing, a.id) or PlayListing(app_id=a.id)
        db.add(listing)
        listing.installs = b.get("installs_text") or listing.installs
        listing.min_installs = int(b["installs_min"]) if b.get("installs_min") else listing.min_installs
        listing.max_installs = int(b["installs_exact"])
        listing.observed_at = utcnow()
        snap = db.scalar(select(AppSnapshot).where(AppSnapshot.app_id == a.id, AppSnapshot.country == country,
                                                   AppSnapshot.captured_on == dt.date.today()))
        if not snap:
            snap = AppSnapshot(app_id=a.id, country=country, captured_on=dt.date.today(), source_key=SOURCE,
                               name=a.name, version=a.current_version or "", rating=a.rating, rating_count=a.rating_count,
                               price=a.price, version_date=a.current_version_date, release_notes="")
            db.add(snap)
        snap.max_installs = int(b["installs_exact"])
        snap.min_installs = listing.min_installs
        snap.installs = listing.installs
    a.last_seen = utcnow()
    return a


def backfill_play_basics(db, limit: int = 2000):
    """Fill release date + exact install counter for Play apps that lack them (10 apps per public RPC request)."""
    from app import store_details as sd
    apps = list(db.scalars(select(App).outerjoin(PlayListing, PlayListing.app_id == App.id).where(
        App.store == STORE, (App.release_date.is_(None)) | (PlayListing.max_installs.is_(None))).limit(limit)))
    by_cc = {}
    for a in apps:
        by_cc.setdefault(a.metadata_country or "us", []).append(a)
    done, errors = 0, []
    for cc, group in by_cc.items():
        for i in range(0, len(group), 50):
            chunk = group[i:i + 50]
            try:
                briefs = sd.play_briefs([a.external_id for a in chunk], cc)
            except Exception as exc:
                errors.append(f"{cc}: {exc}")
                break
            for a in chunk:
                if a.external_id in briefs:
                    apply_brief(db, a, briefs[a.external_id], cc)
                    done += 1
            db.commit()
    return {"candidates": len(apps), "filled": done, "errors": errors}


def backfill_publisher_countries(db):
    """Play developers: country from the DSA legal address (one app per developer, 10 per request).
    App Store developers: Apple publishes no country, so copy it from a Google Play developer with the exact same name."""
    from sqlalchemy import func
    from app import store_details as sd
    pubs = list(db.scalars(select(Publisher).where(Publisher.store == STORE, Publisher.country.is_(None))))
    sample = {}
    for p in pubs:
        a = db.scalar(select(App).where(App.publisher_id == p.id).order_by(App.rating_count.desc().nullslast()).limit(1))
        if a:
            sample[a.external_id] = a
    play_filled = 0
    ids = list(sample)
    for i in range(0, len(ids), 50):
        try:
            briefs = sd.play_briefs(ids[i:i + 50], "us")
        except Exception:
            break
        for pkg, b in briefs.items():
            before = sample[pkg].publisher.country if sample[pkg].publisher else None
            apply_brief(db, sample[pkg], b, sample[pkg].metadata_country or "us")
            if not before and sample[pkg].publisher and sample[pkg].publisher.country:
                play_filled += 1
        db.commit()
    known = {}
    for name, cc in db.execute(select(Publisher.name, Publisher.country).where(
            Publisher.store == STORE, Publisher.country.isnot(None))):
        known.setdefault(name.strip().lower(), set()).add(cc)
    ios_filled = 0
    for p in db.scalars(select(Publisher).where(Publisher.store == "ios", Publisher.country.is_(None))):
        ccs = known.get(p.name.strip().lower())
        if ccs and len(ccs) == 1:
            p.country, p.country_source = next(iter(ccs)), "matched_google_play_developer_name"
            ios_filled += 1
    db.commit()
    return {"play_candidates": len(pubs), "play_filled": play_filled, "ios_filled_by_name": ios_filled}
