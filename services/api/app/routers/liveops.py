"""Live Ops Intelligence: events games run, as the stores publish them.

Observed: App Store In-App Events and Google Play "Events & offers" (kind, title, text, start/end dates), collected
daily for tracked games and today's top game charts, and kept after they end. Mechanic and season tags are rules over
the event text. Version changes come from the daily listing snapshots. Grossing-rank change around an event is an
association, never shown as cause. Game deconstructions are your team's own write-ups.
"""
from __future__ import annotations

import datetime as dt
import logging
from collections import Counter, defaultdict
from statistics import median
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app import liveops as lo
from app.db import get_db
from app.models import (App, AppgazersEstimate, AppgazersHistory, AppMonetization, AppSnapshot, AppTag, AuditLog, GameDeconstruction,
                        GameReview, LiveOpsEvent, LiveOpsScan, RankSnapshot, TrackedApp, User, utcnow)
from app.routers.monetization import latest_chart
from app.security import current_user, require_role

log = logging.getLogger("eshvyn.liveops")
router = APIRouter(prefix="/api/liveops", tags=["liveops"])
STORE = Query("google_play", pattern="^(google_play|ios)$")
COUNTRY = Query("pk", pattern="^[a-z]{2}$")
SCOPE = Query("charts", pattern="^(charts|tracked|mine|all)$")
GAME_CATS = {"google_play": "GAME", "ios": "6014"}


# ------------------------------------------------------------------ collection
def _upsert(db: Session, app: App, country: str, events: List[dict], now: dt.datetime) -> int:
    for e in events:
        row = db.scalar(select(LiveOpsEvent).where(LiveOpsEvent.store == app.store, LiveOpsEvent.external_id == e["external_id"]))
        if row is None:
            row = LiveOpsEvent(store=app.store, external_id=e["external_id"], app_id=app.id, first_seen=now, countries=[])
            db.add(row)
        for k in ("kind", "kind_label", "title", "subtitle", "description", "start_at", "end_at", "promo_start_at", "url", "image_url"):
            v = e.get(k)
            if v not in (None, "") or getattr(row, k) is None:
                setattr(row, k, v if v is not None else ("" if k not in ("start_at", "end_at", "promo_start_at") else None))
        row.mechanics, row.season = lo.tag_text(row.title, row.subtitle, row.description)
        if country not in (row.countries or []):
            row.countries = sorted({*(row.countries or []), country})
        row.last_seen = now
    return len(events)


def _scan_targets(db: Session, store: str, max_age_hours: int) -> List[tuple[App, str]]:
    want: Dict[tuple, None] = {}
    tracked = [a for (a,) in db.execute(select(App).join(TrackedApp, TrackedApp.app_id == App.id).where(App.store == store).distinct())]
    for a in tracked:
        for cc in ("us", "pk"):
            want[(a.id, cc)] = None
    apps = {a.id: a for a in tracked}
    for cc in ("pk", "us"):
        for ch in ("grossing", "free"):
            for _, a in latest_chart(db, store, cc, ch, 100)[1]:
                apps[a.id] = a
                want[(a.id, cc)] = None
    if not want:
        return []
    seen = {(s.app_id, s.country): s.fetched_at for s in db.scalars(select(LiveOpsScan).where(LiveOpsScan.app_id.in_(list(apps))))}
    cutoff = utcnow() - dt.timedelta(hours=max_age_hours)
    todo = [k for k in want if k not in seen] + sorted((k for k in want if k in seen and seen[k] < cutoff), key=lambda k: seen[k])
    return [(apps[i], cc) for i, cc in todo]


