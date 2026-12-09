"""Trend Finder: new games gaining ground on Google Play, the App Store, Steam and Roblox, scored for momentum and
for how well their idea fits a Google Play free-to-play game, with a Google Play competition check and a team shortlist."""
from __future__ import annotations

import datetime as dt
import logging
from collections import defaultdict
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import trends as tr
from app.db import get_db
from app.models import (App, AppSnapshot, AuditLog, PlatformChartEntry, PlayListing, RankSnapshot, RobloxGame, RobloxSnapshot,
                        SteamGame, TrendCompetitionCheck, TrendShortlist, User, utcnow)
from app.routers.monetization import GAME_CATS
from app.security import current_user, require_role

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/trends", tags=["trend-finder"])

SOURCES = {"google_play_new": "Google Play · New Free (top free in every game genre)", "ios_new": "App Store · New Free (Apple's new free games + every game genre)",
           "google_play": "Google Play · Top Free games", "ios": "App Store · Top Free games",
           "steam": "Steam · top sellers, most played, new releases", "roblox": "Roblox · Up-and-Coming, Top Trending, Top Playing"}
PLAY_GAME_CATS = ["GAME_ACTION", "GAME_ADVENTURE", "GAME_ARCADE", "GAME_BOARD", "GAME_CARD", "GAME_CASINO", "GAME_CASUAL", "GAME_EDUCATIONAL",
                  "GAME_MUSIC", "GAME_PUZZLE", "GAME_RACING", "GAME_ROLE_PLAYING", "GAME_SIMULATION", "GAME_SPORTS", "GAME_STRATEGY",
                  "GAME_TRIVIA", "GAME_WORD"]
# Countries Trend Finder collects mobile charts for. US and PK also come from the daily chart refresh; the rest are collected here.
TREND_COUNTRIES = {"us": "United States", "pk": "Pakistan", "in": "India", "gb": "United Kingdom", "ca": "Canada", "au": "Australia",
                   "de": "Germany", "fr": "France", "br": "Brazil", "mx": "Mexico", "id": "Indonesia", "ph": "Philippines",
                   "tr": "Turkey", "sa": "Saudi Arabia", "ae": "United Arab Emirates", "jp": "Japan", "kr": "South Korea"}
COUNTRY_PATTERN = "^(" + "|".join(TREND_COUNTRIES) + ")$"
NOTE = ("Score = 50% momentum + 20% freshness + 20% scale + 10% player approval, each ranked against the other new games from the "
        "same source. It orders what is rising now; it is not a forecast of the next six months.")


# ---------------------------------------------------------------- collection
def collect_roblox(db: Session, games: Optional[List[dict]] = None) -> dict:
    games = games if games is not None else tr.fetch_roblox()
    today = dt.date.today()
    for g in games:
        row = db.get(RobloxGame, g["universe_id"]) or RobloxGame(universe_id=g["universe_id"], first_seen=utcnow())
        row.root_place_id = g.get("root_place_id")
        for k in ("name", "creator", "genre", "description", "icon_url"):
            if g.get(k):
                setattr(row, k, g[k][:4000] if k == "description" else g[k][:300])
        row.created = g.get("created") or row.created
        row.last_seen = utcnow()
        db.add(row)
        db.flush()
        snap = db.scalar(select(RobloxSnapshot).where(RobloxSnapshot.universe_id == row.universe_id, RobloxSnapshot.captured_on == today))
        if not snap:
            snap = RobloxSnapshot(universe_id=row.universe_id, captured_on=today)
            db.add(snap)
        snap.sorts = g.get("sorts") or {}
        snap.playing, snap.visits, snap.favorites = g.get("playing"), g.get("visits"), g.get("favorites")
        snap.up_votes, snap.down_votes = g.get("up_votes"), g.get("down_votes")
    db.commit()
    return {"roblox_games": len(games)}


def collect_steam_new(db: Session, enrich_limit: int = 40) -> dict:
    """Steam's own 'new releases' and 'top sellers' front-page lists, saved as chart rows and enriched with details."""
    from collectors.steam import SteamProvider
    from app.routers.pc_console import _enrich_steam
    data = SteamProvider(per_second=1.0).get_json("https://store.steampowered.com/api/featuredcategories", {"cc": "us", "l": "english"}) or {}
    today = dt.date.today()
    items = [it for it in (data.get("new_releases") or {}).get("items") or [] if it.get("id")]
    db.query(PlatformChartEntry).filter_by(store="steam", chart="new_releases", captured_on=today).delete()
    for i, it in enumerate(items, 1):
        db.add(PlatformChartEntry(store="steam", chart="new_releases", captured_on=today, rank=i, product_id=str(it["id"]),
                                  name=(it.get("name") or "")[:300], extra={}))
    db.commit()
    return {"steam_new_releases": len(items), "steam_enriched": _enrich_steam(db, [int(it["id"]) for it in items], enrich_limit)}


