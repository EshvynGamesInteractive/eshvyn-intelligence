"""ASO Intelligence: keyword traffic & opportunity, listing audit, first-party search terms, search-ads intelligence."""
from __future__ import annotations

import concurrent.futures as cf
import csv
import datetime as dt
import io
import re
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app import aso_intel as ai
from app.db import SessionLocal, get_db
from app.models import (App, AuditLog, KeywordRank, OwnedSearchTerm, Publisher, PublisherAdActivity, TrackedApp,
                        TrackedKeyword, User, utcnow)
from app.security import current_user, require_role
from app.serializers import publisher_brief

router = APIRouter(prefix="/api/aso-intel", tags=["aso-intelligence"])
STORE = Query("google_play", pattern="^(ios|google_play)$")
CC = Query("pk", pattern="^[a-z]{2}$")


# ------------------------------------------------------------------ keyword traffic
@router.get("/traffic")
def keyword_traffic(term: str = Query(..., min_length=2, max_length=100), country: str = CC,
                    _: User = Depends(current_user)):
    t = ai.norm_term(term)
    with cf.ThreadPoolExecutor(2) as pool:
        play, ios = pool.map(lambda st: ai.traffic(t, st, country), ["google_play", "ios"])
    return {"term": t, "country": country, "stores": {"google_play": play, "ios": ios},
            "suggestions": {"google_play": ai.suggestions(t, "google_play", country), "ios": ai.suggestions(t, "ios", country)},
            "meta": {"provenance": "estimated", "method": "Autocomplete depth: the fewer letters needed before the store suggests "
                     "the keyword, and the higher it appears, the more it is searched. Not search volume."}}