def scan_events(db: Session, ios_limit: int = 300, play_limit: int = 120, max_age_hours: int = 20,
                ios_fetch=None, play_fetch=None) -> dict:
    """Daily step. Games never checked go first, then the longest-unchecked. Google Play details are fetched only for
    events not stored yet, so a daily re-check costs one page per game."""
    ios_fetch = ios_fetch or lo.fetch_ios_events
    play_fetch = play_fetch or lo.fetch_play_events
    out = {"scanned": 0, "events": 0, "new": 0, "unavailable": 0, "errors": 0}
    before = db.scalar(select(func.count()).select_from(LiveOpsEvent)) or 0
    for store, limit in (("ios", ios_limit), ("google_play", play_limit)):
        errors_in_row = 0
        for app, cc in _scan_targets(db, store, max_age_hours)[:limit]:
            now = utcnow()
            seen_known = 0
            try:
                if store == "ios":
                    events = ios_fetch(app.external_id, cc)
                else:
                    known = {e.external_id: {"external_id": e.external_id} for e in db.scalars(select(LiveOpsEvent).where(
                        LiveOpsEvent.app_id == app.id, LiveOpsEvent.end_at > now - dt.timedelta(days=1)))}
                    events = play_fetch(app.external_id, cc, known)
                    if events is not None:   # events already stored come back as {external_id} only: just mark them seen
                        for e in events:
                            if "title" not in e:
                                row = db.scalar(select(LiveOpsEvent).where(LiveOpsEvent.store == store, LiveOpsEvent.external_id == e["external_id"]))
                                if row is not None:
                                    row.last_seen = now
                                    row.countries = sorted({*(row.countries or []), cc})
                        seen_known = sum(1 for e in events if "title" not in e)
                        events = [e for e in events if "title" in e]
                errors_in_row = 0
            except Exception as e:   # a blocked store stops this store's part, not the whole step
                log.info("liveops scan failed for %s %s: %s", app.external_id, cc, e)
                out["errors"] += 1
                errors_in_row += 1
                db.merge(LiveOpsScan(app_id=app.id, country=cc, status="error", events_seen=0, fetched_at=now))
                if errors_in_row >= 5:
                    break
                continue
            if events is None:
                db.merge(LiveOpsScan(app_id=app.id, country=cc, status="unavailable", events_seen=0, fetched_at=now))
                out["unavailable"] += 1
            else:
                n = _upsert(db, app, cc, events, now) + (seen_known if store == "google_play" else 0)
                out["events"] += n
                db.merge(LiveOpsScan(app_id=app.id, country=cc, status="ok", events_seen=n, fetched_at=now))
            out["scanned"] += 1
            db.commit()
    out["new"] = (db.scalar(select(func.count()).select_from(LiveOpsEvent)) or 0) - before
    return out