def collect_new_free(db: Session, countries=tuple(TREND_COUNTRIES), max_age: int = 365) -> dict:
    """Google Play: Top Free for every game genre (Google retired its 'Top New Free' chart, so new games are found by release date).
    App Store: Apple's 'New Free Applications' feed (games kept) — sub-genre Top Free lists are already collected daily.
    Then the public install counter for every recently released Play game on those lists (50 games per request)."""
    from app import store_details as sd
    from app.ingest import STORE as IOS, upsert_app_from_chart
    from app.play_ingest import apply_brief, backfill_play_basics, collect_play
    from collectors.apple import AppleChartsProvider
    out: dict = {}
    job = collect_play(db, countries=countries, categories=PLAY_GAME_CATS, charts=("free",), limit=100, enrich_limit=0)
    out["play_genre_lists"] = job.records_written
    # Countries outside the daily chart refresh also need the overall game Top Free lists (Play and Apple)
    from app.config import get_settings
    from app.ingest import collect_charts
    from app.reference import GAME_SUBGENRES
    extra = [c for c in countries if c not in get_settings().collect_countries]
    if extra:
        out["play_top_free_extra"] = collect_play(db, countries=extra, categories=("GAME",), charts=("free",), limit=100, enrich_limit=0).records_written
        out["ios_lists_extra"] = collect_charts(db, countries=extra, genres=["6014"] + list(GAME_SUBGENRES), charts=("free",), trigger="trend_finder").records_written
    out["play_basics"] = backfill_play_basics(db, limit=3000).get("filled")
    hour = utcnow().replace(minute=0, second=0, microsecond=0)
    ap, ios_rows = AppleChartsProvider(per_second=0.5), 0
    for cc in countries:
        entries = [e for e in ap.fetch_chart(cc, "free_new_all") if e.get("external_id") and (e.get("genre_id") == "6014" or str(e.get("genre_id") or "").startswith("70"))]
        db.query(RankSnapshot).filter_by(captured_hour=hour, store=IOS, country=cc, category_id="6014", chart="new_free").delete()
        for rank, e in enumerate(entries, 1):
            a = upsert_app_from_chart(db, e, chart_genre="6014")
            db.add(RankSnapshot(captured_hour=hour, store=IOS, country=cc, category_id="6014", chart="new_free", rank=rank, app_id=a.id,
                                price=e.get("price"), source_key="apple_itunes_rss"))
        db.commit()
        ios_rows += len(entries)
    out["ios_new_free"] = ios_rows
    # Daily install counters for new Play games on the genre lists
    cutoff = dt.date.today() - dt.timedelta(days=max_age)
    since = utcnow() - dt.timedelta(days=2)
    rows = db.execute(select(App, RankSnapshot.country).join(RankSnapshot, RankSnapshot.app_id == App.id).where(
        RankSnapshot.store == "google_play", RankSnapshot.category_id.in_(PLAY_GAME_CATS), RankSnapshot.captured_hour >= since,
        App.release_date >= cutoff).distinct()).all()
    by_cc: Dict[str, Dict[str, App]] = defaultdict(dict)
    for a, cc in rows:
        by_cc[cc][a.external_id] = a
    counted = 0
    for cc, apps in by_cc.items():
        ids = list(apps)
        for i in range(0, len(ids), 50):
            briefs = sd.play_briefs(ids[i:i + 50], cc)
            for ext, b in briefs.items():
                if ext in apps:
                    apply_brief(db, apps[ext], b, cc)
                    counted += 1
            db.commit()
    out["play_new_counters"] = counted
    return out


def collect(db: Session) -> dict:
    out, errors = {}, []
    for name, fn in (("roblox", lambda: collect_roblox(db)), ("steam", lambda: collect_steam_new(db)), ("new_free", lambda: collect_new_free(db))):
        try:
            out.update(fn())
        except Exception as exc:
            db.rollback()
            errors.append(f"{name}: {exc}")
    return {**out, "errors": errors}


@router.post("/collect")
def collect_now(user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    r = collect(db)
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="trends.collect", target=str(r.get("roblox_games", 0))))
    db.commit()
    return r


