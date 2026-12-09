from __future__ import annotations

import csv
import datetime as dt
import io
import re
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import App, AuditLog, CollectionJob, TrackedApp, OwnedDailyDownload, User, utcnow
from app.db import SessionLocal
from app import tracking
from app.security import current_user, require_role
from app.serializers import app_row
from app import estimates

router = APIRouter(prefix="/api/my-apps", tags=["my-apps"])


def download_summary(db, org_id, app_ids):
    end = dt.date.today() - dt.timedelta(days=1)
    start = end - dt.timedelta(days=29)
    out = {}
    rows = db.scalars(select(OwnedDailyDownload).where(OwnedDailyDownload.org_id == org_id,
                      OwnedDailyDownload.app_id.in_(app_ids), OwnedDailyDownload.day.between(start, end)))
    for r in rows:
        item = out.setdefault(r.app_id, {}).setdefault(r.country, {"sum": 0, "days": set(), "revenue": 0.0,
                                                                   "revenue_days": set(), "currency": set()})
        item["sum"] += r.downloads
        item["days"].add(r.day)
        if r.revenue is not None:
            item["revenue"] += r.revenue
            item["revenue_days"].add(r.day)
            item["currency"].add(r.currency)
    return {app_id: [{"country": cc, "value": v["sum"] if len(v["days"]) == 30 else None,
                     "observed_total": v["sum"], "days_covered": len(v["days"]), "days_required": 30,
                     "provenance": "first_party", "source": "user_import", "from": str(start), "to": str(end),
                     "reason": f"{len(v['days'])}/30 daily rows imported. Missing days are not treated as zero.",
                     "revenue_30d": round(v["revenue"], 2) if len(v["revenue_days"]) == 30 and len(v["currency"]) == 1 else None,
                     "revenue_currency": next(iter(v["currency"])) if len(v["currency"]) == 1 else "",
                     "revenue_days_covered": len(v["revenue_days"])}
                    for cc, v in countries.items()] for app_id, countries in out.items()}


@router.get("")
def list_apps(kind: str = Query("own", pattern="^(own|competitor)$"), user: User = Depends(current_user), db: Session = Depends(get_db)):
    tracked = list(db.scalars(select(TrackedApp).where(TrackedApp.org_id == user.org_id, TrackedApp.kind == kind)
                              .order_by(TrackedApp.added_at.desc())))
    ids = [t.app_id for t in tracked]
    est = estimates.load(db, ids)
    actual = download_summary(db, user.org_id, ids) if kind == "own" else {}
    inst = tracking.install_metrics_for(db, ids)
    from app import appgazers, revenue_model as rm
    cal = rm.calibration(db, user.org_id)
    ag_map = appgazers.load_map(db, ids)
    return {"data": [{**app_row(t.app, est=est.get(t.app_id), ag=ag_map.get(t.app_id)), "tracked_kind": t.kind,
                      "actual_downloads_30d": actual.get(t.app_id, []), "play_install_counter": inst.get(t.app_id),
                      "appgazers_estimate": appgazers.to_dict(ag_map.get(t.app_id)),
                      "revenue_estimate": rm.estimate_for(db, user.org_id, t.app, cal, inst.get(t.app_id)) if t.kind == "competitor" else None,
                      "added_at": t.added_at.isoformat()}
                     for t in tracked],
            "meta": {"kind": kind, "note": "Public app tracking does not connect or verify a developer account."}}


class TrackIn(BaseModel):
    kind: str = Field(default="own", pattern="^(own|competitor)$")


@router.post("/{app_id:int}")
def track(app_id: int, body: TrackIn, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    if not db.get(App, app_id):
        raise HTTPException(404, "Search and import the app first.")
    row = db.get(TrackedApp, (user.org_id, app_id))
    if not row:
        row = TrackedApp(org_id=user.org_id, app_id=app_id, kind=body.kind, added_by=user.id)
        db.add(row)
    else:
        row.kind = body.kind
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="app.track", target=str(app_id), meta={"kind": body.kind}))
    db.commit()
    return {"ok": True, "kind": body.kind}


@router.delete("/{app_id:int}")
def untrack(app_id: int, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    row = db.get(TrackedApp, (user.org_id, app_id))
    if row:
        db.delete(row)
        db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="app.untrack", target=str(app_id)))
        db.commit()
    return {"ok": True}


