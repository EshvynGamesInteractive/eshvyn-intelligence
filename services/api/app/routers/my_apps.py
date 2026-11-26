from __future__ import annotations

import csv
import datetime as dt
import io
import re

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import App, AuditLog, TrackedApp, OwnedDailyDownload, User, utcnow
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
        item = out.setdefault(r.app_id, {}).setdefault(r.country, {"sum": 0, "days": set()})
        item["sum"] += r.downloads
        item["days"].add(r.day)
    return {app_id: [{"country": cc, "value": v["sum"] if len(v["days"]) == 30 else None,
                     "observed_total": v["sum"], "days_covered": len(v["days"]), "days_required": 30,
                     "provenance": "first_party", "source": "user_import", "from": str(start), "to": str(end),
                     "reason": f"{len(v['days'])}/30 daily rows imported. Missing days are not treated as zero."}
                    for cc, v in countries.items()] for app_id, countries in out.items()}


@router.get("")
def list_apps(kind: str = Query("own", pattern="^(own|competitor)$"), user: User = Depends(current_user), db: Session = Depends(get_db)):
    tracked = list(db.scalars(select(TrackedApp).where(TrackedApp.org_id == user.org_id, TrackedApp.kind == kind)
                              .order_by(TrackedApp.added_at.desc())))
    ids = [t.app_id for t in tracked]
    est = estimates.load(db, ids)
    actual = download_summary(db, user.org_id, ids) if kind == "own" else {}
    return {"data": [{**app_row(t.app, est=est.get(t.app_id)), "tracked_kind": t.kind,
                      "actual_downloads_30d": actual.get(t.app_id, []), "added_at": t.added_at.isoformat()}
                     for t in tracked],
            "meta": {"kind": kind, "note": "Public app tracking does not connect or verify a developer account."}}


class TrackIn(BaseModel):
    kind: str = Field(default="own", pattern="^(own|competitor)$")


@router.post("/{app_id}")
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


@router.delete("/{app_id}")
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
    preview: bool = True


@router.post("/{app_id}/downloads/import")
def import_downloads(app_id: int, body: ImportIn, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    own = db.get(TrackedApp, (user.org_id, app_id))
    if not own or own.kind != "own":
        raise HTTPException(404, "Add this app to My Applications first.")
    reader = csv.DictReader(io.StringIO(body.csv.lstrip("\ufeff")))
    if not reader.fieldnames or not {"date", "country", "downloads"}.issubset(reader.fieldnames):
        raise HTTPException(422, "CSV needs date,country,downloads headers. Use YYYY-MM-DD, two-letter country (or ww), and a non-negative integer.")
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
        except (ValueError, TypeError, AttributeError):
            raise HTTPException(422, f"Invalid or duplicate row {i}. Use completed past dates, a country code and non-negative downloads.")
        seen.add((day, cc))
        parsed.append((day, cc, downloads))
    if not parsed:
        raise HTTPException(422, "CSV has no data rows.")
    summary = {"rows": len(parsed), "countries": sorted({cc for _, cc, _ in parsed}),
               "from": str(min(d for d, _, _ in parsed)), "to": str(max(d for d, _, _ in parsed)),
               "total": sum(n for _, _, n in parsed), "source": body.source}
    if body.preview:
        return {"preview": True, **summary}
    for day, cc, value in parsed:
        row = db.scalar(select(OwnedDailyDownload).where(OwnedDailyDownload.org_id == user.org_id,
                        OwnedDailyDownload.app_id == app_id, OwnedDailyDownload.day == day, OwnedDailyDownload.country == cc))
        if not row:
            row = OwnedDailyDownload(org_id=user.org_id, app_id=app_id, day=day, country=cc,
                                     downloads=value, source=body.source)
            db.add(row)
        else:
            row.downloads, row.source, row.imported_at = value, body.source, utcnow()
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="downloads.import", target=str(app_id), meta=summary))
    db.commit()
    return {"preview": False, **summary}