@router.get("/traffic/tracked")
def tracked_traffic(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Traffic score for every tracked keyword (its own store/country)."""
    kws = list(db.scalars(select(TrackedKeyword).where(TrackedKeyword.org_id == user.org_id).order_by(TrackedKeyword.term)))
    with cf.ThreadPoolExecutor(4) as pool:
        res = list(pool.map(lambda k: ai.traffic(k.term, k.store, k.country), kws))
    return {"data": [{"id": k.id, "term": k.term, "store": k.store, "country": k.country, **{x: r[x] for x in ("score", "label", "prefix", "position", "note")}}
                     for k, r in zip(kws, res)]}


# ------------------------------------------------------------------ keyword opportunity
class OppIn(BaseModel):
    seed: str = Field(min_length=2, max_length=100)
    store: str = Field(default="google_play", pattern="^(google_play|ios)$")
    country: str = Field(default="pk", pattern="^[a-z]{2}$")
    extra: List[str] = Field(default_factory=list, max_length=20)


def _difficulty_for(db: Session, term: str, store: str, country: str) -> dict:
    from app.routers.aso import _competition_difficulty, run_keyword
    try:
        apps, _ = run_keyword(db, term, store, country)
        d = _competition_difficulty(apps, term)
        top = [{"id": a.id, "name": a.name, "icon_url": a.icon_url, "rating_count": a.rating_count} for a in apps[:3]]
        return {**d, "top": top, "results": len(apps)}
    except Exception as exc:
        db.rollback()
        return {"score": None, "label": "Unavailable", "error": str(exc)[:120], "top": [], "results": 0}


@router.post("/opportunities")
def opportunities(body: OppIn, _: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    """Seed keyword + its autocomplete expansions → traffic × (100 − difficulty) for each, ranked."""
    seed = ai.norm_term(body.seed)
    if "://" in seed:
        raise HTTPException(422, "Enter a keyword, not a link.")
    terms = [seed] + ai.suggestions(seed, body.store, body.country)
    for s_ in list(terms[1:4]):          # one more level for the first few
        terms += ai.suggestions(s_, body.store, body.country)[:3]
    terms += [ai.norm_term(x) for x in body.extra]
    terms = [t for t in dict.fromkeys(terms) if 2 <= len(t) <= 60][:12]
    with cf.ThreadPoolExecutor(6) as pool:      # autocomplete calls only: no database access in threads
        traffic = dict(zip(terms, pool.map(lambda t: ai.traffic(t, body.store, body.country), terms)))
    rows = []
    for t in terms:                               # store searches are rate-limited anyway: run them in order
        tr, df = traffic[t], _difficulty_for(db, t, body.store, body.country)
        rows.append({"term": t, "traffic": tr["score"], "traffic_label": tr["label"], "traffic_note": tr["note"],
                     "difficulty": df.get("score"), "difficulty_label": df.get("label"), "median_ratings_top10": df.get("median_ratings_top10"),
                     "title_match_pct": df.get("title_match_pct"), "results": df.get("results"), "top": df.get("top", []),
                     "opportunity": ai.opportunity(tr["score"], df.get("score")), "is_seed": t == seed})
    rows.sort(key=lambda r: -(r["opportunity"] if r["opportunity"] is not None else -1))
    return {"seed": seed, "store": body.store, "country": body.country, "data": rows,
            "meta": {"provenance": "estimated",
                     "formula": "Opportunity = √(traffic × (100 − difficulty)). Traffic: autocomplete depth (0–100). "
                                "Difficulty: top-10 search results' rating strength and title matches (0–100)."}}


# ------------------------------------------------------------------ listing audit (metadata, description, icon, screenshots)
@router.get("/listing-audit/{app_id}")
def listing_audit(app_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = db.get(App, app_id)
    if not a:
        raise HTTPException(404, "App not found")
    tracked = sorted({k.term for k in db.scalars(select(TrackedKeyword).where(TrackedKeyword.org_id == user.org_id,
                                                                                TrackedKeyword.store == a.store))})
    # A tracked keyword is only checked when it relates to this app; keywords tracked for other projects are listed
    # separately instead of becoming "missing keyword" advice.
    ranked = set(db.scalars(select(KeywordRank.term).where(KeywordRank.app_id == a.id).distinct()))
    peer_ids = select(App.id).where(App.store == a.store, App.primary_genre_id == a.primary_genre_id, App.id != a.id)
    category = set(db.scalars(select(KeywordRank.term).where(KeywordRank.app_id.in_(peer_ids), KeywordRank.position <= 10).distinct())) \
        if a.primary_genre_id else set()
    why = {t: ai.keyword_relevance(t, a, ranked, category) for t in tracked}
    terms = [t for t in tracked if why[t]]
    d = ai.listing_audit(db, a, terms)
    for k in d["metadata"]["keywords"]:
        k["why"] = why.get(k["term"])
    d["keywords_not_relevant"] = [t for t in tracked if not why[t]]
    d["keywords_scope"] = "tracked keywords related to this app (it ranks for them, their words are in the listing, or its category ranks for them)"
    # where this app ranks for tracked keywords (latest observation)
    pos = []
    for t in terms:
        latest = db.scalar(select(func.max(KeywordRank.captured_hour)).where(KeywordRank.term == t, KeywordRank.store == a.store))
        if latest:
            p = db.scalar(select(KeywordRank.position).where(KeywordRank.term == t, KeywordRank.store == a.store,
                                                              KeywordRank.captured_hour == latest, KeywordRank.app_id == a.id))
            pos.append({"term": t, "position": p})
    d["keyword_positions"] = pos
    return d


# ------------------------------------------------------------------ first-party search terms (organic + paid)
ALIASES = {
    "date": "date", "day": "date",
    "search term": "term", "search terms": "term", "keyword": "term", "term": "term", "search_term": "term", "query": "term",
    "store listing visitors": "impressions", "visitors": "impressions", "impressions": "impressions", "impr.": "impressions",
    "taps": "taps", "clicks": "taps", "tap": "taps",
    "store listing acquirers": "installs", "acquirers": "installs", "installs": "installs", "installs (tap-through)": "installs",
    "conversions": "installs", "downloads": "installs", "new downloads": "installs",
    "spend": "spend", "cost": "spend", "local spend": "spend",
    "currency": "currency", "currency code": "currency",
}


class TermsIn(BaseModel):
    csv: str = Field(min_length=1, max_length=3000000)
    source: str = Field(default="play_console", pattern="^(play_console|apple_search_ads|google_ads|other)$")
    currency: str = Field(default="USD", pattern="^[A-Za-z]{3}$")
    preview: bool = True


def _own(db, user, app_id):
    t = db.get(TrackedApp, (user.org_id, app_id))
    if not t or t.kind != "own":
        raise HTTPException(404, "Add this app to My Applications as your own app first.")


def _num(v: str, allow_float=False):
    v = (v or "").strip().replace(",", "").replace("$", "")
    if v in ("", "-", "—"):
        return None
    if not re.fullmatch(r"\d+(\.\d+)?", v):
        raise ValueError(v)
    return float(v) if allow_float else int(float(v))


@router.post("/search-terms/{app_id}/import")
def import_search_terms(app_id: int, body: TermsIn, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    _own(db, user, app_id)
    text = body.csv.lstrip("﻿")
    # Apple Search Ads exports start with a few report-info lines; begin at the header row
    lines = text.splitlines()
    start = next((i for i, l in enumerate(lines) if re.search(r"(search term|keyword|query)", l, re.I) and "," in l), 0)
    reader = csv.DictReader(io.StringIO("\n".join(lines[start:])))
    cols = {}
    for h in reader.fieldnames or []:
        k = ALIASES.get((h or "").strip().lower())
        if k and k not in cols:
            cols[k] = h
    if not {"term", "installs"}.issubset(cols):
        raise HTTPException(422, "CSV needs a search-term column (Search term / Keyword / Query) and an installs column "
                                 "(Store listing acquirers / Installs / Conversions). Optional: Date, Store listing visitors / "
                                 "Impressions, Taps / Clicks, Spend, Currency.")
    kind = "organic" if body.source == "play_console" else "paid"
    parsed, seen = [], set()
    for i, r in enumerate(reader, start + 2):
        if i > 100000:
            raise HTTPException(422, "Maximum 100,000 rows per import.")
        term = ai.norm_term(r.get(cols["term"]) or "")[:200]
        if not term or term.lower() in ("total", "totals", "grand total"):
            continue
        try:
            day = dt.date.fromisoformat((r.get(cols["date"]) or "").strip()[:10]) if "date" in cols and (r.get(cols["date"]) or "").strip() else None
            if day and day >= dt.date.today():
                raise ValueError("future")
            installs = _num(r.get(cols["installs"])) or 0
            imp = _num(r.get(cols["impressions"])) if "impressions" in cols else None
            taps = _num(r.get(cols["taps"])) if "taps" in cols else None
            spend = _num(r.get(cols["spend"]), True) if "spend" in cols else None
        except (ValueError, TypeError):
            raise HTTPException(422, f"Invalid number or date on row {i}.")
        cur = ((r.get(cols["currency"]) or "").strip().upper() if "currency" in cols else "") or (body.currency.upper() if spend is not None else "")
        key = (day, term)
        if key in seen:
            raise HTTPException(422, f"Duplicate search term “{term}” for the same date on row {i}.")
        seen.add(key)
        parsed.append((day, term, imp, taps, installs, spend, cur))
    if not parsed:
        raise HTTPException(422, "CSV has no data rows.")
    totals = {}
    for _, t, _i, _t, inst, _s, _c in parsed:
        totals[t] = totals.get(t, 0) + inst
    days = [p[0] for p in parsed if p[0]]
    summary = {"rows": len(parsed), "terms": len(totals), "installs": sum(totals.values()), "kind": kind, "source": body.source,
               "from": str(min(days)) if days else None, "to": str(max(days)) if days else None,
               "top_terms": sorted(totals.items(), key=lambda x: -x[1])[:8],
               "spend": round(sum(p[5] or 0 for p in parsed), 2) if any(p[5] is not None for p in parsed) else None}
    if body.preview:
        return {"preview": True, **summary}
    for day, term, imp, taps, inst, spend, cur in parsed:
        q = select(OwnedSearchTerm).where(OwnedSearchTerm.org_id == user.org_id, OwnedSearchTerm.app_id == app_id,
                                          OwnedSearchTerm.source == body.source, OwnedSearchTerm.term == term,
                                          OwnedSearchTerm.day.is_(None) if day is None else OwnedSearchTerm.day == day)
        row = db.scalar(q)
        if not row:
            row = OwnedSearchTerm(org_id=user.org_id, app_id=app_id, kind=kind, source=body.source, day=day, term=term)
            db.add(row)
        row.impressions, row.taps, row.installs, row.spend, row.currency, row.imported_at = imp, taps, inst, spend, cur, utcnow()
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="search_terms.import", target=str(app_id),
                    meta={k: v for k, v in summary.items() if k != "top_terms"}))
    db.commit()
    return {"preview": False, **summary}


@router.get("/search-terms")
def search_term_apps(user: User = Depends(current_user), db: Session = Depends(get_db)):
    own = [t.app_id for t in db.scalars(select(TrackedApp).where(TrackedApp.org_id == user.org_id, TrackedApp.kind == "own"))]
    stats = {}
    for app_id, kind, n, inst in db.execute(select(OwnedSearchTerm.app_id, OwnedSearchTerm.kind, func.count(func.distinct(OwnedSearchTerm.term)),
                                                   func.sum(OwnedSearchTerm.installs)).where(OwnedSearchTerm.org_id == user.org_id)
                                            .group_by(OwnedSearchTerm.app_id, OwnedSearchTerm.kind)):
        stats.setdefault(app_id, {})[kind] = {"terms": n, "installs": int(inst or 0)}
    apps = {a.id: a for a in db.scalars(select(App).where(App.id.in_(own)))}
    return {"data": [{"id": i, "name": apps[i].name, "store": apps[i].store, "icon_url": apps[i].icon_url, **stats.get(i, {})}
                     for i in own if i in apps]}


@router.get("/search-terms/{app_id}")
def search_terms_report(app_id: int, kind: str = Query("organic", pattern="^(organic|paid)$"),
                        user: User = Depends(current_user), db: Session = Depends(get_db)):
    _own(db, user, app_id)
    a = db.get(App, app_id)
    rows = list(db.scalars(select(OwnedSearchTerm).where(OwnedSearchTerm.org_id == user.org_id, OwnedSearchTerm.app_id == app_id,
                                                         OwnedSearchTerm.kind == kind)))
    by = {}
    for r in rows:
        t = by.setdefault(r.term, {"term": r.term, "installs": 0, "impressions": 0, "taps": 0, "spend": 0.0, "has_imp": False,
                                   "has_taps": False, "has_spend": False, "currency": r.currency, "days": set()})
        t["installs"] += r.installs or 0
        if r.impressions is not None:
            t["impressions"] += r.impressions
            t["has_imp"] = True
        if r.taps is not None:
            t["taps"] += r.taps
            t["has_taps"] = True
        if r.spend is not None:
            t["spend"] += r.spend
            t["has_spend"] = True
        if r.day:
            t["days"].add(r.day)
    total = sum(t["installs"] for t in by.values())
    out = []
    for t in by.values():
        imp = t["impressions"] if t["has_imp"] else None
        taps = t["taps"] if t["has_taps"] else None
        spend = round(t["spend"], 2) if t["has_spend"] else None
        out.append({"term": t["term"], "installs": t["installs"], "share": t["installs"] / total if total else None,
                    "impressions": imp, "taps": taps, "spend": spend, "currency": t["currency"],
                    "conversion": (t["installs"] / imp) if imp and kind == "organic" else (t["installs"] / taps if taps else None),
                    "ttr": (taps / imp) if imp and taps is not None else None,
                    "cpt": (spend / taps) if spend is not None and taps else None,
                    "cpi": (spend / t["installs"]) if spend is not None and t["installs"] else None, "days": len(t["days"])})
    out.sort(key=lambda x: -x["installs"])
    # Positions for these terms where Eshvyn has observed results
    for row in out[:50]:
        latest = db.scalar(select(func.max(KeywordRank.captured_hour)).where(KeywordRank.term == row["term"], KeywordRank.store == a.store))
        row["position"] = db.scalar(select(KeywordRank.position).where(KeywordRank.term == row["term"], KeywordRank.store == a.store,
                                                                        KeywordRank.captured_hour == latest, KeywordRank.app_id == app_id)) if latest else None
    days = [r.day for r in rows if r.day]
    spend_total = sum(x["spend"] or 0 for x in out)
    return {"app": {"id": a.id, "name": a.name, "store": a.store}, "kind": kind, "terms": out,
            "summary": {"terms": len(out), "installs": total, "from": min(days).isoformat() if days else None,
                        "to": max(days).isoformat() if days else None,
                        "top3_share": sum(x["share"] or 0 for x in out[:3]) if total else None,
                        "spend": round(spend_total, 2) if any(x["spend"] is not None for x in out) else None,
                        "cpi": round(spend_total / total, 2) if total and any(x["spend"] is not None for x in out) else None,
                        "sources": sorted({r.source for r in rows})},
            "meta": {"provenance": "first_party"}}


# ------------------------------------------------------------------ search ads intelligence (competitors)
def _ranking_apps(db, term, store, country, live: bool):
    latest = db.scalar(select(func.max(KeywordRank.captured_hour)).where(KeywordRank.term == term, KeywordRank.store == store,
                                                                          KeywordRank.country == country))
    if (not latest or latest < utcnow() - dt.timedelta(days=2)) and live:
        from app.routers.aso import run_keyword
        run_keyword(db, term, store, country)
        latest = db.scalar(select(func.max(KeywordRank.captured_hour)).where(KeywordRank.term == term, KeywordRank.store == store,
                                                                              KeywordRank.country == country))
    if not latest:
        return None, []
    rows = db.execute(select(KeywordRank.position, App).join(App, App.id == KeywordRank.app_id).options(joinedload(App.publisher))
                      .where(KeywordRank.term == term, KeywordRank.store == store, KeywordRank.country == country,
                             KeywordRank.captured_hour == latest).order_by(KeywordRank.position).limit(10)).unique().all()
    return latest, rows


@router.get("/search-ads")
def search_ads(term: str = Query(..., min_length=2, max_length=100), store: str = STORE, country: str = CC,
               user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Who competes for a keyword and which of those publishers buy Google ads (Search, YouTube, Display, Play)."""
    t = ai.norm_term(term)
    latest, rows = _ranking_apps(db, t, store, country, live=True)
    pub_ids = {a.publisher_id for _, a in rows if a.publisher_id}
    ads = {r.publisher_id: r for r in db.scalars(select(PublisherAdActivity).where(PublisherAdActivity.publisher_id.in_(pub_ids)))}
    region = country if country in ("us", "pk") else "us"
    out = []
    for pos, a in rows:
        r = ads.get(a.publisher_id)
        out.append({"position": pos, "app": {"id": a.id, "name": a.name, "icon_url": a.icon_url, "rating_count": a.rating_count},
                    "publisher": publisher_brief(a.publisher),
                    "ads": None if not r else {"status": r.status, "advertiser_name": r.advertiser_name, "advertiser_country": r.advertiser_country,
                                               "ads_low": r.ads_low, "ads_high": r.ads_high, "regions": r.regions, "formats": r.formats,
                                               "last_shown": r.last_shown.isoformat() if r.last_shown else None,
                                               "url": f"https://adstransparency.google.com/advertiser/{r.advertiser_id}" if r.advertiser_id else ""}})
    advertisers = [x for x in out if x["ads"] and x["ads"]["status"] == "matched" and (x["ads"]["regions"].get(region) or [0])[0] > 0]
    tr = ai.traffic(t, store, country)
    # the organization's own paid results for this term, if imported
    own = db.execute(select(func.sum(OwnedSearchTerm.installs), func.sum(OwnedSearchTerm.spend), func.sum(OwnedSearchTerm.taps),
                            func.sum(OwnedSearchTerm.impressions))
                     .where(OwnedSearchTerm.org_id == user.org_id, OwnedSearchTerm.kind == "paid", OwnedSearchTerm.term == t)).one()
    return {"term": t, "store": store, "country": country, "results": out,
            "summary": {"top10": len(out), "scanned": sum(1 for x in out if x["ads"]), "advertising": len(advertisers), "region": region,
                        "traffic": tr["score"], "traffic_label": tr["label"],
                        "checked": sum(1 for x in out if x["ads"] and x["ads"]["status"] in ("matched", "no_match", "ambiguous")),
                        "paid_pressure": round(100 * len(advertisers) / sum(1 for x in out if x["ads"] and x["ads"]["status"] in ("matched", "no_match", "ambiguous"))) if sum(1 for x in out if x["ads"] and x["ads"]["status"] in ("matched", "no_match", "ambiguous")) else None},
            "own_paid": {"installs": int(own[0]) if own[0] else None, "spend": round(own[1], 2) if own[1] else None,
                         "taps": int(own[2]) if own[2] else None, "impressions": int(own[3]) if own[3] else None},
            "meta": {"captured_at": latest.isoformat() if latest else None, "provenance": "observed",
                     "source": "Observed search results + Google Ads Transparency Center (publisher level)"}}


@router.post("/search-ads/scan")
def search_ads_scan(term: str = Query(..., min_length=2, max_length=100), store: str = STORE, country: str = CC,
                    _: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    """Check Google Ads activity for the publishers of a keyword's top 10 apps (skips scans newer than 7 days)."""
    from app.routers.publisher_intel import RateLimited, scan_publisher_ads
    t = ai.norm_term(term)
    _, rows = _ranking_apps(db, t, store, country, live=True)
    fresh = utcnow() - dt.timedelta(days=7)
    done = 0
    for pid in dict.fromkeys(a.publisher_id for _, a in rows if a.publisher_id):
        r = db.get(PublisherAdActivity, pid)
        if r and r.fetched_at >= fresh and r.status in ("matched", "no_match", "ambiguous"):
            continue
        try:
            scan_publisher_ads(db, db.get(Publisher, pid))
            done += 1
        except RateLimited:
            return {"scanned": done, "stopped": "rate_limited",
                    "message": "Google paused requests from this network; the rest will be checked later."}
    return {"scanned": done}