class ImportIn(BaseModel):
    csv: str = Field(min_length=1, max_length=1000000)
    source: str = Field(default="Google Play Console export", min_length=3, max_length=100)
    currency: str = Field(default="USD", pattern="^[A-Za-z]{3}$")
    preview: bool = True


@router.post("/{app_id:int}/downloads/import")
def import_downloads(app_id: int, body: ImportIn, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    own = db.get(TrackedApp, (user.org_id, app_id))
    if not own or own.kind != "own":
        raise HTTPException(404, "Add this app to My Applications first.")
    reader = csv.DictReader(io.StringIO(body.csv.lstrip("\ufeff")))
    if not reader.fieldnames or not {"date", "country", "downloads"}.issubset(reader.fieldnames):
        raise HTTPException(422, "CSV needs date,country,downloads headers (optional: revenue,currency). Use YYYY-MM-DD, two-letter country (or ww), a non-negative integer, and revenue as a non-negative number.")
    has_rev = "revenue" in reader.fieldnames
    has_cur = "currency" in reader.fieldnames
    parsed, seen = [], set()
    for i, r in enumerate(reader, 2):
        if i > 10001:
            raise HTTPException(422, "Maximum 10,000 rows per import.")
        try:
            day = dt.date.fromisoformat(r["date"].strip())
            cc = r["country"].strip().lower()
            value = r["downloads"].strip()
            if not re.fullmatch(r"[a-z]{2}", cc) or not re.fullmatch(r"\d+", value):
                raise ValueError()
            downloads = int(value)
            if downloads > 10**12 or day >= dt.date.today() or (day, cc) in seen:
                raise ValueError()
            revenue, currency = None, ""
            if has_rev and (r.get("revenue") or "").strip() != "":
                rv = r["revenue"].strip().replace(",", "")
                if not re.fullmatch(r"\d+(\.\d{1,4})?", rv):
                    raise ValueError()
                revenue = float(rv)
                currency = (r.get("currency") or "").strip().upper() if has_cur else body.currency.upper()
                if not re.fullmatch(r"[A-Z]{3}", currency):
                    raise ValueError()
        except (ValueError, TypeError, AttributeError):
            raise HTTPException(422, f"Invalid or duplicate row {i}. Use completed past dates, a country code and non-negative downloads.")
        seen.add((day, cc))
        parsed.append((day, cc, downloads, revenue, currency))
    if not parsed:
        raise HTTPException(422, "CSV has no data rows.")
    revs = [(rv, cur) for *_, rv, cur in parsed if rv is not None]
    summary = {"rows": len(parsed), "countries": sorted({p[1] for p in parsed}),
               "from": str(min(p[0] for p in parsed)), "to": str(max(p[0] for p in parsed)),
               "total": sum(p[2] for p in parsed), "source": body.source,
               "revenue_rows": len(revs), "revenue_total": round(sum(r for r, _ in revs), 2) if revs else None,
               "revenue_currencies": sorted({c for _, c in revs})}
    if body.preview:
        return {"preview": True, **summary}
    for day, cc, value, revenue, currency in parsed:
        row = db.scalar(select(OwnedDailyDownload).where(OwnedDailyDownload.org_id == user.org_id,
                        OwnedDailyDownload.app_id == app_id, OwnedDailyDownload.day == day, OwnedDailyDownload.country == cc))
        if not row:
            row = OwnedDailyDownload(org_id=user.org_id, app_id=app_id, day=day, country=cc,
                                     downloads=value, source=body.source)
            db.add(row)
        row.downloads, row.source, row.imported_at = value, body.source, utcnow()
        if revenue is not None:  # a re-import without revenue keeps previously imported revenue
            row.revenue, row.currency = revenue, currency
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="downloads.import", target=str(app_id), meta=summary))
    db.commit()
    return {"preview": False, **summary}


# ------------------------------------------------------------------ bulk refresh / export
_refreshing: dict = {}


def _bg_refresh(org_id: int, kind: Optional[str]):
    db = SessionLocal()
    try:
        _refreshing[org_id] = {"running": True, "started_at": utcnow().isoformat()}
        result = tracking.refresh_tracked(db, org_id=org_id, kind=kind)
        from app.alerts import evaluate_org
        evaluate_org(db, org_id)
        _refreshing[org_id] = {"running": False, "finished_at": utcnow().isoformat(), **result}
    except Exception as exc:  # surface any unexpected failure to the UI
        _refreshing[org_id] = {"running": False, "finished_at": utcnow().isoformat(), "failed": [str(exc)[:300]],
                               "refreshed": 0, "requested": 0}
    finally:
        db.close()