# ---------------------------------------------------------------- candidates per source
def _hour_near(db: Session, store: str, country: str, chart: str, when: dt.datetime) -> Optional[dt.datetime]:
    base = [RankSnapshot.store == store, RankSnapshot.country == country, RankSnapshot.category_id == GAME_CATS[store], RankSnapshot.chart == chart]
    h = db.scalar(select(func.max(RankSnapshot.captured_hour)).where(*base, RankSnapshot.captured_hour <= when))
    return h or db.scalar(select(func.min(RankSnapshot.captured_hour)).where(*base))


def _ranks(db: Session, store: str, country: str, chart: str, hour) -> Dict[int, int]:
    if not hour:
        return {}
    return dict(db.execute(select(RankSnapshot.app_id, RankSnapshot.rank).where(
        RankSnapshot.store == store, RankSnapshot.country == country, RankSnapshot.category_id == GAME_CATS[store],
        RankSnapshot.chart == chart, RankSnapshot.captured_hour == hour)).all())


def _lists(store: str, pool: str) -> List[tuple]:
    if pool == "top":
        return [(GAME_CATS[store], "free")]
    if store == "google_play":
        return [("GAME", "free")] + [(c, "free") for c in PLAY_GAME_CATS]
    from app.reference import GAME_SUBGENRES
    return [("6014", "new_free"), ("6014", "free")] + [(g, "free") for g in GAME_SUBGENRES]


def _list_hour(db: Session, store: str, country: str, cat: str, chart: str, when: dt.datetime, first_ok: bool = True):
    base = [RankSnapshot.store == store, RankSnapshot.country == country, RankSnapshot.category_id == cat, RankSnapshot.chart == chart]
    h = db.scalar(select(func.max(RankSnapshot.captured_hour)).where(*base, RankSnapshot.captured_hour <= when))
    return h or (db.scalar(select(func.min(RankSnapshot.captured_hour)).where(*base)) if first_ok else None)


def _list_ranks(db: Session, store: str, country: str, cat: str, chart: str, hour) -> Dict[int, int]:
    if not hour:
        return {}
    return dict(db.execute(select(RankSnapshot.app_id, RankSnapshot.rank).where(
        RankSnapshot.store == store, RankSnapshot.country == country, RankSnapshot.category_id == cat,
        RankSnapshot.chart == chart, RankSnapshot.captured_hour == hour)).all())


def install_trend(series: List[tuple], installs_now: Optional[int], age: Optional[int]) -> dict:
    """Downloads per day from the public install counter: the recent pace (last ≤3 days observed) against the average since launch."""
    out = {"recent_per_day": None, "launch_avg_per_day": None, "ratio": None}
    series = sorted(series)
    if len(series) >= 2:
        last_day = series[-1][0]
        window = [x for x in series if (last_day - x[0]).days <= 3]
        if len(window) < 2:
            window = series[-2:]
        days = (window[-1][0] - window[0][0]).days
        if days > 0:
            out["recent_per_day"] = (window[-1][1] - window[0][1]) / days
    total = installs_now or (series[-1][1] if series else None)
    if total and age:
        out["launch_avg_per_day"] = total / max(1, age)
    if out["recent_per_day"] is not None and out["launch_avg_per_day"]:
        out["ratio"] = round(out["recent_per_day"] / out["launch_avg_per_day"], 2)
    return out


def trend_status(rank_gain: Optional[int], new_entry: bool, ratio: Optional[float] = None, basis: str = "") -> dict:
    """rising / stable / slowing / new (not enough history). Download pace beats rank when we have both."""
    if ratio is not None:
        if ratio >= 1.0:
            return {"status": "rising", "why": f"downloads now {ratio:.1f}× the daily average since launch"}
        if ratio >= 0.6:
            return {"status": "stable", "why": f"downloads at {ratio:.1f}× the launch average: steady, not accelerating"}
        return {"status": "slowing", "why": f"downloads fell to {ratio:.1f}× the launch average"}
    if new_entry:
        return {"status": "rising", "why": f"entered the list this week{basis}"}
    if rank_gain is not None:
        if rank_gain >= 3:
            return {"status": "rising", "why": f"climbed {rank_gain} places in 7 days{basis}"}
        if rank_gain > -3:
            return {"status": "stable", "why": f"about the same place as 7 days ago{basis}"}
        return {"status": "slowing", "why": f"dropped {-rank_gain} places in 7 days{basis}"}
    return {"status": "new", "why": "first days of history: trend shows after a few daily captures"}


