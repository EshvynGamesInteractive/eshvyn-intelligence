"""Pakistani game publishers and developers.

Where a studio's country comes from, strongest first:
  1. your team's review (publisher_country_reviews), which overrides everything for your organization;
  2. Google Play's EU trader (DSA) legal address shown on the app page;
  3. a Google Ads verified-advertiser location, or a same-name Google Play developer match.
Apple's public API publishes no developer country, so App Store-only studios appear only after a review or a match.
Candidates = studios with no country yet whose games chart in Pakistan or who show Pakistani signals (.pk website,
'(SMC-Private) Limited' style names, Pakistani city names). Signals only suggest; nothing is marked Pakistani without
store evidence or a review.
"""
from __future__ import annotations

import datetime as dt
import re
import statistics
from collections import Counter, defaultdict
from typing import Callable, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import (App, AuditLog, PlayListing, Publisher, PublisherCountryReview, RankSnapshot, SdkScan, User, utcnow)
from app.security import current_user, require_role

router = APIRouter(prefix="/api/pakistan", tags=["pakistan-studios"])

SOURCE_LABEL = {
    "google_play_legal_address": "Google Play trader address (EU DSA)",
    "google_play_address": "Google Play developer address",
    "google_ads_verified_advertiser": "Google Ads verified advertiser location",
    "matched_google_play_developer_name": "Same-name Google Play developer",
    "team_review": "Verified by your team",
}
PK_CITIES = ("karachi", "lahore", "islamabad", "rawalpindi", "faisalabad", "multan", "peshawar", "quetta", "sialkot",
             "gujranwala", "hyderabad sindh", "abbottabad", "bahawalpur", "sargodha")
GAME_CATS = {"google_play": "GAME", "ios": "6014"}


def _reviews(db: Session, org_id: int) -> Dict[int, PublisherCountryReview]:
    return {r.publisher_id: r for r in db.scalars(select(PublisherCountryReview).where(PublisherCountryReview.org_id == org_id))}


def pk_publishers(db: Session, org_id: int) -> Dict[int, dict]:
    """Publisher id -> evidence, for every studio this organization should treat as Pakistani."""
    reviews = _reviews(db, org_id)
    out = {}
    for p in db.scalars(select(Publisher).where(Publisher.country == "PK")):
        r = reviews.get(p.id)
        if r and r.country != "PK":
            continue  # your team says it is not Pakistani
        out[p.id] = {"source": "team_review" if r else p.country_source, "review": r}
    for pid, r in reviews.items():
        if r.country == "PK" and pid not in out:
            out[pid] = {"source": "team_review", "review": r}
    return out


def _latest_pk_chart_ranks(db: Session, country: str = "pk") -> Dict[int, int]:
    """Best rank of each game in the latest Top Free / Grossing / Paid game charts of both stores."""
    best: Dict[int, int] = {}
    for store, cat in GAME_CATS.items():
        for chart in ("free", "grossing", "paid"):
            hour = db.scalar(select(func.max(RankSnapshot.captured_hour)).where(
                RankSnapshot.store == store, RankSnapshot.country == country, RankSnapshot.category_id == cat, RankSnapshot.chart == chart))
            if not hour:
                continue
            for aid, rank in db.execute(select(RankSnapshot.app_id, RankSnapshot.rank).where(
                    RankSnapshot.store == store, RankSnapshot.country == country, RankSnapshot.category_id == cat,
                    RankSnapshot.chart == chart, RankSnapshot.captured_hour == hour)):
                best[aid] = min(rank, best.get(aid, 10**6))
    return best


def _review_out(r: Optional[PublisherCountryReview]) -> Optional[dict]:
    return {"country": r.country, "note": r.note, "evidence_url": r.evidence_url, "reviewed_at": r.reviewed_at.isoformat() + "Z"} if r else None