@router.post("/refresh")
def refresh_all(tasks: BackgroundTasks, kind: Optional[str] = Query(None, pattern="^(own|competitor)$"),
                user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    if _refreshing.get(user.org_id, {}).get("running"):
        raise HTTPException(409, "A refresh of your tracked apps is already running.")
    n = len(tracking.tracked_app_ids(db, user.org_id, kind))
    if not n:
        raise HTTPException(422, "No tracked apps yet. Search and add apps first.")
    _refreshing[user.org_id] = {"running": True, "started_at": utcnow().isoformat(), "requested": n}
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="tracked.refresh", meta={"kind": kind, "apps": n}))
    db.commit()
    tasks.add_task(_bg_refresh, user.org_id, kind)
    return {"queued": True, "apps": n}


@router.get("/refresh/status")
def refresh_status(user: User = Depends(current_user)):
    return _refreshing.get(user.org_id, {"running": False})


EXPORT_COLUMNS = ["app_id", "tracked_as", "store", "store_id", "name", "publisher", "category",
                  "observed_rating", "observed_ratings_count", "observed_install_bracket", "observed_ratings_delta_7d",
                  "observed_ratings_delta_30d", "observed_best_rank_now", "observed_last_version", "observed_last_update",
                  "estimated_lifetime_downloads_us", "estimate_low", "estimate_high", "estimate_confidence",
                  "estimate_model", "observed_play_installs_last_day", "observed_play_installs_7d",
                  "observed_play_installs_30d", "observed_play_install_counter", "actual_downloads_30d_imported",
                  "actual_days_covered", "actual_revenue_30d_imported", "actual_revenue_currency", "actual_source",
                  "estimated_revenue_7d_calibrated", "estimated_revenue_7d_low", "estimated_revenue_7d_high",
                  "estimated_revenue_currency", "estimated_revenue_model"]


def _export_rows(db, user, kind):
    tracked = list(db.scalars(select(TrackedApp).where(TrackedApp.org_id == user.org_id,
                                                       *( [TrackedApp.kind == kind] if kind else [] ))))
    ids = [t.app_id for t in tracked]
    est = estimates.load(db, ids)
    actual = download_summary(db, user.org_id, ids)
    moves = tracking.rank_moves(db, ids)
    inst = tracking.install_metrics_for(db, ids)
    from app import revenue_model as rm
    cal = rm.calibration(db, user.org_id)
    for t in tracked:
        a = t.app
        g = tracking.growth(list(a_snaps(db, a.id)))
        gm = g.get(a.metadata_country or "us") or next(iter(g.values()), {})
        e = (est.get(a.id) or {}).get("downloads_lifetime") or {}
        act = next((x for x in actual.get(a.id, []) if x["country"] == "ww"), None) or (actual.get(a.id) or [None])[0]
        best = min((m["rank"] for m in moves.get(a.id, [])), default=None)
        listing = getattr(a, "play_listing", None)
        yield [a.id, t.kind, a.store, a.external_id, a.name, a.publisher.name if a.publisher else "", a.primary_genre,
               a.rating, a.rating_count, listing.installs if listing else "", gm.get("ratings_delta_7d"),
               gm.get("ratings_delta_30d"), best, a.current_version, a.current_version_date,
               e.get("value"), e.get("lower"), e.get("upper"), e.get("confidence"), e.get("model_version"),
               (inst.get(a.id) or {}).get("last_day", {}).get("value"), (inst.get(a.id) or {}).get("last_7d", {}).get("value")
               if (inst.get(a.id) or {}).get("last_7d", {}).get("complete") else None,
               (inst.get(a.id) or {}).get("last_30d", {}).get("value") if (inst.get(a.id) or {}).get("last_30d", {}).get("complete") else None,
               (inst.get(a.id) or {}).get("counter"),
               act["value"] if act else None, act["days_covered"] if act else None,
               act.get("revenue_30d") if act else None, act.get("revenue_currency") if act else "",
               "user_import" if act else ""] + _rev_cols(rm.estimate_for(db, user.org_id, a, cal, inst.get(a.id)) if t.kind == "competitor" else None)