@router.post("/scan")
def scan_now(limit: int = Query(40, ge=1, le=200), _: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    return scan_events(db, ios_limit=limit, play_limit=max(1, limit // 2))


@router.get("/status")
def status(_: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.execute(select(App.store, LiveOpsScan.status, func.count(), func.max(LiveOpsScan.fetched_at)).join(App, App.id == LiveOpsScan.app_id)
                      .group_by(App.store, LiveOpsScan.status)).all()
    return {"scans": [{"store": s, "status": st, "games": n, "latest": t.isoformat() + "Z" if t else None} for s, st, n, t in rows],
            "events": db.scalar(select(func.count()).select_from(LiveOpsEvent)) or 0,
            "first_seen": (lambda t: t.isoformat() + "Z" if t else None)(db.scalar(select(func.min(LiveOpsEvent.first_seen))))}


# ------------------------------------------------------------------ reading
def _scope_ids(db: Session, user: User, store: str, country: str, scope: str) -> Optional[set]:
    if scope == "all":
        return None
    if scope in ("tracked", "mine"):
        q = select(TrackedApp.app_id).where(TrackedApp.org_id == user.org_id)
        if scope == "mine":
            q = q.where(TrackedApp.kind == "own")
        return {i for (i,) in db.execute(q)}
    ids = set()
    for ch in ("grossing", "free"):
        ids |= {a.id for _, a in latest_chart(db, store, country, ch, 100)[1]}
    return ids


def _status(e: LiveOpsEvent, now: dt.datetime) -> str:
    if e.start_at and e.start_at > now:
        return "upcoming"
    if e.end_at and e.end_at < now:
        return "ended"
    return "live"


def _days(e: LiveOpsEvent) -> Optional[float]:
    return round((e.end_at - e.start_at).total_seconds() / 86400, 1) if e.start_at and e.end_at and e.end_at >= e.start_at else None


def event_dict(e: LiveOpsEvent, apps: Dict[int, App], now: dt.datetime) -> dict:
    a = apps.get(e.app_id)
    return {"id": e.id, "store": e.store, "kind": e.kind, "kind_label": e.kind_label or lo.KIND_LABELS.get(e.kind, e.kind), "title": e.title,
            "subtitle": e.subtitle, "description": e.description[:600], "start_at": e.start_at.isoformat() + "Z" if e.start_at else None,
            "end_at": e.end_at.isoformat() + "Z" if e.end_at else None, "days": _days(e), "status": _status(e, now), "url": e.url,
            "image_url": e.image_url, "countries": e.countries, "mechanics": e.mechanics, "season": e.season,
            "first_seen": e.first_seen.isoformat() + "Z",
            "app": {"id": a.id, "name": a.name, "icon_url": a.icon_url, "genre": a.primary_genre, "publisher": a.publisher.name if a.publisher else ""} if a else None}


def _events(db: Session, user: User, store: str, country: str, scope: str, since: Optional[dt.datetime] = None,
            until: Optional[dt.datetime] = None) -> tuple[List[LiveOpsEvent], Dict[int, App], Optional[set]]:
    ids = _scope_ids(db, user, store, country, scope)
    q = select(LiveOpsEvent).where(LiveOpsEvent.store == store)
    if ids is not None:
        if not ids:
            return [], {}, ids
        q = q.where(LiveOpsEvent.app_id.in_(ids))
    if since:
        q = q.where(or_(LiveOpsEvent.end_at.is_(None), LiveOpsEvent.end_at >= since))
    if until:
        q = q.where(or_(LiveOpsEvent.start_at.is_(None), LiveOpsEvent.start_at <= until))
    rows = list(db.scalars(q.order_by(LiveOpsEvent.start_at.desc())))
    if scope == "charts":   # events seen in this storefront (stores can run region-specific events)
        rows = [e for e in rows if country in (e.countries or [])]
    apps = {a.id: a for a in db.scalars(select(App).where(App.id.in_({e.app_id for e in rows})))} if rows else {}
    return rows, apps, ids


def _meta(db: Session) -> dict:
    first = db.scalar(select(func.min(LiveOpsEvent.first_seen)))
    return {"source": "App Store In-App Events and Google Play 'Events & offers' on public listings; observed",
            "history_since": first.date().isoformat() if first else None,
            "note": "Stores show only current and upcoming events, so history starts on the first collection day. Mechanic and season tags are "
                    "rules over the event text."}


@router.get("/events")
def events(store: str = STORE, country: str = COUNTRY, scope: str = SCOPE, status: str = Query("all", pattern="^(all|live|upcoming|ended|current)$"),
           kind: str = "", mechanic: str = "", season: str = "", q: str = "", app_id: Optional[int] = None, max_days: Optional[float] = None,
           limit: int = Query(300, ge=1, le=2000), user: User = Depends(current_user), db: Session = Depends(get_db)):
    now = utcnow()
    rows, apps, _ = _events(db, user, store, country, "all" if app_id else scope)
    term = q.strip().lower()
    out = []
    for e in rows:
        st = _status(e, now)
        if app_id and e.app_id != app_id:
            continue
        if status == "current" and st == "ended" or status not in ("all", "current") and st != status:
            continue
        if kind and e.kind != kind or mechanic and mechanic not in (e.mechanics or []) or season and e.season != season:
            continue
        if max_days is not None and (_days(e) is None or _days(e) > max_days):
            continue
        if term and term not in f"{e.title} {e.subtitle} {apps[e.app_id].name if e.app_id in apps else ''}".lower():
            continue
        out.append(event_dict(e, apps, now))
    kinds = Counter(x["kind"] for x in out)
    return {"data": out[:limit], "total": len(out), "kinds": [{"kind": k, "label": lo.KIND_LABELS.get(k, k), "events": v} for k, v in kinds.most_common()],
            "labels": {"kinds": lo.KIND_LABELS, "mechanics": lo.MECHANIC_LABELS, "seasons": lo.SEASON_LABELS}, "meta": _meta(db)}


@router.get("/overview")
def overview(store: str = STORE, country: str = COUNTRY, scope: str = SCOPE, user: User = Depends(current_user), db: Session = Depends(get_db)):
    now = utcnow()
    rows, apps, ids = _events(db, user, store, country, scope)
    live = [e for e in rows if _status(e, now) == "live"]
    soon = [e for e in rows if e.start_at and now < e.start_at <= now + dt.timedelta(days=7)]
    recent = [e for e in rows if e.start_at and e.start_at >= now - dt.timedelta(days=30)]
    per_game = Counter(e.app_id for e in rows)
    scanned = {s.app_id for s in db.scalars(select(LiveOpsScan).where(LiveOpsScan.status == "ok", *( [LiveOpsScan.app_id.in_(ids)] if ids is not None else [])))}
    durations = [d for d in (_days(e) for e in rows) if d is not None]
    return {"kpis": {"games_in_scope": len(ids) if ids is not None else None, "games_checked": len(scanned), "games_with_events": len(per_game),
                     "live_now": len(live), "starting_7d": len(soon), "started_30d": len(recent), "events_total": len(rows),
                     "median_days": median(durations) if durations else None},
            "kinds": [{"kind": k, "label": lo.KIND_LABELS.get(k, k), "events": v} for k, v in Counter(e.kind for e in rows).most_common()],
            "mechanics": [{"mechanic": k, "label": lo.MECHANIC_LABELS[k], "events": v} for k, v in Counter(m for e in rows for m in e.mechanics or []).most_common()],
            "top_games": [{"app": event_dict(next(e for e in rows if e.app_id == aid), apps, now)["app"], "events": n,
                           "live": sum(1 for e in live if e.app_id == aid)} for aid, n in per_game.most_common(15)],
            "live": [event_dict(e, apps, now) for e in sorted(live, key=lambda e: e.end_at or now)[:24]],
            "upcoming": [event_dict(e, apps, now) for e in sorted(soon, key=lambda e: e.start_at)[:24]], "meta": _meta(db)}


@router.get("/calendar")
def calendar(store: str = STORE, country: str = COUNTRY, scope: str = SCOPE, start: Optional[dt.date] = None, end: Optional[dt.date] = None,
             user: User = Depends(current_user), db: Session = Depends(get_db)):
    now = utcnow()
    s = dt.datetime.combine(start or (now.date() - dt.timedelta(days=14)), dt.time())
    e_ = dt.datetime.combine(end or (now.date() + dt.timedelta(days=30)), dt.time(23, 59))
    if (e_ - s).days > 120:
        raise HTTPException(422, "Choose a window of at most 120 days.")
    rows, apps, _ = _events(db, user, store, country, scope, since=s, until=e_)
    games = defaultdict(list)
    for ev in rows:
        if ev.start_at:
            games[ev.app_id].append(event_dict(ev, apps, now))
    return {"start": s.date().isoformat(), "end": e_.date().isoformat(), "today": now.date().isoformat(),
            "games": sorted([{"app": evs[0]["app"], "events": sorted(evs, key=lambda x: x["start_at"])} for evs in games.values()],
                            key=lambda g: (-len(g["events"]), g["app"]["name"] if g["app"] else "")), "meta": _meta(db)}


@router.get("/breakdown")
def breakdown(store: str = STORE, country: str = COUNTRY, scope: str = SCOPE, by: str = Query("mechanic", pattern="^(mechanic|season|kind|duration|month)$"),
              user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Events grouped by mechanic tag, season, kind, duration bucket or start month, with games and examples per group."""
    now = utcnow()
    rows, apps, _ = _events(db, user, store, country, scope)

    def keys(e):
        if by == "mechanic":
            return e.mechanics or ["untagged"]
        if by == "season":
            return [e.season] if e.season else []
        if by == "kind":
            return [e.kind]
        if by == "month":
            return [e.start_at.strftime("%Y-%m")] if e.start_at else []
        d = _days(e)
        return [] if d is None else ["≤ 1 day" if d <= 1 else "2–3 days" if d <= 3 else "4–7 days" if d <= 7 else "8–14 days" if d <= 14 else "15–30 days" if d <= 30 else "Over 30 days"]
    groups = defaultdict(list)
    for e in rows:
        for k in keys(e):
            groups[k].append(e)
    labels = {"mechanic": {**lo.MECHANIC_LABELS, "untagged": "No mechanic tag"}, "season": lo.SEASON_LABELS, "kind": lo.KIND_LABELS}.get(by, {})
    order = ["≤ 1 day", "2–3 days", "4–7 days", "8–14 days", "15–30 days", "Over 30 days"]
    out = [{"key": k, "label": labels.get(k, k), "events": len(es), "games": len({e.app_id for e in es}),
            "median_days": median([d for d in map(_days, es) if d is not None]) if any(_days(e) is not None for e in es) else None,
            "examples": [event_dict(e, apps, now) for e in sorted(es, key=lambda e: e.start_at or now, reverse=True)[:6]]} for k, es in groups.items()]
    out.sort(key=lambda g: order.index(g["key"]) if by == "duration" else g["key"] if by == "month" else -g["events"])
    return {"by": by, "events": len(rows), "groups": out, "labels": labels, "meta": _meta(db)}


def _tag_ids(db: Session, tag: str) -> set:
    return {i for (i,) in db.execute(select(AppTag.app_id).where(AppTag.tag == tag))}


@router.get("/systems")
def systems(store: str = STORE, country: str = COUNTRY, scope: str = SCOPE, system: str = Query("pass", pattern="^(pass|rewards|offers)$"),
            user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Battle passes, reward systems or promotional offers: listing tags, matching events, and App Store in-app purchase items."""
    now = utcnow()
    ids = _scope_ids(db, user, store, country, scope)
    rows, apps, _ = _events(db, user, store, country, scope)
    if system == "pass":
        tag, mech, words = "battle-pass", {"pass"}, ("pass", "season")
        ev = [e for e in rows if mech & set(e.mechanics or []) or e.kind == "new_season"]
    elif system == "rewards":
        tag, mech, words = "daily-rewards", {"login_rewards", "boost"}, ("reward", "daily", "login", "gift")
        ev = [e for e in rows if mech & set(e.mechanics or [])]
    else:
        tag, mech, words = "", {"sale"}, ("pack", "bundle", "offer", "deal", "sale", "starter", "special")
        ev = [e for e in rows if e.kind == "offer" or "sale" in (e.mechanics or [])]
    pool = ids if ids is not None else {a for (a,) in db.execute(select(App.id).where(App.store == store, App.is_game.is_(True)))}
    tagged = (_tag_ids(db, tag) & pool) if tag else set()
    items = []
    for f in db.scalars(select(AppMonetization).where(AppMonetization.app_id.in_(pool), AppMonetization.store == "ios")) if store == "ios" and pool else []:
        for it in f.top_iaps or []:
            name = (it.get("name") or "").lower()
            if any(w in name for w in words):
                items.append({"app_id": f.app_id, "name": it.get("name"), "price": it.get("price"), "subscription": bool(it.get("subscription"))})
    item_apps = {a.id: a for a in db.scalars(select(App).where(App.id.in_({i["app_id"] for i in items} | tagged)))} if (items or tagged) else {}
    for i in items:
        a = item_apps.get(i["app_id"])
        i["app"] = {"id": a.id, "name": a.name, "icon_url": a.icon_url} if a else None
    seasons = [_days(e) for e in ev if e.kind == "new_season" and _days(e)]
    return {"system": system, "games_in_scope": len(pool), "games_tagged": len(tagged),
            "tag_label": {"battle-pass": "Battle pass", "daily-rewards": "Daily rewards"}.get(tag, ""),
            "tagged_games": [{"id": a.id, "name": a.name, "icon_url": a.icon_url, "genre": a.primary_genre} for a in (item_apps.get(i) for i in tagged) if a][:60],
            "events": [event_dict(e, apps, now) for e in ev[:200]], "events_total": len(ev), "games_with_events": len({e.app_id for e in ev}),
            "season_days_median": median(seasons) if seasons else None, "iap_items": items[:200],
            "meta": {**_meta(db), "tag_source": "Game IQ rules over the public listing text" if tag else "",
                     "iap_source": "App Store top in-app purchases on the listing (Google Play shows only a price range)"}}


def _rank_series(db: Session, app_id: int, store: str, country: str) -> Dict[dt.date, int]:
    rows = db.execute(select(RankSnapshot.captured_hour, RankSnapshot.rank).where(
        RankSnapshot.app_id == app_id, RankSnapshot.store == store, RankSnapshot.country == country,
        RankSnapshot.category_id == GAME_CATS[store], RankSnapshot.chart == "grossing")).all()
    best: Dict[dt.date, int] = {}
    for h, r in rows:
        d = h.date()
        best[d] = min(best.get(d, 10**6), r)
    return best


@router.get("/correlation")
def correlation(store: str = STORE, country: str = COUNTRY, scope: str = SCOPE, window: int = Query(7, ge=2, le=14),
                user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Top Grossing rank in the `window` days before an event vs its first `window` days (or until it ends). Only events
    with chart days on both sides. A game outside the top 100 on a day has no rank that day; such days are left out."""
    now = utcnow()
    rows, apps, _ = _events(db, user, store, country, scope)
    cache: Dict[int, Dict[dt.date, int]] = {}
    out = []
    for e in rows:
        if not e.start_at or e.start_at > now:
            continue
        ranks = cache.setdefault(e.app_id, _rank_series(db, e.app_id, store, country))
        if not ranks:
            continue
        s = e.start_at.date()
        stop = min((e.end_at or now).date(), s + dt.timedelta(days=window - 1), now.date())
        before = [ranks[d] for d in (s - dt.timedelta(days=i) for i in range(1, window + 1)) if d in ranks]
        during = [ranks[d] for d in (s + dt.timedelta(days=i) for i in range((stop - s).days + 1)) if d in ranks]
        if not before or not during:
            continue
        b, d = sum(before) / len(before), sum(during) / len(during)
        out.append({**event_dict(e, apps, now), "rank_before": round(b, 1), "rank_during": round(d, 1), "rank_change": round(b - d, 1),
                    "days_before": len(before), "days_during": len(during)})
    out.sort(key=lambda x: -x["rank_change"])
    by_kind = defaultdict(list)
    for x in out:
        by_kind[x["kind"]].append(x["rank_change"])
    hist = {}
    for x in out:
        if x["app"]:
            hist.setdefault(x["app"]["id"], None)
    ag = {}
    for h in db.scalars(select(AppgazersHistory).where(AppgazersHistory.app_id.in_(list(hist)))) if hist else []:
        ag.setdefault(h.app_id, []).append((h.day, h.revenue_mid))
    return {"window": window, "events": out[:300], "measured": len(out),
            "improved": sum(1 for x in out if x["rank_change"] > 0), "worsened": sum(1 for x in out if x["rank_change"] < 0),
            "median_change": median([x["rank_change"] for x in out]) if out else None,
            "by_kind": [{"kind": k, "label": lo.KIND_LABELS.get(k, k), "events": len(v), "median_change": median(v),
                         "improved_pct": round(sum(1 for c in v if c > 0) / len(v) * 100, 1)} for k, v in sorted(by_kind.items(), key=lambda kv: -len(kv[1]))],
            "estimate_history": {str(k): [{"day": str(d), "revenue_mid": r} for d, r in sorted(v)] for k, v in ag.items()},
            "meta": {**_meta(db), "rank_source": f"Observed Top Grossing (Games) ranks, {country.upper()} {'Google Play' if store == 'google_play' else 'App Store'}",
                     "note": "A rank change during an event is an association: a holiday, an ad campaign or a competitor's update can move ranks too. "
                             "Positive change = the game moved up the chart."}}


@router.get("/benchmark")
def benchmark(store: str = STORE, country: str = COUNTRY, days: int = Query(90, ge=14, le=365), user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Per game: events started in the window, per month, median duration, kind mix, version updates. Your games, your
    tracked competitors and today's chart games."""
    now = utcnow()
    since = now - dt.timedelta(days=days)
    tracked = {t.app_id: t.kind for t in db.scalars(select(TrackedApp).where(TrackedApp.org_id == user.org_id))}
    chart_ids = _scope_ids(db, user, store, country, "charts") or set()
    ids = {i for i in tracked} | chart_ids
    apps = {a.id: a for a in db.scalars(select(App).where(App.id.in_(ids), App.store == store))} if ids else {}
    evs = defaultdict(list)
    for e in db.scalars(select(LiveOpsEvent).where(LiveOpsEvent.app_id.in_(list(apps)), LiveOpsEvent.start_at >= since)) if apps else []:
        evs[e.app_id].append(e)
    scanned = {s.app_id for s in db.scalars(select(LiveOpsScan).where(LiveOpsScan.app_id.in_(list(apps)), LiveOpsScan.status == "ok"))} if apps else set()
    versions = defaultdict(set)
    for aid, v in db.execute(select(AppSnapshot.app_id, AppSnapshot.version).where(AppSnapshot.app_id.in_(list(apps)), AppSnapshot.captured_on >= since.date(),
                                                                                    AppSnapshot.version != "")) if apps else []:
        versions[aid].add(v)
    first = db.scalar(select(func.min(LiveOpsEvent.first_seen)))
    observed_days = max(1, min(days, (now - first).days + 1)) if first else days
    rows = []
    for aid, a in apps.items():
        es = evs.get(aid, [])
        ds = [d for d in map(_days, es) if d is not None]
        rows.append({"app": {"id": a.id, "name": a.name, "icon_url": a.icon_url, "genre": a.primary_genre}, "group": tracked.get(aid) or "chart",
                     "checked": aid in scanned, "events": len(es), "per_month": round(len(es) / observed_days * 30, 1),
                     "median_days": median(ds) if ds else None, "kinds": dict(Counter(e.kind for e in es)),
                     "live_now": sum(1 for e in es if _status(e, now) == "live"), "versions": len(versions.get(aid, ()))})
    rows.sort(key=lambda r: (r["group"] == "chart", -r["events"]))

    def med(group):
        xs = [r for r in rows if r["group"] == group and r["checked"]]
        return {"games": len(xs), "events_median": median([r["events"] for r in xs]) if xs else None,
                "per_month_median": median([r["per_month"] for r in xs]) if xs else None,
                "versions_median": median([r["versions"] for r in xs]) if xs else None}
    return {"days": days, "observed_days": observed_days, "rows": rows, "groups": {g: med(g) for g in ("own", "competitor", "chart")},
            "meta": {**_meta(db), "note": f"Event counts cover the {observed_days} days events have been collected (per-month is scaled to 30 days). "
                                          "Versions = distinct versions seen in the daily listing snapshots in the window."}}


@router.get("/updates")
def updates(store: str = STORE, country: str = COUNTRY, scope: str = SCOPE, days: int = Query(30, ge=1, le=180),
            user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Version changes seen in the daily listing snapshots, with each update's release notes, plus 'major update' events."""
    now = utcnow()
    ids = _scope_ids(db, user, store, country, scope)
    q = select(AppSnapshot).join(App, App.id == AppSnapshot.app_id).where(App.store == store, AppSnapshot.captured_on >= now.date() - dt.timedelta(days=days + 1),
                                                                          AppSnapshot.version != "")
    if ids is not None:
        if not ids:
            return {"updates": [], "major_events": [], "meta": _meta(db)}
        q = q.where(AppSnapshot.app_id.in_(ids))
    snaps = defaultdict(list)
    for s in db.scalars(q.order_by(AppSnapshot.captured_on)):
        snaps[s.app_id].append(s)
    apps = {a.id: a for a in db.scalars(select(App).where(App.id.in_(list(snaps))))} if snaps else {}
    ups = []
    for aid, ss in snaps.items():
        prev = None
        for s in ss:
            if prev is not None and s.version != prev.version:
                mech, season = lo.tag_text(s.release_notes)
                a = apps[aid]
                ups.append({"app": {"id": a.id, "name": a.name, "icon_url": a.icon_url, "genre": a.primary_genre}, "from_version": prev.version,
                            "to_version": s.version, "seen_on": s.captured_on.isoformat(), "version_date": s.version_date.isoformat() if s.version_date else None,
                            "notes": (s.release_notes or "")[:800], "mechanics": mech, "season": season})
            prev = s
    ups.sort(key=lambda u: u["seen_on"], reverse=True)
    rows, eapps, _ = _events(db, user, store, country, scope, since=now - dt.timedelta(days=days))
    return {"updates": ups[:300], "games_updated": len({u["app"]["id"] for u in ups}),
            "major_events": [event_dict(e, eapps, now) for e in rows if e.kind == "major_update"][:100],
            "meta": {**_meta(db), "update_source": "Daily listing snapshots (version and release notes); observed",
                     "note": "An update appears once two snapshots show different versions, so the first collection day can't show one."}}


# ------------------------------------------------------------------ game deconstruction (analyst write-ups)
SECTIONS = ("summary", "core_loop", "progression", "monetization", "live_ops", "social", "onboarding", "art_audio", "takeaways")


class DeconIn(BaseModel):
    sections: Dict[str, str] = Field(default_factory=dict)


@router.get("/deconstructions")
def deconstructions(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(GameDeconstruction).where(GameDeconstruction.org_id == user.org_id).order_by(GameDeconstruction.updated_at.desc())).all()
    apps = {a.id: a for a in db.scalars(select(App).where(App.id.in_([r.app_id for r in rows])))} if rows else {}
    return {"data": [{"app": {"id": r.app_id, "name": apps[r.app_id].name, "icon_url": apps[r.app_id].icon_url, "store": apps[r.app_id].store},
                      "filled": sum(1 for v in (r.sections or {}).values() if v.strip()), "updated_at": r.updated_at.isoformat() + "Z"}
                     for r in rows if r.app_id in apps], "sections": SECTIONS}


@router.get("/deconstruction/{app_id}")
def deconstruction(app_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = db.get(App, app_id)
    if a is None:
        raise HTTPException(404, "App not found")
    now = utcnow()
    saved = db.scalar(select(GameDeconstruction).where(GameDeconstruction.org_id == user.org_id, GameDeconstruction.app_id == app_id))
    evs = list(db.scalars(select(LiveOpsEvent).where(LiveOpsEvent.app_id == app_id).order_by(LiveOpsEvent.start_at.desc())))
    f = db.get(AppMonetization, app_id)
    ag = db.get(AppgazersEstimate, app_id)
    tags = defaultdict(list)
    for t in db.scalars(select(AppTag).where(AppTag.app_id == app_id)):
        tags[t.scheme].append(t.tag)
    reviews = {r.dimension: r.values for r in db.scalars(select(GameReview).where(GameReview.org_id == user.org_id, GameReview.app_id == app_id))}
    versions = sorted({(s.version, s.captured_on) for s in db.scalars(select(AppSnapshot).where(AppSnapshot.app_id == app_id, AppSnapshot.version != ""))},
                      key=lambda x: x[1])
    distinct = list(dict.fromkeys(v for v, _ in versions))
    return {"app": {"id": a.id, "name": a.name, "icon_url": a.icon_url, "store": a.store, "genre": a.primary_genre, "publisher": a.publisher.name if a.publisher else "",
                    "description": (a.description or "")[:1500], "release_date": a.release_date.isoformat() if a.release_date else None, "rating": a.rating},
            "sections": (saved.sections if saved else {}), "section_keys": SECTIONS,
            "updated_at": saved.updated_at.isoformat() + "Z" if saved else None,
            "facts": {"tags": dict(tags), "reviews": reviews,
                      "monetization": {"contains_ads": f.contains_ads, "has_iap": f.has_iap, "iap_range": f.iap_range, "top_iaps": f.top_iaps,
                                       "has_subscription": f.has_subscription} if f else None,
                      "estimate": {"revenue_display": ag.revenue_display, "downloads_display": ag.downloads_display, "status": ag.status} if ag else None,
                      "events": [event_dict(e, {a.id: a}, now) for e in evs[:30]], "events_total": len(evs),
                      "event_kinds": dict(Counter(e.kind for e in evs)), "mechanics": dict(Counter(m for e in evs for m in e.mechanics or [])),
                      "versions_seen": len(distinct), "latest_versions": distinct[-5:][::-1]},
            "labels": {"mechanics": lo.MECHANIC_LABELS, "kinds": lo.KIND_LABELS}}


@router.put("/deconstruction/{app_id}")
def save_deconstruction(app_id: int, body: DeconIn, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    if db.get(App, app_id) is None:
        raise HTTPException(404, "App not found")
    bad = set(body.sections) - set(SECTIONS)
    if bad:
        raise HTTPException(422, f"Unknown sections: {', '.join(sorted(bad))}")
    if any(len(v) > 8000 for v in body.sections.values()):
        raise HTTPException(422, "Each section can hold up to 8,000 characters.")
    row = db.scalar(select(GameDeconstruction).where(GameDeconstruction.org_id == user.org_id, GameDeconstruction.app_id == app_id))
    if row is None:
        row = GameDeconstruction(org_id=user.org_id, app_id=app_id, sections={})
        db.add(row)
    row.sections = {k: v.strip() for k, v in {**(row.sections or {}), **body.sections}.items() if v.strip()}
    row.updated_by, row.updated_at = user.id, utcnow()
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="deconstruction.save", target=str(app_id), meta={"sections": sorted(body.sections)}))
    db.commit()
    return {"ok": True, "sections": row.sections, "updated_at": row.updated_at.isoformat() + "Z"}
