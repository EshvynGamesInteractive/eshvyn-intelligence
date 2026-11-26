"""Live store discovery. URLs/IDs are parsed, never fetched as arbitrary URLs."""
from __future__ import annotations

import re
from urllib.parse import parse_qs, unquote, urlparse

from sqlalchemy import select

from app.models import App, Publisher, utcnow
from app.ingest import apply_lookup, _start_job, _finish_job
from app.play_ingest import upsert
from collectors.apple import AppleLookupProvider
from collectors.google_play import GooglePlayProvider
from collectors.base import AccessDenied, ProviderError


def parse_target(query, store, kind="auto"):
    query = query.strip()
    if query.startswith(("https://", "http://")):
        url = urlparse(query)
        if url.hostname == "play.google.com":
            identity = parse_qs(url.query).get("id", [""])[0]
            if not identity or url.path not in ("/store/apps/details", "/store/apps/dev", "/store/apps/developer"):
                raise ValueError("Paste a Google Play app or developer profile link.")
            return "google_play", "app" if url.path.endswith("/details") else "publisher", identity
        if url.hostname in ("apps.apple.com", "itunes.apple.com"):
            found = re.search(r"/id(\d+)", url.path)
            if not found:
                raise ValueError("Apple links must include an app or developer ID.")
            return "ios", "publisher" if "/developer/" in url.path else "app", found.group(1)
        raise ValueError("Use a play.google.com or apps.apple.com link, or search by name.")
    if query.startswith("pub:"):
        return store, "publisher", query[4:].strip()
    if store == "google_play" and re.fullmatch(r"[A-Za-z][\w]*(?:\.[\w]+){2,}", query):
        return store, "app", query
    if store == "ios" and query.removeprefix("id").isdigit():
        return store, "publisher" if kind == "publisher" else "app", query.removeprefix("id")
    return store, kind, query


def discover(db, query, store="google_play", country="pk", kind="auto", play=None, apple=None, resolve_target=True):
    store, kind, term = parse_target(query, store, kind) if resolve_target else (store, kind, query.strip())
    if not term:
        raise ValueError("Enter an app, studio name or store link.")
    provider = (play or GooglePlayProvider()) if store == "google_play" else (apple or AppleLookupProvider())
    source = "google_play_public" if store == "google_play" else "apple_itunes_lookup"
    job = _start_job(db, source, "live_discovery", {"query": query, "country": country, "kind": kind})
    warnings, apps = [], []
    try:
        if store == "ios":
            if kind == "app":
                rows = provider.lookup([term], country=country)
            elif kind == "publisher" and term.isdigit():
                rows = provider.developer_apps(term, country)
            else:
                rows = provider.search(term, country, limit=50)
                if kind == "publisher":
                    rows = [r for r in rows if term.casefold() in r.get("publisher_name", "").casefold()]
            apps = [apply_lookup(db, row, country) for row in rows]
        else:
            if kind == "app":
                rows = [provider.app(term, country)]
            elif kind == "publisher":
                try:
                    rows = provider.developer(term, country)
                except AccessDenied:
                    raise
                except ProviderError:
                    if query.startswith(("https://", "http://")):
                        raise
                    rows = []
                if not rows and not query.startswith(("https://", "http://")):
                    rows = provider.search(term, country, limit=30)
                    rows = [r for r in rows if term.casefold() in r.get("developer", "").casefold()]
            else:
                rows = provider.search(term, country, limit=20)
                # Include the developer profile for studio names: name search alone is not a portfolio lookup.
                if kind == "auto":
                    try:
                        studio_rows = provider.developer(term, country)
                        rows = studio_rows + rows
                    except AccessDenied:
                        raise
                    except ProviderError:
                        # A keyword need not be a developer; normal search results remain valid.
                        pass
            seen = set()
            for row in rows:
                if not row.get("appId") or row["appId"] in seen:
                    continue
                seen.add(row["appId"])
                full = "minInstalls" in row
                # Enrich first five results immediately, preserving provider order and all remaining results.
                if not full and len(apps) < 5:
                    try:
                        row = provider.app(row["appId"], country)
                        full = True
                    except AccessDenied:
                        raise
                    except ProviderError as exc:
                        warnings.append(f"Details unavailable for {row['appId']}: {exc}")
                a = upsert(db, row, country, full=full)
                if not full and row.get("developer"):
                    # A public developer name is a valid lookup identifier, not a guessed numeric ID.
                    name = row["developer"]
                    pub = db.scalar(select(Publisher).where(Publisher.store == store, Publisher.name == name))
                    if not pub:
                        from urllib.parse import urlencode
                        pub = Publisher(store=store, external_id=name, name=name,
                                        store_url="https://play.google.com/store/apps/developer?" + urlencode({"id": name}))
                        db.add(pub)
                        db.flush()
                    if not a.publisher_id:
                        a.publisher_id = pub.id
                apps.append(a)
        db.commit()
        # Refresh relationships after newly assigned publishers/listings, avoiding stale cached attributes.
        for a in apps:
            db.refresh(a)
        _finish_job(db, job, provider.requests_made, len(apps), warnings)
        return apps, {"source": source, "store": store, "country": country, "live": True,
                      "fetched_at": utcnow().isoformat(), "warnings": warnings,
                      "message": "No public results in this storefront. Try another country or paste an exact app/developer link." if not apps else ""}
    except ProviderError as exc:
        db.rollback()
        _finish_job(db, job, provider.requests_made, 0, [str(exc)])
        raise
