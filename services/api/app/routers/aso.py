from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.discovery import discover
from app.models import App, AuditLog, KeywordRank, TrackedApp, TrackedKeyword, User, utcnow
from app.play_ingest import upsert
from app.serializers import app_row
from app.security import current_user, require_role
from collectors.google_play import GooglePlayProvider
from collectors.base import ProviderError

router = APIRouter(prefix="/api/aso", tags=["aso"])


class KeywordIn(BaseModel):
    term: str = Field(min_length=2, max_length=200)
    country: str = Field(default="pk", pattern="^[a-z]{2}$")
    store: str = Field(default="google_play", pattern="^(google_play|ios)$")


def run_keyword(db: Session, term: str, store: str, country: str):
    """Fetch observed search results for a term and store today's positions (idempotent per hour)."""
    apps, meta = discover(db, term, store, country, "apps", resolve_target=False)
    hour = utcnow().replace(minute=0, second=0, microsecond=0)
    # No results are not evidence that all previously observed apps disappeared.
    if apps:
        db.query(KeywordRank).filter_by(term=term, store=store, country=country, captured_hour=hour).delete()
        for position, a in enumerate(apps, 1):
            db.add(KeywordRank(term=term, store=store, country=country, captured_hour=hour,
                               app_id=a.id, position=position))
        db.commit()
    return apps, meta