def mobile_candidates(db: Session, store: str, country: str, max_age: int, pool: str = "top") -> dict:
    lists = _lists(store, pool)
    now = utcnow()
    best: Dict[int, dict] = {}
    as_of, compared = None, None
    for cat, chart in lists:
        h = _list_hour(db, store, country, cat, chart, now)
        if not h:
            continue
        as_of = max(as_of, h) if as_of else h
        if h < now - dt.timedelta(days=3):
            continue   # a list we stopped collecting is not 'now'
        th = _list_hour(db, store, country, cat, chart, h - dt.timedelta(days=7))
        r_now = _list_ranks(db, store, country, cat, chart, h)
        r_then = _list_ranks(db, store, country, cat, chart, th) if th and th < h - dt.timedelta(hours=20) else {}
        if r_then:
            compared = min(compared, th) if compared else th
        for aid, rank in r_now.items():
            then = r_then.get(aid)
            # A game new to the list gets half credit: it may be a one-day blip with no other evidence yet.
            gain = (then - rank) if then else ((101 - rank) // 2 if r_then else None)
            cur = best.get(aid)
            if not cur or rank < cur["rank"]:
                best[aid] = {"rank": rank, "list": (cat, chart), "rank_then": then, "gain": gain, "new_entry": bool(r_then) and then is None}
    if not best:
        return {"candidates": [], "as_of": None, "compared_to": None}
    gross = _ranks(db, store, country, "grossing", _hour_near(db, store, country, "grossing", now))
    cutoff = dt.date.today() - dt.timedelta(days=max_age)
    keep = [a for a in db.scalars(select(App).where(App.id.in_(list(best)))) if a.is_game and a.release_date and a.release_date >= cutoff
            and not a.price]
    since = dt.date.today() - dt.timedelta(days=10)
    inst: Dict[int, list] = defaultdict(list)
    if store == "google_play" and keep:
        for aid, day, mx in db.execute(select(AppSnapshot.app_id, AppSnapshot.captured_on, func.max(AppSnapshot.max_installs)).where(
                AppSnapshot.app_id.in_([a.id for a in keep]), AppSnapshot.captured_on >= since, AppSnapshot.max_installs.isnot(None))
                .group_by(AppSnapshot.app_id, AppSnapshot.captured_on)):
            inst[aid].append((day, mx))
    listing = {p.app_id: p for p in db.scalars(select(PlayListing).where(PlayListing.app_id.in_([a.id for a in keep])))} if store == "google_play" else {}
    on_play = set()
    if store == "ios" and keep:
        names = {a.name.lower() for a in keep}
        on_play = {n.lower() for n in db.scalars(select(App.name).where(App.store == "google_play", func.lower(App.name).in_(names)))}
    from app.reference import APPLE_GENRES
    genre_names = {g[0]: g[1] for g in APPLE_GENRES}
    cands = []
    for a in keep:
        b = best[a.id]
        cat, chart = b["list"]
        list_label = ("New Free" if chart == "new_free" else "Top Free") + (
            "" if cat in ("GAME", "6014") else " · " + (genre_names.get(cat) or cat.replace("GAME_", "").replace("_", " ").title()))
        age = tr.days_since(a.release_date)
        pl = listing.get(a.id)
        installs = (pl.max_installs or pl.min_installs) if pl else None
        it = install_trend(inst.get(a.id, []), installs, age) if store == "google_play" else {"recent_per_day": None, "launch_avg_per_day": None, "ratio": None}
        ratings_per_day = (a.rating_count or 0) / max(1, age) if a.rating_count and age is not None else None
        g = gross.get(a.id)
        st = trend_status(b["gain"], b["new_entry"], it["ratio"], f" on {list_label}")
        pace = it["recent_per_day"] if it["recent_per_day"] is not None else it["launch_avg_per_day"]
        cands.append({
            "source": store if pool == "top" else store + "_new", "key": str(a.id), "name": a.name, "icon_url": a.icon_url, "url": a.store_url,
            "link": f"/apps/{a.id}", "developer": a.publisher.name if a.publisher else "", "genre": a.primary_genre, "release_date": str(a.release_date),
            "age_days": age, "description": (a.description or "")[:600], "trend": st,
            "signals": {"list": list_label, "list_rank": b["rank"], "list_rank_7d_ago": b["rank_then"], "rank_gain_7d": b["gain"], "new_entry": b["new_entry"],
                        "free_rank": b["rank"] if (cat, chart) == (GAME_CATS[store], "free") else None,
                        "grossing_rank": g, "installs": installs,
                        "installs_per_day": round(it["recent_per_day"]) if it["recent_per_day"] is not None else None,
                        "installs_per_day_launch_avg": round(it["launch_avg_per_day"]) if it["launch_avg_per_day"] else None,
                        "ratings_per_day": round(ratings_per_day, 1) if ratings_per_day else None,
                        "rating": a.rating, "rating_count": a.rating_count,
                        "on_google_play": (a.name.lower() in on_play) if store == "ios" else None},
            "_m": [b["gain"], pace, (it["ratio"] or 0) * 100 if it["ratio"] is not None else None, ratings_per_day if store == "ios" else None],
            "raw": {"freshness": -age if age is not None else None, "scale": (101 - b["rank"]) + ((101 - g) / 2 if g else 0) + (min(installs, 10**8) / 10**6 if installs else 0),
                    "approval": a.rating if (a.rating_count or 0) >= 50 else None},
            "fit": tr.play_fit(a.name, a.description or "", [a.primary_genre] + list(a.genres or [])),
        })
    return {"candidates": cands, "as_of": as_of.isoformat() if as_of else None, "compared_to": compared.isoformat() if compared else None}


def steam_candidates(db: Session, max_age: int) -> dict:
    latest: Dict[str, dt.date] = {}
    for c in ("most_played", "top_sellers", "new_releases"):
        d = db.scalar(select(func.max(PlatformChartEntry.captured_on)).where(PlatformChartEntry.store == "steam", PlatformChartEntry.chart == c))
        if d:
            latest[c] = d
    if not latest:
        return {"candidates": [], "as_of": None, "compared_to": "Steam's own last-week rank"}
    on: Dict[int, dict] = defaultdict(dict)
    for c, d in latest.items():
        for e in db.scalars(select(PlatformChartEntry).where(PlatformChartEntry.store == "steam", PlatformChartEntry.chart == c, PlatformChartEntry.captured_on == d)):
            on[int(e.product_id)][c] = e
    cutoff = dt.date.today() - dt.timedelta(days=max_age)
    cands = []
    for g in db.scalars(select(SteamGame).where(SteamGame.appid.in_(list(on)))):
        rel = tr.parse_steam_date(g.release_date)
        if g.app_type not in ("game", "") or g.coming_soon or not rel or rel < cutoff:
            continue
        es = on[g.appid]
        ts, mp = es.get("top_sellers"), es.get("most_played")
        gains = [e.extra.get("last_week_rank") - e.rank for e in (ts, mp) if e and e.extra.get("last_week_rank")]
        new_entry = any(e and e.extra.get("last_week_rank") in (None, 0) for e in (ts, mp) if e)
        gain = max(gains) if gains else ((101 - min(e.rank for e in (ts, mp) if e)) // 2 if new_entry else None)
        age = tr.days_since(rel)
        reviews = g.review_total if g.review_total is not None else g.review_positive
        peak = mp.extra.get("peak_in_game") if mp else None
        players = peak or g.current_players
        cands.append({
            "trend": trend_status(gain, new_entry and not gains, None, " vs Steam's last-week rank"),
            "source": "steam", "key": str(g.appid), "name": g.name, "icon_url": g.header_image, "url": f"https://store.steampowered.com/app/{g.appid}/",
            "link": None, "developer": ", ".join(g.developers or [])[:120], "genre": ", ".join((g.genres or [])[:3]), "release_date": str(rel),
            "age_days": age, "description": g.short_description[:600],
            "signals": {"top_sellers_rank": ts.rank if ts else None, "most_played_rank": mp.rank if mp else None,
                        "new_releases_rank": es["new_releases"].rank if es.get("new_releases") else None, "rank_gain_7d": gain,
                        "peak_players": peak, "current_players": g.current_players, "reviews": reviews,
                        "reviews_per_day": round(reviews / max(1, age), 1) if reviews and age is not None else None,
                        "price": g.price_final, "is_free": g.is_free},
            "_m": [gain, reviews / max(1, age) if reviews and age is not None else None],
            "raw": {"freshness": -age, "scale": players, "approval": None},
            "fit": tr.play_fit(g.name, g.short_description, list(g.genres or []), None if g.is_free else g.price_final),
        })
    return {"candidates": cands, "as_of": str(max(latest.values())), "compared_to": "Steam's own last-week rank"}


def roblox_candidates(db: Session, max_age: int) -> dict:
    day = db.scalar(select(func.max(RobloxSnapshot.captured_on)))
    if not day:
        return {"candidates": [], "as_of": None, "compared_to": None}
    snaps = list(db.scalars(select(RobloxSnapshot).where(RobloxSnapshot.captured_on == day)))
    ids = [s.universe_id for s in snaps]
    games = {g.universe_id: g for g in db.scalars(select(RobloxGame).where(RobloxGame.universe_id.in_(ids)))}
    week = day - dt.timedelta(days=7)
    prev = {}
    for s in db.scalars(select(RobloxSnapshot).where(RobloxSnapshot.universe_id.in_(ids), RobloxSnapshot.captured_on >= week,
                                                     RobloxSnapshot.captured_on < day).order_by(RobloxSnapshot.captured_on)):
        prev.setdefault(s.universe_id, s)   # earliest in the window
    cutoff = dt.datetime.utcnow() - dt.timedelta(days=max_age)
    cands = []
    for s in snaps:
        g = games.get(s.universe_id)
        if not g or not g.created or g.created < cutoff:
            continue
        age = tr.days_since(g.created)
        p = prev.get(s.universe_id)
        vpd_recent = (s.visits - p.visits) / max(1, (day - p.captured_on).days) if p and s.visits and p.visits else None
        vpd_life = s.visits / max(1, age) if s.visits else None
        votes = (s.up_votes or 0) + (s.down_votes or 0)
        uac = s.sorts.get("up-and-coming")
        if vpd_recent is not None and vpd_life:
            ratio = vpd_recent / vpd_life
            rst = ({"status": "rising", "why": f"visits now {ratio:.1f}× the daily average since launch"} if ratio >= 1 else
                   {"status": "stable", "why": f"visits at {ratio:.1f}× the launch average"} if ratio >= 0.6 else
                   {"status": "slowing", "why": f"visits fell to {ratio:.1f}× the launch average"})
        elif uac:
            rst = {"status": "rising", "why": f"on Roblox's Up-and-Coming list (#{uac})"}
        else:
            rst = {"status": "new", "why": "first days of history: visit trend shows after a few daily captures"}
        cands.append({
            "trend": rst,
            "source": "roblox", "key": str(g.universe_id), "name": g.name, "icon_url": g.icon_url,
            "url": f"https://www.roblox.com/games/{g.root_place_id}" if g.root_place_id else "", "link": None,
            "developer": g.creator, "genre": g.genre, "release_date": str(g.created.date()), "age_days": age, "description": g.description[:600],
            "signals": {"playing": s.playing, "visits": s.visits, "visits_per_day": round(vpd_recent or vpd_life) if (vpd_recent or vpd_life) else None,
                        "visits_per_day_basis": "last 7 days" if vpd_recent else "since launch", "like_ratio": round(100 * (s.up_votes or 0) / votes, 1) if votes else None,
                        "favorites": s.favorites, "sorts": s.sorts},
            "_m": [vpd_recent or vpd_life, (101 - uac) if uac else None],
            "raw": {"freshness": -age, "scale": s.playing, "approval": (s.up_votes or 0) / votes if votes >= 100 else None},
            "fit": tr.play_fit(g.name, g.description, [g.genre]),
        })
    return {"candidates": cands, "as_of": str(day), "compared_to": str(min((p.captured_on for p in prev.values()), default=day)) if prev else None}


def _finish(cands: List[dict]) -> List[dict]:
    """Momentum = average of the source's momentum signals, each ranked 0–100; then the weighted score."""
    if cands:
        n = max(len(c["_m"]) for c in cands)
        cols = [tr.percentiles([c["_m"][i] if i < len(c["_m"]) else None for c in cands]) for i in range(n)]
        for j, c in enumerate(cands):
            vals = [col[j] for col in cols if col[j] is not None]
            c["raw"]["momentum"] = sum(vals) / len(vals) if vals else None
            del c["_m"]
    return tr.score(cands)


def build(db: Session, source: str, country: str, max_age: int, free_only: bool = True, show: str = "rising") -> dict:
    if source in ("google_play", "ios"):
        r = mobile_candidates(db, source, country, max_age)
    elif source in ("google_play_new", "ios_new"):
        r = mobile_candidates(db, source[:-4], country, max_age, pool="new")
    elif source == "steam":
        r = steam_candidates(db, max_age)
    else:
        r = roblox_candidates(db, max_age)
    if free_only and source == "steam":
        r["candidates"] = [c for c in r["candidates"] if c["signals"].get("is_free")]
    r["counts"] = {k: sum(1 for c in r["candidates"] if c["trend"]["status"] == k) for k in ("rising", "new", "stable", "slowing")}
    if show == "rising":
        r["candidates"] = [c for c in r["candidates"] if c["trend"]["status"] in ("rising", "new")]
    r["candidates"] = _finish(r["candidates"])
    # Rising games first, 'new' (no history yet) after them, within the score order
    r["candidates"].sort(key=lambda c: (c["trend"]["status"] != "rising", -(c["score"] or 0)))
    return r


def _attach(db: Session, user: User, rows: List[dict], country: str) -> None:
    sl = {(s.source, s.item_key) for s in db.scalars(select(TrendShortlist).where(TrendShortlist.org_id == user.org_id))}
    kws = {}
    for r in rows:
        r["keyword"] = tr.keyword_for(r["name"], r["fit"])
        kws[r["keyword"]] = None
    checks = {c.keyword: c for c in db.scalars(select(TrendCompetitionCheck).where(TrendCompetitionCheck.keyword.in_(list(kws)),
                                                                               TrendCompetitionCheck.country == country))}
    for r in rows:
        c = checks.get(r["keyword"])
        r["competition"] = {**c.results, "checked_at": c.checked_at.isoformat()} if c else None
        r["shortlisted"] = (r["source"], r["key"]) in sl
        fit = r["fit"]["fit"]
        r["bet"] = round(r["score"] * fit / 3) if r["score"] is not None and fit else None


@router.get("/finder")
def finder(source: str = "all", country: str = Query("us", pattern=COUNTRY_PATTERN), max_age: int = Query(180, ge=14, le=1095),
           limit: int = Query(50, ge=3, le=200), free_only: bool = True, show: str = Query("rising", pattern="^(rising|all)$"),
           user: User = Depends(current_user), db: Session = Depends(get_db)):
    srcs = list(SOURCES) if source == "all" else [source]
    if any(s not in SOURCES for s in srcs):
        raise HTTPException(422, "Unknown source")
    out, best = {}, []
    for s in srcs:
        r = build(db, s, country, max_age, free_only, show)
        top = r["candidates"][:limit]
        _attach(db, user, top, country)
        out[s] = {"label": SOURCES[s], "as_of": r["as_of"], "compared_to": r["compared_to"], "candidates_total": len(r["candidates"]),
                  "counts": r["counts"], "rows": top}
        best += top
    seen, uniq = set(), []
    for b in sorted([b for b in best if b["bet"] is not None], key=lambda b: (b["trend"]["status"] != "rising", -b["bet"])):
        k = (b["source"].replace("_new", ""), b["key"])
        if k not in seen:   # the same game can be on Top Free and New Free
            seen.add(k)
            uniq.append(b)
    best = uniq[:limit]
    return {"sources": out, "best_bets": best, "country": country, "countries": TREND_COUNTRIES, "max_age": max_age, "free_only": free_only, "show": show,
            "method": {"weights": tr.WEIGHTS, "note": NOTE,
                       "momentum": {"google_play_new": "downloads per day from the public install counter (recent pace and its ratio to the launch average) + places climbed on its genre list",
                                    "ios_new": "places climbed on Apple's New Free or genre Top Free lists + ratings per day since launch (Apple publishes no downloads)",
                                    "google_play": "places climbed on Top Free in 7 days + downloads per day from the install counter",
                                    "ios": "places climbed on Top Free in 7 days + ratings per day", "steam": "places climbed vs Steam's last-week rank + reviews per day since release",
                                    "roblox": "visits per day (last 7 days, or since launch) + place on Up-and-Coming"},
                       "status": "Rising = downloads (or visits) now at or above the daily average since launch, or climbing 3+ places in a week. "
                                 "Stable = steady but not accelerating. Slowing = falling behind its launch pace. Only rising (and new, still-unmeasured) games are shown unless you choose all.",
                       "freshness": "younger games score higher", "scale": {"google_play": "Top Free rank (+ Top Grossing rank)", "ios": "Top Free rank (+ Top Grossing rank)",
                                                                             "google_play_new": "best rank on a genre list + total installs", "ios_new": "best rank on New Free / genre lists",
                                                                             "steam": "peak or current players", "roblox": "players right now"},
                       "approval": "store rating (50+ ratings), Roblox like ratio (100+ votes); Steam has none we can read",
                       "fit": "Rules over the game's name, genres and description: idle, merge, obby, puzzle, runner and similar ideas fit a free Google Play game best; "
                              "open-world, MMO and hardcore ideas fit worst.",
                       "bet": "Best bets = score × fit (High 3/3, Medium 2/3, Low 1/3)."},
            "ip_note": "Build on the mechanic and the player need, not the name, characters, art, music or levels of the original game."}


# ---------------------------------------------------------------- Google Play competition check
class CompetitionIn(BaseModel):
    keyword: str = Field(min_length=2, max_length=80)
    country: str = Field(default="us", pattern=COUNTRY_PATTERN)


def summarize_competition(apps: List[App], listings: Dict[int, PlayListing]) -> dict:
    games = [a for a in apps if a.is_game] or apps
    rows = []
    for a in games[:15]:
        p = listings.get(a.id)
        inst = (p.max_installs or p.min_installs) if p else None
        rows.append({"name": a.name, "id": a.id, "icon_url": a.icon_url, "installs": inst, "rating": a.rating,
                     "release_date": str(a.release_date) if a.release_date else None})
    big = sum(1 for r in rows if (r["installs"] or 0) >= 1_000_000)
    recent = sum(1 for r in rows if r["release_date"] and r["release_date"] >= str(dt.date.today() - dt.timedelta(days=180)))
    level = "Crowded" if big >= 6 else ("Contested" if big >= 3 else "Open")
    return {"results": len(rows), "with_1m_installs": big, "launched_last_6_months": recent, "level": level,
            "top": sorted(rows, key=lambda r: -(r["installs"] or 0))[:5]}


@router.post("/competition")
def competition(body: CompetitionIn, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    kw = body.keyword.strip().lower()
    c = db.scalar(select(TrendCompetitionCheck).where(TrendCompetitionCheck.keyword == kw, TrendCompetitionCheck.country == body.country))
    if c and c.checked_at > utcnow() - dt.timedelta(days=7):
        return {**c.results, "checked_at": c.checked_at.isoformat(), "cached": True}
    from app.play_ingest import search_play
    try:
        apps = search_play(db, kw, body.country)
    except Exception as exc:
        raise HTTPException(502, f"Google Play search failed: {exc}")
    listings = {p.app_id: p for p in db.scalars(select(PlayListing).where(PlayListing.app_id.in_([a.id for a in apps])))}
    res = {"keyword": kw, **summarize_competition(apps, listings)}
    c = c or TrendCompetitionCheck(keyword=kw, country=body.country)
    c.results, c.checked_at = res, utcnow()
    db.add(c)
    db.commit()
    return {**res, "checked_at": c.checked_at.isoformat(), "cached": False}


# ---------------------------------------------------------------- shortlist
class ShortlistIn(BaseModel):
    source: str = Field(pattern="^(google_play|ios|google_play_new|ios_new|steam|roblox)$")
    key: str = Field(min_length=1, max_length=60)
    name: str = Field(min_length=1, max_length=300)
    note: str = Field(default="", max_length=4000)
    snapshot: dict = Field(default_factory=dict)


@router.get("/shortlist")
def shortlist(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(TrendShortlist).where(TrendShortlist.org_id == user.org_id).order_by(TrendShortlist.added_at.desc()))
    return {"data": [{"id": r.id, "source": r.source, "key": r.item_key, "name": r.name, "note": r.note, "snapshot": r.snapshot,
                      "added_at": r.added_at.isoformat()} for r in rows]}


@router.post("/shortlist")
def shortlist_add(body: ShortlistIn, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    r = db.scalar(select(TrendShortlist).where(TrendShortlist.org_id == user.org_id, TrendShortlist.source == body.source,
                                               TrendShortlist.item_key == body.key))
    if not r:
        r = TrendShortlist(org_id=user.org_id, source=body.source, item_key=body.key, added_by=user.id)
        db.add(r)
    r.name, r.note = body.name, body.note
    snap = {k: body.snapshot.get(k) for k in ("score", "bet", "fit", "signals", "genre", "url", "icon_url", "keyword", "release_date") if k in body.snapshot}
    r.snapshot = snap or r.snapshot or {}
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="trends.shortlist", target=f"{body.source}:{body.key}"))
    db.commit()
    return {"id": r.id}


@router.delete("/shortlist/{item_id}")
def shortlist_remove(item_id: int, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    r = db.get(TrendShortlist, item_id)
    if not r or r.org_id != user.org_id:
        raise HTTPException(404, "Not found")
    db.delete(r)
    db.commit()
    return {"ok": True}