def _studio_rows(db: Session, org_id: int, ids: Dict[int, dict]) -> List[dict]:
    if not ids:
        return []
    pubs = {p.id: p for p in db.scalars(select(Publisher).where(Publisher.id.in_(list(ids))))}
    apps = db.scalars(select(App).where(App.publisher_id.in_(list(ids)))).all()
    installs = {l.app_id: l.min_installs for l in db.scalars(select(PlayListing).where(PlayListing.app_id.in_([a.id for a in apps])))} if apps else {}
    pk_now, us_now = _latest_pk_chart_ranks(db, "pk"), _latest_pk_chart_ranks(db, "us")
    ever_pk = dict(db.execute(select(RankSnapshot.app_id, func.min(RankSnapshot.rank)).where(
        RankSnapshot.country == "pk", RankSnapshot.app_id.in_([a.id for a in apps])).group_by(RankSnapshot.app_id)).all()) if apps else {}
    engines = defaultdict(Counter)
    for s in db.scalars(select(SdkScan).where(SdkScan.org_id == org_id, SdkScan.app_id.in_([a.id for a in apps]))) if apps else []:
        engines[s.app_id][s.engine] += 1
    by_pub = defaultdict(list)
    for a in apps:
        by_pub[a.publisher_id].append(a)
    today = dt.date.today()
    rows = []
    for pid, info in ids.items():
        p = pubs.get(pid)
        if not p:
            continue
        portfolio = by_pub.get(pid, [])
        games = [a for a in portfolio if a.is_game]
        rel = sorted(a.release_date for a in portfolio if a.release_date)
        gaps = [(b - a).days for a, b in zip(rel, rel[1:])]
        rated = [a for a in games if a.rating is not None and a.rating_count]
        eng = Counter()
        for a in portfolio:
            eng.update(engines.get(a.id, {}))
        top = sorted(games, key=lambda a: -(a.rating_count or 0))[:5]
        rows.append({
            "publisher_id": pid, "name": p.name, "store": p.store, "seller_name": p.seller_name, "website": p.website, "store_url": p.store_url,
            "source": info["source"], "source_label": SOURCE_LABEL.get(info["source"], info["source"]), "review": _review_out(info["review"]),
            "apps": len(portfolio), "games": len(games),
            "charting_pk_now": sum(1 for a in games if a.id in pk_now), "best_pk_rank_now": min((pk_now[a.id] for a in games if a.id in pk_now), default=None),
            "best_pk_rank_ever": min((ever_pk[a.id] for a in games if a.id in ever_pk), default=None),
            "charting_us_now": sum(1 for a in games if a.id in us_now),
            "ratings": sum(a.rating_count or 0 for a in games),
            "avg_rating": round(sum(a.rating * a.rating_count for a in rated) / sum(a.rating_count for a in rated), 2) if rated else None,
            "installs": sum(installs.get(a.id) or 0 for a in games if a.store == "google_play") or None,
            "first_release": rel[0].isoformat() if rel else None, "latest_release": rel[-1].isoformat() if rel else None,
            "years_active": round((today - rel[0]).days / 365.25, 1) if rel else None,
            "releases_12m": sum(1 for d in rel if (today - d).days <= 365),
            "median_days_between_releases": statistics.median(gaps) if gaps else None,
            "genres": [g for g, _ in Counter(a.primary_genre for a in games if a.primary_genre).most_common(4)],
            "engines": [f"{e} ({n})" for e, n in eng.most_common()],
            "top_games": [{"id": a.id, "name": a.name, "genre": a.primary_genre, "rating": a.rating, "ratings": a.rating_count,
                           "installs": installs.get(a.id), "pk_rank_now": pk_now.get(a.id), "release_date": a.release_date.isoformat() if a.release_date else None}
                          for a in top],
        })
    return rows


