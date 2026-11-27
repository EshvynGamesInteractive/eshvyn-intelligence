"""Tracked-app refresh and observed history.

Everything here is *observed* public data (store listings) or *first-party* imports. No estimates are created.
"""
from __future__ import annotations

import datetime as dt
from collections import defaultdict
from typing import Dict, Iterable, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ingest import _finish_job, _start_job, apply_lookup
from app.models import App, AppSnapshot, RankSnapshot, TrackedApp
from collectors.apple import AppleLookupProvider
from collectors.base import AccessDenied, ProviderError


def tracked_app_ids(db: Session, org_id: Optional[int] = None, kind: Optional[str] = None) -> List[int]:
    q = select(TrackedApp.app_id).distinct()
    if org_id is not None:
        q = q.where(TrackedApp.org_id == org_id)
    if kind:
        q = q.where(TrackedApp.kind == kind)
    return list(db.scalars(q))


def refresh_apps(db: Session, app_ids: Iterable[int], apple: Optional[AppleLookupProvider] = None, play=None,
                 reviews: bool = False) -> dict:
    """Refresh listings for specific apps on both stores; writes today's snapshot per app."""
    from app.play_ingest import refresh_play, upsert as play_upsert
    from collectors.google_play import GooglePlayProvider

    apps = list(db.scalars(select(App).where(App.id.in_(list(app_ids)))))
    ios = [a for a in apps if a.store == "ios"]
    android = [a for a in apps if a.store == "google_play"]
    result = {"requested": len(apps), "refreshed": 0, "failed": [], "jobs": []}

    if ios:
        apple = apple or AppleLookupProvider(per_second=0.5)
        job = _start_job(db, apple.info.key, "tracked_refresh", {"apps": len(ios)})
        errors, done = [], 0
        by_country: Dict[str, List[App]] = defaultdict(list)
        for a in ios:
            by_country[a.metadata_country or "us"].append(a)
        for cc, group in by_country.items():
            try:
                rows = apple.lookup([a.external_id for a in group], country=cc)
                seen = set()
                for r in rows:
                    apply_lookup(db, r, cc)
                    seen.add(r["external_id"])
                    done += 1
                db.commit()
                for a in group:
                    if a.external_id not in seen:
                        errors.append(f"{a.name}: not available in the {cc.upper()} App Store (removed or region-locked)")
            except ProviderError as exc:
                db.rollback()
                errors.append(f"Apple {cc.upper()}: {exc}")
        _finish_job(db, job, apple.requests_made, done, errors)
        result["refreshed"] += done
        result["failed"] += errors
        result["jobs"].append(job.id)

    if android:
        play = play or GooglePlayProvider()
        job = _start_job(db, play.info.key, "tracked_refresh", {"apps": len(android)})
        errors, done = [], 0
        for a in android:
            try:
                if reviews:
                    sub = refresh_play(db, a, a.metadata_country or "us", provider=play)
                    if sub.status == "failed":
                        raise ProviderError(sub.error)
                else:
                    play_upsert(db, play.app(a.external_id, a.metadata_country or "us"), a.metadata_country or "us", full=True)
                    db.commit()
                done += 1
            except AccessDenied as exc:
                db.rollback()
                errors.append(f"Google Play denied access ({exc}); stopped to respect rate limits")
                break
            except ProviderError as exc:
                db.rollback()
                errors.append(f"{a.name}: {exc}")
        _finish_job(db, job, play.requests_made, done, errors)
        result["refreshed"] += done
        result["failed"] += errors
        result["jobs"].append(job.id)
    return result


def refresh_tracked(db: Session, org_id: Optional[int] = None, kind: Optional[str] = None, **kw) -> dict:
    return refresh_apps(db, tracked_app_ids(db, org_id, kind), **kw)


# ------------------------------------------------------------------ history
def history(db: Session, app_id: int, days: int = 365) -> dict:
    since = dt.date.today() - dt.timedelta(days=days)
    snaps = list(db.scalars(select(AppSnapshot).where(AppSnapshot.app_id == app_id, AppSnapshot.captured_on >= since)
                            .order_by(AppSnapshot.captured_on)))
    series: Dict[str, list] = defaultdict(list)
    for s in snaps:
        series[s.country].append({"date": s.captured_on.isoformat(), "rating": s.rating, "rating_count": s.rating_count,
                                  "min_installs": s.min_installs, "installs": s.installs, "max_installs": s.max_installs, "version": s.version,
                                  "price": s.price})
    return {"series": dict(series), "changes": changes(snaps), "metrics": growth(snaps),
            "installs": install_metrics(snaps)}