def a_snaps(db, app_id):
    from app.models import AppSnapshot
    since = dt.date.today() - dt.timedelta(days=40)
    return db.scalars(select(AppSnapshot).where(AppSnapshot.app_id == app_id, AppSnapshot.captured_on >= since))


@router.get("/export")
def export(kind: Optional[str] = Query(None, pattern="^(own|competitor)$"),
           format: str = Query("csv", pattern="^(csv|xlsx)$"), user: User = Depends(current_user),
           db: Session = Depends(get_db)):
    rows = list(_export_rows(db, user, kind))
    stamp = dt.date.today().isoformat()
    name = f"eshvyn-tracked-{kind or 'all'}-{stamp}"
    if format == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(EXPORT_COLUMNS)
        w.writerows(rows)
        return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                                 headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Tracked apps"
    ws.append(EXPORT_COLUMNS)
    for r in rows:
        ws.append([str(v) if isinstance(v, (dt.date, dt.datetime)) else v for v in r])
    ws2 = wb.create_sheet("Read me")
    for line in ["observed_* = public store listings collected by Eshvyn (no estimation).",
                 "estimated_* = Eshvyn ratings-ratio model v0, UNCALIBRATED, US App Store basis; blank for Play apps.",
                 "actual_* = your organization's imported first-party daily downloads; only filled when all 30 days exist.",
                 "Blank means the value is not available from any source we have; it is never zero-filled."]:
        ws2.append([line])
    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    return StreamingResponse(out, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'})


@router.get("/{app_id:int}/actuals")
def actuals(app_id: int, granularity: str = Query("day", pattern="^(day|week|month)$"), country: Optional[str] = None,
            user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Your imported first-party downloads/revenue by day, ISO week or month (any past period you imported)."""
    own = db.get(TrackedApp, (user.org_id, app_id))
    if not own or own.kind != "own":
        raise HTTPException(404, "Add this app to My Applications first.")
    q = select(OwnedDailyDownload).where(OwnedDailyDownload.org_id == user.org_id, OwnedDailyDownload.app_id == app_id)
    if country:
        q = q.where(OwnedDailyDownload.country == country.lower())
    rows = list(db.scalars(q.order_by(OwnedDailyDownload.day)))
    buckets: dict = {}
    for r in rows:
        if granularity == "day":
            key = r.day.isoformat()
        elif granularity == "week":
            y, w, _ = r.day.isocalendar()
            key = f"{y}-W{w:02d}"
        else:
            key = r.day.strftime("%Y-%m")
        b = buckets.setdefault(key, {"period": key, "downloads": 0, "revenue": 0.0, "days": set(), "revenue_days": set(),
                                     "currencies": set(), "countries": set()})
        b["downloads"] += r.downloads
        b["days"].add(r.day)
        b["countries"].add(r.country)
        if r.revenue is not None:
            b["revenue"] += r.revenue
            b["revenue_days"].add(r.day)
            b["currencies"].add(r.currency)
    out = []
    for b in buckets.values():
        cur = b["currencies"]
        out.append({"period": b["period"], "downloads": b["downloads"], "days_with_data": len(b["days"]),
                    "revenue": round(b["revenue"], 2) if b["revenue_days"] and len(cur) == 1 else None,
                    "revenue_currency": next(iter(cur)) if len(cur) == 1 else ("mixed" if cur else ""),
                    "revenue_days": len(b["revenue_days"]), "countries": sorted(b["countries"])})
    return {"data": out, "meta": {"granularity": granularity, "rows": len(rows),
            "first_day": rows[0].day.isoformat() if rows else None, "last_day": rows[-1].day.isoformat() if rows else None,
            "provenance": "first_party", "note": "Only days you imported are counted; missing days are not zero-filled. "
            "If countries overlap with a 'ww' total, filter by country to avoid double counting."}}


def _rev_cols(r):
    if not r or not r.get("available") or (r.get("last_7d") or {}).get("value") is None or not r["last_7d"].get("complete", True):
        return [None, None, None, (r or {}).get("currency") or "", (r or {}).get("model", "") if r and r.get("available") else ""]
    w = r["last_7d"]
    return [w["value"], w["low"], w["high"], r["currency"], r["model"]]