@router.post("/research")
def research(body: KeywordIn, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    term = body.term.strip().lower()
    if len(term) < 2 or "://" in term:
        raise HTTPException(422, "Enter a keyword, not a store link.")
    try:
        apps, meta = run_keyword(db, term, body.store, body.country)
    except ProviderError as exc:
        raise HTTPException(502, str(exc))
    from app import aso_intel
    suggestions = []
    try:  # the store's own autocomplete (Google Play suggestion RPC / App Store search hints)
        suggestions = aso_intel.suggestions(term, body.store, body.country)
    except Exception as exc:
        meta.setdefault("warnings", []).append("Suggestions unavailable: " + str(exc)[:120])
    try:
        traffic = aso_intel.traffic(term, body.store, body.country)
    except Exception:
        traffic = None
    diff = _competition_difficulty(apps, term)
    return {"data": [{**app_row(a), "position": i} for i, a in enumerate(apps, 1)], "suggestions": suggestions,
            "difficulty": diff, "traffic": traffic,
            "opportunity": aso_intel.opportunity(traffic["score"] if traffic else None, diff.get("score")),
            "meta": {**meta, "term": term, "note": "Observed public search-result order (English, selected storefront). Suggestions come from the store's own autocomplete. Traffic is estimated from autocomplete depth and difficulty from the top-10 results; neither is search volume."}}


@router.get("/history")
def history(term: str = Query(..., min_length=2, max_length=200), country: str = "pk", store: str = "google_play",
            user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.execute(select(KeywordRank, App.name).join(App, App.id == KeywordRank.app_id)
                      .where(KeywordRank.term == term.strip().lower(), KeywordRank.country == country,
                             KeywordRank.store == store).order_by(KeywordRank.captured_hour.desc(), KeywordRank.position).limit(1000)).all()
    return {"data": [{"app_id": k.app_id, "name": name, "position": k.position, "captured_at": k.captured_hour.isoformat()}
                     for k, name in rows]}


@router.post("/similar/{app_id}")
def similar(app_id: int, country: str = Query("pk", pattern="^[a-z]{2}$"),
            user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    a = db.get(App, app_id)
    if not a:
        raise HTTPException(404, "App not found")
    if a.store == "google_play":
        try:
            rows = GooglePlayProvider().similar(a.external_id, country)
            apps = [upsert(db, row, country) for row in rows if row.get("appId") and row["appId"] != a.external_id]
            db.commit()
        except ProviderError as exc:
            raise HTTPException(502, str(exc))
        # The similar list only carries title/icon: fill developer, rating, installs, release date (10 apps per request).
        from app import store_details as sd
        from app.play_ingest import apply_brief
        try:
            briefs = sd.play_briefs([x.external_id for x in apps], country)
        except Exception:
            briefs = {}
        for x in apps:
            apply_brief(db, x, briefs.get(x.external_id), country)
        db.commit()
        basis = "Google Play public similar-app recommendations"
    else:
        briefs = {}
        apps = db.scalars(select(App).where(App.store == a.store, App.primary_genre_id == a.primary_genre_id,
                                           App.id != a.id).order_by(App.rating_count.desc()).limit(20)).all()
        basis = "Collected apps in the same Apple category; not Apple's recommendations"
    data = []
    for x in apps:
        db.refresh(x)
        row = app_row(x)
        b = briefs.get(x.external_id) or {}
        row.update({"contains_ads": b.get("contains_ads"), "has_iap": b.get("has_iap", x.has_iap),
                    "installs_exact": b.get("installs_exact") or (x.play_listing.max_installs if x.play_listing else None),
                    "per_day_est": b.get("per_day_est"), "per_day_text": b.get("per_day_text"),
                    "age_tag": b.get("age_tag"), "account_type": b.get("account_type")})
        data.append(row)
    return {"data": data, "meta": {"basis": basis, "country": country, "fetched_at": utcnow().isoformat()}}


# ------------------------------------------------------------------ tracked keywords
class TrackIn(BaseModel):
    term: str = Field(min_length=2, max_length=200)
    country: str = Field(default="pk", pattern="^[a-z]{2}$")
    store: str = Field(default="google_play", pattern="^(google_play|ios)$")


@router.get("/keywords")
def tracked_keywords(user: User = Depends(current_user), db: Session = Depends(get_db)):
    kws = list(db.scalars(select(TrackedKeyword).where(TrackedKeyword.org_id == user.org_id).order_by(TrackedKeyword.term)))
    mine = {t.app_id for t in db.scalars(select(TrackedApp).where(TrackedApp.org_id == user.org_id, TrackedApp.kind == "own"))}
    comps = {t.app_id for t in db.scalars(select(TrackedApp).where(TrackedApp.org_id == user.org_id, TrackedApp.kind == "competitor"))}
    out = []
    for k in kws:
        hours = list(db.scalars(select(KeywordRank.captured_hour).where(KeywordRank.term == k.term, KeywordRank.store == k.store,
                     KeywordRank.country == k.country).distinct().order_by(KeywordRank.captured_hour.desc()).limit(2)))
        cur = {r.app_id: r.position for r in db.scalars(select(KeywordRank).where(
            KeywordRank.term == k.term, KeywordRank.store == k.store, KeywordRank.country == k.country,
            KeywordRank.captured_hour == hours[0]))} if hours else {}
        prev = {r.app_id: r.position for r in db.scalars(select(KeywordRank).where(
            KeywordRank.term == k.term, KeywordRank.store == k.store, KeywordRank.country == k.country,
            KeywordRank.captured_hour == hours[1]))} if len(hours) > 1 else {}

        def best(ids, table):
            ps = [(table[i], i) for i in ids if i in table]
            return min(ps) if ps else None
        my_now, my_prev = best(mine, cur), best(mine, prev)
        comp_now = best(comps, cur)
        out.append({"id": k.id, "term": k.term, "store": k.store, "country": k.country,
                    "last_checked_at": k.last_checked_at, "last_error": k.last_error, "results_observed": len(cur),
                    "my_best_position": my_now[0] if my_now else None,
                    "my_best_app": db.get(App, my_now[1]).name if my_now else None,
                    "my_change": (my_prev[0] - my_now[0]) if (my_now and my_prev) else None,
                    "competitor_best_position": comp_now[0] if comp_now else None,
                    "competitor_best_app": db.get(App, comp_now[1]).name if comp_now else None})
    return {"data": out, "meta": {"note": "Positions = observed order of the public store search results we fetched (top ~20). Not personalised, not search volume."}}


@router.post("/keywords")
def add_keyword(body: TrackIn, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    term = body.term.strip().lower()
    if "://" in term:
        raise HTTPException(422, "Enter a keyword, not a link.")
    exists = db.scalar(select(TrackedKeyword).where(TrackedKeyword.org_id == user.org_id, TrackedKeyword.term == term,
                                                    TrackedKeyword.store == body.store, TrackedKeyword.country == body.country))
    if exists:
        raise HTTPException(409, "Keyword already tracked for this store and country.")
    count = db.scalar(select(func.count()).where(TrackedKeyword.org_id == user.org_id)) or 0
    if count >= 200:
        raise HTTPException(422, "Limit of 200 tracked keywords per organization (keeps collection within store rate limits).")
    k = TrackedKeyword(org_id=user.org_id, term=term, store=body.store, country=body.country, created_by=user.id)
    db.add(k)
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="keyword.track", target=term))
    db.commit()
    return {"id": k.id}


@router.delete("/keywords/{kid}")
def remove_keyword(kid: int, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    k = db.get(TrackedKeyword, kid)
    if not k or k.org_id != user.org_id:
        raise HTTPException(404, "Not found")
    db.delete(k)
    db.commit()
    return {"ok": True}


def refresh_keywords(db: Session, org_id=None) -> dict:
    q = select(TrackedKeyword)
    if org_id is not None:
        q = q.where(TrackedKeyword.org_id == org_id)
    done, failed, seen = 0, [], set()
    for k in db.scalars(q).all():
        key = (k.term, k.store, k.country)
        if key not in seen:  # same term tracked by several orgs: fetch once
            try:
                run_keyword(db, k.term, k.store, k.country)
                k.last_error = ""
            except ProviderError as exc:
                db.rollback()
                k.last_error = str(exc)[:500]
                failed.append(f"{k.term}: {exc}")
            seen.add(key)
        k.last_checked_at = utcnow()
        done += 1
        db.commit()
    return {"checked": done, "failed": failed}


@router.post("/keywords/refresh")
def refresh_my_keywords(user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    r = refresh_keywords(db, user.org_id)
    if r["checked"] == 0:
        raise HTTPException(422, "No tracked keywords yet.")
    return r


@router.get("/keywords/{kid}/history")
def keyword_history(kid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    k = db.get(TrackedKeyword, kid)
    if not k or k.org_id != user.org_id:
        raise HTTPException(404, "Not found")
    tracked = {t.app_id: t.kind for t in db.scalars(select(TrackedApp).where(TrackedApp.org_id == user.org_id))}
    if not tracked:
        return {"term": k.term, "store": k.store, "country": k.country, "series": []}
    rows = db.execute(select(KeywordRank, App.name).join(App, App.id == KeywordRank.app_id).where(
        KeywordRank.term == k.term, KeywordRank.store == k.store, KeywordRank.country == k.country,
        KeywordRank.app_id.in_(list(tracked))).order_by(KeywordRank.captured_hour)).all()
    series = {}
    for r, name in rows:
        series.setdefault(r.app_id, {"app_id": r.app_id, "name": name, "kind": tracked[r.app_id], "points": []})["points"].append(
            {"t": r.captured_hour.isoformat(), "position": r.position})
    return {"term": k.term, "store": k.store, "country": k.country, "series": list(series.values())}


@router.get("/gap")
def keyword_gap(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """For each tracked keyword: competitors observed in results while none of my apps are."""
    data = tracked_keywords(user, db)["data"]
    gaps = [k for k in data if k["competitor_best_position"] and not k["my_best_position"]]
    wins = [k for k in data if k["my_best_position"] and (not k["competitor_best_position"] or k["my_best_position"] < k["competitor_best_position"])]
    return {"gaps": gaps, "wins": wins}


@router.get("/metadata/{app_id}")
def metadata_analysis(app_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Where each tracked keyword appears in this app's public title/description (observed text analysis)."""
    import re as _re
    a = db.get(App, app_id)
    if not a:
        raise HTTPException(404, "App not found")
    terms = sorted({k.term for k in db.scalars(select(TrackedKeyword).where(TrackedKeyword.org_id == user.org_id))})
    title, desc = (a.name or "").lower(), (a.description or "").lower()
    words = _re.findall(r"[a-z0-9']+", desc)
    out = []
    for t in terms:
        pattern = r"\b" + _re.escape(t) + r"\b"
        out.append({"term": t, "in_title": bool(_re.search(pattern, title)),
                    "description_mentions": len(_re.findall(pattern, desc)),
                    "density_pct": round(100 * len(_re.findall(pattern, desc)) * max(1, len(t.split())) / max(1, len(words)), 2)})
    from collections import Counter
    stop = set("the a an and or to of in for with on your you is are it this that be as at by from our can all more game games play".split())
    top = [w for w, _ in Counter(w for w in words if w not in stop and len(w) > 2).most_common(25)]
    return {"app": {"id": a.id, "name": a.name, "store": a.store}, "title_length": len(a.name or ""),
            "description_words": len(words), "keywords": out, "top_description_terms": top,
            "recommendations": [f"“{k['term']}” is not in the title or description" for k in out
                                if not k["in_title"] and k["description_mentions"] == 0][:10],
            "meta": {"provenance": "observed", "note": "Text analysis of the public listing. Store algorithms are not public; treat as guidance."}}


def _competition_difficulty(apps: list[App], term: str) -> dict:
    """Compute observed top-10 SERP competition difficulty (0..100) without fabricating search volume."""
    import math
    from statistics import median
    top = apps[:10]
    if not top:
        return {"score": None, "label": "Unavailable", "median_ratings_top10": None, "title_match_pct": 0,
                "basis": "No search results observed"}
    ratings = [a.rating_count or 0 for a in top]
    med_r = median(ratings)
    # Log-scale rating power: 100 ratings ~ 28, 10k ~ 57, 1M ~ 86, 10M+ ~ 100
    rating_score = min(100.0, max(0.0, (math.log10(max(1.0, med_r)) / 7.0) * 100.0))
    t_low = term.strip().lower()
    title_hits = sum(1 for a in top if t_low in (a.name or "").lower())
    title_pct = round(100.0 * title_hits / len(top), 1)
    score = round(0.75 * rating_score + 0.25 * title_pct)
    label = "Very High" if score >= 75 else "High" if score >= 55 else "Medium" if score >= 30 else "Low"
    return {
        "score": score,
        "label": label,
        "median_ratings_top10": int(med_r),
        "title_match_pct": title_pct,
        "provenance": "estimated",
        "basis": "Top-10 SERP median rating count (75%) + exact title-match share (25%). Competition only, not search volume.",
    }


@router.get("/visibility")
def organic_visibility(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Observed organic visibility across tracked keywords and charts for your apps vs competitors."""
    from app.models import RankSnapshot
    tracked = list(db.scalars(select(TrackedApp).where(TrackedApp.org_id == user.org_id)))
    if not tracked:
        return {"data": [], "meta": {"tracked_keywords": 0, "note": "Track apps in My Applications first."}}
    kws = list(db.scalars(select(TrackedKeyword).where(TrackedKeyword.org_id == user.org_id)))
    latest_ranks: dict[tuple[str, str, str], dict[int, int]] = {}
    for k in kws:
        hr = db.scalar(select(KeywordRank.captured_hour).where(
            KeywordRank.term == k.term, KeywordRank.store == k.store, KeywordRank.country == k.country
        ).order_by(KeywordRank.captured_hour.desc()).limit(1))
        if hr:
            pos_map = {r.app_id: r.position for r in db.scalars(select(KeywordRank).where(
                KeywordRank.term == k.term, KeywordRank.store == k.store, KeywordRank.country == k.country,
                KeywordRank.captured_hour == hr))}
            latest_ranks[(k.term, k.store, k.country)] = pos_map

    out = []
    for t in tracked:
        a = db.get(App, t.app_id)
        if not a:
            continue
        matching_kws = [key for key in latest_ranks if key[1] == a.store]
        positions = [latest_ranks[key][a.id] for key in matching_kws if a.id in latest_ranks[key]]
        max_pts = max(1, len(matching_kws) * 20)
        pts = sum(max(0, 21 - p) for p in positions)
        vis_score = round(100.0 * pts / max_pts, 1) if matching_kws else 0.0
        best_chart = db.scalar(select(func.min(RankSnapshot.rank)).where(RankSnapshot.app_id == a.id))
        out.append({
            "app_id": a.id, "name": a.name, "store": a.store, "kind": t.kind, "icon_url": a.icon_url,
            "visibility_score": vis_score,
            "keywords_checked": len(matching_kws),
            "top3": sum(1 for p in positions if p <= 3),
            "top10": sum(1 for p in positions if p <= 10),
            "top20": len(positions),
            "best_chart_rank": best_chart,
        })
    out.sort(key=lambda r: (-r["visibility_score"], -(r["top10"])))
    return {"data": out, "meta": {"tracked_keywords": len(kws), "provenance": "observed",
                                  "note": "Visibility score (0–100) weighted by observed top-20 keyword positions across tracked keywords."}}


@router.get("/visual-audit/{app_id}")
def visual_audit(app_id: int, _: User = Depends(current_user), db: Session = Depends(get_db)):
    """Observed icon & screenshot completeness benchmarked against same-category leaders."""
    from statistics import median
    a = db.get(App, app_id)
    if not a:
        raise HTTPException(404, "App not found")
    peers = list(db.scalars(select(App).where(
        App.store == a.store, App.primary_genre_id == a.primary_genre_id, App.id != a.id
    ).order_by(App.rating_count.is_(None), App.rating_count.desc()).limit(15)))
    peer_counts = [len(p.screenshots or []) for p in peers if p.screenshots]
    med_shots = int(median(peer_counts)) if peer_counts else (5 if a.store == "ios" else 4)
    shots = a.screenshots or []
    recs = []
    if not a.icon_url:
        recs.append("Missing app icon URL in collected listing; refresh app data.")
    if len(shots) == 0:
        recs.append("No screenshots collected yet; refresh app details.")
    elif len(shots) < med_shots:
        recs.append(f"Has {len(shots)} screenshots vs category median of {med_shots}; consider adding {med_shots - len(shots)} more.")
    if a.store == "ios" and len(shots) < 5:
        recs.append("App Store allows up to 10 screenshots; top category apps typically use 5+.")
    return {
        "app": {"id": a.id, "name": a.name, "store": a.store, "icon_url": a.icon_url},
        "icon_present": bool(a.icon_url),
        "screenshot_count": len(shots),
        "screenshots": shots[:10],
        "category_median_screenshots": med_shots,
        "compared_peers": len(peer_counts),
        "recommendations": recs,
        "meta": {"provenance": "observed", "note": "Observed store icon & screenshot counts benchmarked against same-category leaders."},
    }