def changes(snaps: List[AppSnapshot]) -> List[dict]:
    """Observed change log: version releases, install-bracket moves, price changes, renames."""
    out, last = [], {}
    for s in sorted(snaps, key=lambda x: (x.country, x.captured_on)):
        p = last.get(s.country)
        if p:
            if s.version and p.version and s.version != p.version:
                out.append({"date": s.captured_on.isoformat(), "country": s.country, "kind": "version",
                            "text": f"Version {p.version} → {s.version}"})
            if s.min_installs and p.min_installs and s.min_installs != p.min_installs:
                out.append({"date": s.captured_on.isoformat(), "country": s.country, "kind": "installs_bracket",
                            "text": f"Install bracket {p.installs or p.min_installs} → {s.installs or s.min_installs}"})
            if s.price is not None and p.price is not None and s.price != p.price:
                out.append({"date": s.captured_on.isoformat(), "country": s.country, "kind": "price",
                            "text": f"Price {p.price} → {s.price}"})
            if s.name and p.name and s.name != p.name:
                out.append({"date": s.captured_on.isoformat(), "country": s.country, "kind": "name",
                            "text": f"Renamed “{p.name}” → “{s.name}”"})
        last[s.country] = s
    return sorted(out, key=lambda c: c["date"], reverse=True)