@router.get("/publishers")
def publishers(only_games: bool = True, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Pakistani studios ranked by market presence: current PK chart positions, then Play installs, then ratings."""
    rows = [r for r in _studio_rows(db, user.org_id, pk_publishers(db, user.org_id)) if r["games"] or not only_games]
    rows.sort(key=lambda r: (-r["charting_pk_now"], r["best_pk_rank_now"] or 10**6, -(r["installs"] or 0), -r["ratings"], r["name"].lower()))
    src = Counter(r["source"] for r in rows)
    return {"data": rows, "sources": [{"source": s, "label": SOURCE_LABEL.get(s, s), "studios": n} for s, n in src.most_common()],
            "totals": {"studios": len(rows), "games": sum(r["games"] for r in rows), "charting_pk_now": sum(1 for r in rows if r["charting_pk_now"]),
                       "installs": sum(r["installs"] or 0 for r in rows) or None, "ratings": sum(r["ratings"] for r in rows)},
            "meta": {"note": "Country comes from the store's legal trader address, a verified advertiser location, a same-name developer match, or your team's review. "
                             "Apple publishes no developer country, so App Store-only studios appear after a review. Installs are Google Play's public lower-bound counters."}}


@router.get("/developers")
def developers(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Studio directory: production history, cadence, genres and engines of Pakistani developer accounts."""
    rows = _studio_rows(db, user.org_id, pk_publishers(db, user.org_id))
    rows = [r for r in rows if r["games"]]
    rows.sort(key=lambda r: (-(r["releases_12m"]), -(r["games"]), r["name"].lower()))
    years = Counter(r["first_release"][:4] for r in rows if r["first_release"])
    genres = Counter(g for r in rows for g in r["genres"][:1])
    return {"data": rows, "founded_by_year": sorted(years.items()), "lead_genres": genres.most_common(15),
            "active_12m": sum(1 for r in rows if r["releases_12m"]),
            "meta": {"note": "On the stores the developer account is the studio that ships the game, so developers and publishers are the same accounts; "
                             "this view is about production (age, release cadence, genres, engines), the Publishers view about market performance. "
                             "'First release' is the earliest release date among the studio's collected apps. Engines appear for games your team scanned in SDK Intelligence."}}


def _signals(p: Publisher, pk_charting: int) -> List[str]:
    s = []
    text = f"{p.name} {p.seller_name}".lower()
    if re.search(r"\.pk(/|$)", (p.website or "").lower()):
        s.append(".pk website")
    if re.search(r"\(\s*smc[\s-]*(private|pvt)\s*\)|smc-pvt|smc-private", text):
        s.append("SMC-Private company (Pakistani legal form)")
    elif re.search(r"\((private|pvt)\.?\)\s*(limited|ltd)", text):
        s.append("'(Private) Limited' company name")
    if any(c in text for c in PK_CITIES) or "pakistan" in text:
        s.append("Pakistani place name")
    if pk_charting:
        s.append(f"{pk_charting} game(s) in Pakistan's charts")
    return s


@router.get("/candidates")
def candidates(limit: int = Query(100, ge=1, le=500), user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Studios with no known country that might be Pakistani, for your team to check."""
    reviews = _reviews(db, user.org_id)
    pk_ranks = _latest_pk_chart_ranks(db, "pk")
    ever = set(db.scalars(select(RankSnapshot.app_id).where(RankSnapshot.country == "pk").distinct()))
    charting = Counter()
    for a in db.scalars(select(App).where(App.id.in_(list(ever)), App.is_game.is_(True), App.publisher_id.is_not(None))) if ever else []:
        charting[a.publisher_id] += 1
    q = select(Publisher).where((Publisher.country.is_(None)) | (Publisher.country == ""))
    out = []
    for p in db.scalars(q):
        if p.id in reviews:
            continue
        sig = _signals(p, charting.get(p.id, 0))
        strong = [x for x in sig if "charts" not in x]
        if not strong and not charting.get(p.id):
            continue
        out.append({"publisher_id": p.id, "name": p.name, "store": p.store, "seller_name": p.seller_name, "website": p.website,
                    "store_url": p.store_url, "signals": sig, "score": len(strong) * 2 + (1 if charting.get(p.id) else 0),
                    "pk_charting_games": charting.get(p.id, 0)})
    out.sort(key=lambda r: (-r["score"], -r["pk_charting_games"], r["name"].lower()))
    return {"data": out[:limit], "total": len(out),
            "meta": {"note": "Signals suggest, they don't prove. Charting in Pakistan says nothing about where a studio is based. "
                             "Use 'Check store address' (Google Play) or confirm after checking the studio's website or company registry."}}


class ReviewIn(BaseModel):
    country: str = Field(pattern=r"^[A-Z]{2}$")
    note: str = Field(default="", max_length=500)
    evidence_url: str = Field(default="", max_length=500, pattern=r"^(https?://\S+)?$")


@router.put("/publishers/{publisher_id}/review")
def review(publisher_id: int, body: ReviewIn, user: User = Depends(require_role("analyst")), db: Session = Depends(get_db)):
    if not db.get(Publisher, publisher_id):
        raise HTTPException(404, "Publisher not found")
    r = db.scalar(select(PublisherCountryReview).where(PublisherCountryReview.org_id == user.org_id, PublisherCountryReview.publisher_id == publisher_id))
    if r is None:
        r = PublisherCountryReview(org_id=user.org_id, publisher_id=publisher_id)
        db.add(r)
    r.country, r.note, r.evidence_url, r.reviewed_by, r.reviewed_at = body.country, body.note.strip(), body.evidence_url.strip(), user.id, utcnow()
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="pakistan.studio_review", meta={"publisher_id": publisher_id, "country": body.country}))
    db.commit()
    return {"ok": True, "review": _review_out(r)}


@router.delete("/publishers/{publisher_id}/review")
def clear_review(publisher_id: int, user: User = Depends(require_role("analyst")), db: Session = Depends(get_db)):
    r = db.scalar(select(PublisherCountryReview).where(PublisherCountryReview.org_id == user.org_id, PublisherCountryReview.publisher_id == publisher_id))
    if r:
        db.delete(r)
        db.commit()
    return {"ok": True}


_briefs: Callable = None   # replaced in tests


class CheckIn(BaseModel):
    publisher_ids: List[int] = Field(min_length=1, max_length=40)


@router.post("/publishers/check-address")
def check_address(body: CheckIn, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    """Read the Google Play trader (DSA) address for each studio's most-rated Play app and store the country it shows."""
    from app.store_details import play_briefs
    briefs_fn = _briefs or play_briefs
    pick: Dict[str, Publisher] = {}
    skipped = []
    for pid in body.publisher_ids:
        p = db.get(Publisher, pid)
        if not p:
            continue
        a = db.scalar(select(App).where(App.publisher_id == pid, App.store == "google_play").order_by(App.rating_count.is_(None), App.rating_count.desc()).limit(1))
        if not a:
            skipped.append({"publisher_id": pid, "name": p.name, "reason": "No Google Play app (Apple shows no address in its API)"})
            continue
        pick[a.external_id] = p
    try:
        briefs = briefs_fn(list(pick), "us") if pick else {}
    except Exception as exc:  # network / parse failure: report, don't 500
        raise HTTPException(502, f"Google Play could not be reached: {type(exc).__name__}")
    results = []
    for pkg, p in pick.items():
        b = briefs.get(pkg) or {}
        cc = b.get("developer_country")
        if cc:
            p.country, p.country_source = cc, "google_play_legal_address"
        if b.get("developer_legal_name") and not p.seller_name:
            p.seller_name = b["developer_legal_name"][:300]
        if b.get("developer_website") and not p.website:
            p.website = b["developer_website"][:500]
        results.append({"publisher_id": p.id, "name": p.name, "country": cc, "legal_name": b.get("developer_legal_name") or "",
                        "result": f"Address country: {cc}" if cc else ("App not available" if not b else "No trader address published")})
    db.commit()
    return {"results": results, "skipped": skipped, "pakistani": sum(1 for r in results if r["country"] == "PK")}
