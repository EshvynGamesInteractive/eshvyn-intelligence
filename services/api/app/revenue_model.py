"""Revenue estimate v0, calibrated on the organization's OWN imported revenue (private, org-scoped).

Method (transparent, documented in the UI):
  1. Calibration: for each of the org's own apps with imported downloads AND revenue over the last 90 days,
     revenue per install (RPI) = Σ revenue ÷ Σ downloads (worldwide rows, or all countries if no 'ww' rows).
  2. For a Google Play app, estimated revenue in a window = observed installs in that window
     (public install-counter delta) × RPI.
       - RPI = median of calibration apps in the same store category if any, else median of all calibration apps.
       - Range: min..max RPI across calibration apps; with a single calibration app, ×0.5 … ×2 (stated assumption).
  3. Backtest: with ≥2 calibration apps, leave-one-out predicts each own app's revenue from the others' RPI
     and reports the absolute percentage error, so you can see how far off the model is.

Limits: assumes competitors monetise like your apps (same genre). Ignores country mix, price tiers and
ad vs IAP split. Estimates are never stored globally: calibration data is private to your organization.
"""
from __future__ import annotations

import datetime as dt
from statistics import median
from typing import Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import App, AppSnapshot, OwnedDailyDownload, TrackedApp
from app import tracking

MODEL = "revenue-rpi-calibrated"
VERSION = "v0"
WINDOW_DAYS = 90


def calibration(db: Session, org_id: int) -> dict:
    since = dt.date.today() - dt.timedelta(days=WINDOW_DAYS)
    own_ids = [t.app_id for t in db.scalars(select(TrackedApp).where(TrackedApp.org_id == org_id, TrackedApp.kind == "own"))]
    rows = list(db.scalars(select(OwnedDailyDownload).where(
        OwnedDailyDownload.org_id == org_id, OwnedDailyDownload.app_id.in_(own_ids), OwnedDailyDownload.day >= since,
        OwnedDailyDownload.revenue.isnot(None))))
    by_app: Dict[int, List[OwnedDailyDownload]] = {}
    for r in rows:
        by_app.setdefault(r.app_id, []).append(r)
    apps, currencies = [], set()
    for app_id, rs in by_app.items():
        ww = [r for r in rs if r.country == "ww"]
        use = ww or rs   # avoid double counting when both 'ww' totals and country rows exist
        dl = sum(r.downloads for r in use)
        rev = sum(r.revenue or 0 for r in use)
        cur = {r.currency for r in use}
        if dl <= 0 or len(cur) != 1:
            continue
        currencies |= cur
        a = db.get(App, app_id)
        apps.append({"app_id": app_id, "name": a.name if a else str(app_id), "store": a.store if a else "",
                     "genre": a.primary_genre if a else "", "genre_id": a.primary_genre_id if a else None,
                     "downloads": dl, "revenue": round(rev, 2), "currency": next(iter(cur)),
                     "days": len({r.day for r in use}), "rpi": rev / dl})
    status = "ready" if apps and len(currencies) == 1 else ("mixed_currency" if len(currencies) > 1 else "needs_data")
    return {"model": f"{MODEL}:{VERSION}", "status": status, "apps": apps,
            "currency": next(iter(currencies)) if len(currencies) == 1 else None,
            "window_days": WINDOW_DAYS, "backtest": _backtest(apps) if status == "ready" else None,
            "message": {"needs_data": "Import revenue for at least one of your own apps (My Applications → Import downloads, "
                                      "CSV columns date,country,downloads,revenue,currency).",
                        "mixed_currency": "Calibration apps use different currencies; import revenue in one currency.",
                        "ready": ""}[status]}


def _backtest(apps: List[dict]) -> Optional[dict]:
    if len(apps) < 2:
        return {"available": False, "reason": "Needs revenue for at least 2 of your apps to measure error."}
    errors = []
    for a in apps:
        others = [x["rpi"] for x in apps if x is not a]
        pred = a["downloads"] * median(others)
        errors.append({"app": a["name"], "actual": a["revenue"], "predicted": round(pred, 2),
                       "abs_pct_error": round(abs(pred - a["revenue"]) / a["revenue"] * 100, 1) if a["revenue"] else None})
    errs = [e["abs_pct_error"] for e in errors if e["abs_pct_error"] is not None]
    return {"available": True, "leave_one_out": errors, "median_abs_pct_error": median(errs) if errs else None}


def _rpi_for(cal: dict, genre_id: Optional[str]) -> Optional[dict]:
    apps = cal["apps"]
    if not apps:
        return None
    same = [a["rpi"] for a in apps if genre_id and a["genre_id"] == genre_id]
    pool = same or [a["rpi"] for a in apps]
    all_rpi = [a["rpi"] for a in apps]
    mid = median(pool)
    lo, hi = (min(all_rpi), max(all_rpi)) if len(all_rpi) >= 2 else (mid * 0.5, mid * 2)
    return {"rpi": mid, "low": min(lo, mid), "high": max(hi, mid), "basis": "same category" if same else "all your apps",
            "calibration_apps": len(pool), "confidence": 0.35 if len(all_rpi) >= 3 else (0.25 if len(all_rpi) == 2 else 0.15)}


def estimate_for(db: Session, org_id: int, app: App, cal: Optional[dict] = None, installs: Optional[dict] = None) -> dict:
    cal = cal or calibration(db, org_id)
    base = {"provenance": "estimated", "model": cal["model"], "currency": cal["currency"]}
    if cal["status"] != "ready":
        return {**base, "available": False, "reason": cal["message"]}
    if app.store != "google_play":
        return {**base, "available": False, "reason": "App Store apps have no public install count to scale from."}
    if installs is None:
        snaps = list(db.scalars(select(AppSnapshot).where(AppSnapshot.app_id == app.id, AppSnapshot.max_installs.isnot(None))))
        installs = tracking.install_metrics(snaps)
    if not installs:
        return {**base, "available": False, "reason": "No install counter recorded yet; refresh the app."}
    r = _rpi_for(cal, app.primary_genre_id)
    out = {**base, "available": True, "rpi": round(r["rpi"], 4), "basis": r["basis"], "confidence": r["confidence"],
           "calibration_apps": r["calibration_apps"], "validation_status": "unvalidated" if not (cal["backtest"] or {}).get("available") else "backtested"}
    for key in ("last_day", "last_7d", "last_30d"):
        w = installs.get(key) or {}
        v = w.get("value")
        if v is None:
            out[key] = {"value": None, "reason": w.get("reason") or "Not enough install history yet"}
        else:
            out[key] = {"value": round(v * r["rpi"], 2), "low": round(v * r["low"], 2), "high": round(v * r["high"], 2),
                        "installs": v, "days_covered": w.get("days_covered", 1 if key == "last_day" else None),
                        "complete": w.get("complete", True)}
    return out