def growth(snaps: List[AppSnapshot]) -> Dict[str, dict]:
    """Observed rating-count growth per storefront over 7 and 30 days (needs history at both ends)."""
    by_cc: Dict[str, List[AppSnapshot]] = defaultdict(list)
    for s in snaps:
        if s.rating_count is not None:
            by_cc[s.country].append(s)
    out = {}
    for cc, pts in by_cc.items():
        pts.sort(key=lambda x: x.captured_on)
        end = pts[-1]
        res = {"latest": end.rating_count, "as_of": end.captured_on.isoformat(), "days_of_history":
               (end.captured_on - pts[0].captured_on).days}
        for window in (7, 30):
            # Prefer the most recent point at least `window` days old (closest to the window);
            # otherwise the oldest point, accepted only if it covers at least half the window.
            older = [p for p in pts if (end.captured_on - p.captured_on).days >= window]
            start = older[-1] if older else pts[0]
            span = (end.captured_on - start.captured_on).days
            if span >= max(1, window // 2):
                res[f"ratings_delta_{window}d"] = end.rating_count - start.rating_count
                res[f"ratings_window_{window}d"] = span
            else:
                res[f"ratings_delta_{window}d"] = None
        out[cc] = res
    return out


def rank_moves(db: Session, app_ids: List[int], hours_back: int = 24 * 7) -> Dict[int, List[dict]]:
    """Best rank now vs best rank ~N hours ago per chart (observed)."""
    if not app_ids:
        return {}
    since = dt.datetime.utcnow() - dt.timedelta(hours=hours_back + 24)
    rows = db.execute(select(RankSnapshot.app_id, RankSnapshot.store, RankSnapshot.country, RankSnapshot.category_id,
                             RankSnapshot.chart, RankSnapshot.captured_hour, RankSnapshot.rank)
                      .where(RankSnapshot.app_id.in_(app_ids), RankSnapshot.captured_hour >= since)).all()
    grouped = defaultdict(list)
    for app_id, store, cc, cat, chart, hour, rank in rows:
        grouped[(app_id, store, cc, cat, chart)].append((hour, rank))
    out: Dict[int, List[dict]] = defaultdict(list)
    for (app_id, store, cc, cat, chart), pts in grouped.items():
        pts.sort()
        now_h, now_r = pts[-1]
        old = [r for h, r in pts if h <= now_h - dt.timedelta(hours=hours_back - 12)]
        out[app_id].append({"store": store, "country": cc, "category_id": cat, "chart": chart, "rank": now_r,
                            "previous_rank": old[-1] if old else None,
                            "change": (old[-1] - now_r) if old else None, "captured_at": now_h.isoformat()})
    return out


# ------------------------------------------------------------------ Google Play install counter
def install_points(snaps: List[AppSnapshot]) -> List[tuple]:
    """(date, counter) per day; the counter is worldwide so take the max across storefront snapshots."""
    by_day: Dict[dt.date, int] = {}
    for s in snaps:
        if s.max_installs:
            by_day[s.captured_on] = max(by_day.get(s.captured_on, 0), s.max_installs)
    return sorted(by_day.items())


def install_metrics(snaps: List[AppSnapshot]) -> Optional[dict]:
    """Observed installs from Google Play's public page counter (maxInstalls): per day / 7 / 30 days / month.

    Each figure reports the days it actually covers. Gaps between collections are averaged per day and flagged.
    Negative changes (Google corrections) are reported as unavailable, never as negative installs.
    """
    pts = install_points(snaps)
    if not pts:
        return None
    daily = []
    for (d0, c0), (d1, c1) in zip(pts, pts[1:]):
        gap = (d1 - d0).days or 1
        delta = c1 - c0
        # Google refreshes this counter irregularly for some apps: an unchanged value means "no update", not 0 installs.
        daily.append({"date": d1.isoformat(), "installs": round(delta / gap) if delta > 0 else None,
                      "averaged_over_days": gap if gap > 1 else None,
                      "status": "ok" if delta > 0 else ("not_updated" if delta == 0 else "decreased")})
    end_d, end_c = pts[-1]

    def window(days: int) -> dict:
        older = [p for p in pts if (end_d - p[0]).days >= days]
        start = older[-1] if older else pts[0]
        span = (end_d - start[0]).days
        if span == 0:
            return {"value": None, "days_covered": 0, "complete": False,
                    "reason": "Needs a second daily snapshot (collected automatically every day)"}
        delta = end_c - start[1]
        if delta == 0:
            return {"value": None, "days_covered": span, "complete": span >= days,
                    "reason": f"Counter not updated by Google in the last {span} day(s); it refreshes irregularly for some apps"}
        return {"value": delta if delta > 0 else None, "days_covered": span, "complete": span >= days,
                "reason": None if span >= days else f"Only {span} of {days} days collected so far"}
    months: Dict[str, dict] = {}
    for i, (d, c) in enumerate(pts):
        key = d.strftime("%Y-%m")
        prev = pts[i - 1] if i else None
        m = months.setdefault(key, {"month": key, "installs": 0, "days_covered": 0})
        if prev:
            delta = c - prev[1]
            gap = (d - prev[0]).days
            if delta >= 0:
                m["installs"] += delta
                m["days_covered"] += gap
    last = daily[-1] if daily else None
    last_day = {"value": None, "reason": "Needs a second daily snapshot"}
    if last:
        last_day = {"value": last["installs"], "date": last["date"], "averaged_over_days": last["averaged_over_days"]}
        if last["status"] == "not_updated":
            last_day["reason"] = "Counter not updated by Google since the previous snapshot"
    return {"counter": end_c, "as_of": end_d.isoformat(), "last_day": last_day,
            "last_7d": window(7), "last_30d": window(30), "daily": daily,
            "by_month": [m for m in months.values() if m["days_covered"]],
            "provenance": "observed", "source": "Google Play public page install counter (maxInstalls), worldwide",
            "note": "Google doesn't document this counter; it is worldwide (not per country) and can lag by a day or two."}


def install_metrics_for(db: Session, app_ids: List[int], days: int = 400) -> Dict[int, dict]:
    if not app_ids:
        return {}
    since = dt.date.today() - dt.timedelta(days=days)
    grouped: Dict[int, List[AppSnapshot]] = defaultdict(list)
    for s in db.scalars(select(AppSnapshot).where(AppSnapshot.app_id.in_(app_ids), AppSnapshot.captured_on >= since,
                                                  AppSnapshot.max_installs.isnot(None))):
        grouped[s.app_id].append(s)
    out = {}
    for app_id, snaps in grouped.items():
        m = install_metrics(snaps)
        if m:
            m = {k: v for k, v in m.items() if k != "daily"}
            out[app_id] = m
    return out
