"""Monetization Intelligence.

What is measured where:
  * Your games: revenue imported from your own reports (AdMob / ad-network reports, Play Console, App Store Connect,
    web-shop exports). Joined with your imported usage (DAU, sessions, play time, MAU) and downloads for ARPDAU,
    ARPU, revenue per download, ad revenue per session/minute, eCPM. Private to the organization; provenance first_party.
  * Competitors: AppGazers' published 30-day worldwide gross in-app spend and download bands (estimated, P10–P90),
    public store-listing facts (contains ads, in-app purchases, Play per-item price range, App Store top in-app
    purchases and subscriptions, price) and app-ads.txt ad-network accounts (observed).
  * Never estimated here: a competitor's ad revenue, eCPM, ARPDAU or web-store revenue. No public source has them.
Blank values mean unknown; missing days are never treated as zero.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import logging
import re
from collections import Counter, defaultdict
from statistics import median
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import (App, AppAdsScan, AppgazersEstimate, AppMonetization, AuditLog, OwnedDailyDownload,
                        OwnedRevenueDaily, OwnedUsageDaily, PlayListing, RankSnapshot, TrackedApp, User, utcnow)
from app.reference import COUNTRIES
from app.routers.usage_intel import day_totals, own_app
from app.security import current_user, require_role

log = logging.getLogger("eshvyn.monetization")
router = APIRouter(prefix="/api/monetization", tags=["monetization"])

STREAMS = ("iap", "subscription", "paid", "ads", "web")
STREAM_LABELS = {"iap": "In-app purchases", "subscription": "Subscriptions", "paid": "Paid downloads", "ads": "Advertising", "web": "Web store"}
PURCHASE_STREAMS = ("iap", "subscription", "web")
FIELDS = ("gross", "proceeds", "impressions", "transactions", "payers")
ALIASES = {
    "day": ("date", "day", "reportdate", "transactiondate", "orderchargeddate", "begindate", "startdate"),
    "country": ("country", "countrycode", "buyercountry", "countryofbuyer", "region", "countryorregion"),
    "stream": ("stream", "revenuetype", "producttype", "type", "revenuestream"),
    "network": ("network", "adnetwork", "adsource", "mediationnetwork", "demandsource"),
    "ad_format": ("adformat", "format", "adunittype", "adtype", "placementtype"),
    "currency": ("currency", "merchantcurrency", "currencyofproceeds", "currencycode", "customercurrency"),
    "gross": ("gross", "grossrevenue", "revenue", "sales", "customerprice", "chargedamount", "amount", "grosssales", "totalrevenue"),
    "proceeds": ("proceeds", "netrevenue", "developerproceeds", "estimatedearnings", "earnings", "netproceeds", "payout"),
    "impressions": ("impressions", "adimpressions", "matchedimpressions"),
    "transactions": ("transactions", "purchases", "units", "orders", "quantity"),
    "payers": ("payers", "payingusers", "buyers", "uniquebuyers", "uniquepayers", "purchasers"),
}
STREAM_VALUES = {
    "iap": ("iap", "inapp", "inapppurchase", "inapppurchases", "consumable", "nonconsumable", "managedproduct", "iapnonconsumable", "iapconsumable"),
    "subscription": ("subscription", "subscriptions", "sub", "autorenewable", "autorenewablesubscription", "autorenewsubscription"),
    "paid": ("paid", "paidapp", "app", "premium", "paiddownload", "paiddownloads"),
    "ads": ("ads", "ad", "advertising", "admob", "adrevenue"),
    "web": ("web", "webshop", "webstore", "direct", "websales"),
}
FORMATS = {"banner": ("banner", "adaptivebanner", "mrec"), "interstitial": ("interstitial", "fullscreen"),
           "rewarded": ("rewarded", "rewardedvideo", "rewardedinterstitial", "rewardedad"), "native": ("native", "nativeadvanced"),
           "app_open": ("appopen", "appopenad")}
COUNTRY_NAMES = {name.lower(): code for code, name, _ in COUNTRIES}
COUNTRY_NAMES.update({"usa": "us", "united states of america": "us", "uk": "gb", "korea": "kr", "republic of korea": "kr", "uae": "ae"})
WORLD = ("", "all", "total", "worldwide", "world", "global", "(not set)", "ww")
TEMPLATE = "date,country,stream,network,ad_format,currency,gross,proceeds,impressions,transactions,payers\n"
DATE_FORMATS = ("%Y-%m-%d", "%Y%m%d", "%m/%d/%Y", "%b %d, %Y", "%d %b %Y", "%Y/%m/%d")


def _key(h: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (h or "").lower())


def map_headers(fields: List[str]) -> tuple[Dict[str, str], Optional[str]]:
    """Recognize columns; a money column may carry its currency, as AdMob writes 'Estimated earnings (USD)'."""
    cols, header_currency = {}, None
    norm = {_key(f): f for f in fields}
    for target, names in ALIASES.items():
        for n in names:
            if n in norm:
                cols[target] = norm[n]
                break
            if target in ("gross", "proceeds"):
                hit = next((k for k in norm if len(k) == len(n) + 3 and k.startswith(n) and k[len(n):].isalpha()), None)
                if hit:
                    cols[target] = norm[hit]
                    header_currency = hit[len(n):].upper()
                    break
    return cols, header_currency


def _money(v: str) -> Optional[float]:
    v = (v or "").strip()
    if v in ("", "-", "—"):
        return None
    neg = v.startswith("(") and v.endswith(")")
    v = re.sub(r"[^\d.\-]", "", v.replace(",", ""))
    if not re.fullmatch(r"-?\d+(\.\d+)?", v):
        raise ValueError(v)
    x = float(v)
    if abs(x) > 1e12:
        raise ValueError(v)
    return -abs(x) if neg else x


def _count(v: str) -> Optional[int]:
    v = (v or "").strip().replace(",", "")
    if v in ("", "-", "—"):
        return None
    if not re.fullmatch(r"\d+(\.0+)?", v):
        raise ValueError(v)
    return int(float(v))


def _date(v: str) -> dt.date:
    v = (v or "").strip()
    try:
        return dt.date.fromisoformat(v[:10])
    except ValueError:
        pass
    for f in DATE_FORMATS:
        try:
            return dt.datetime.strptime(v, f).date()
        except ValueError:
            continue
    raise ValueError(v)


def _country(v: str) -> str:
    c = (v or "").strip().lower()
    if c in WORLD:
        return "ww"
    if re.fullmatch(r"[a-z]{2}", c):
        return c
    return COUNTRY_NAMES.get(c, "zz")   # names this list does not know stay in the total as "other countries"


def _choice(v: str, table: Dict[str, tuple], what: str) -> str:
    k = _key(v)
    for name, values in table.items():
        if k in values:
            return name
    raise ValueError(f"{what} '{v}'")


class RevenueImport(BaseModel):
    csv: str = Field(min_length=1, max_length=5_000_000)
    source: str = Field(default="AdMob report", min_length=2, max_length=100)
    stream: str = Field(default="ads", pattern="^(iap|subscription|paid|ads|web)$")   # used when the CSV has no stream column
    currency: str = Field(default="USD", pattern="^[A-Za-z]{3}$")                      # used when the CSV states none
    preview: bool = True


def parse_revenue_csv(text: str, default_stream: str = "ads", default_currency: str = "USD") -> tuple[List[dict], str]:
    """Rows summed per day, country, stream, network and format (exports are often per ad unit or per order)."""
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    if not reader.fieldnames:
        raise HTTPException(422, "CSV has no header row.")
    cols, header_currency = map_headers(reader.fieldnames)
    if "day" not in cols:
        raise HTTPException(422, "CSV needs a date column. Template: " + TEMPLATE.strip())
    if not any(k in cols for k in FIELDS):
        raise HTTPException(422, "No revenue columns recognized (gross, proceeds / estimated earnings, impressions...). Template: " + TEMPLATE.strip())
    today = dt.date.today()
    sums: Dict[tuple, dict] = {}
    currencies = set()
    for i, r in enumerate(reader, 2):
        if i > 200001:
            raise HTTPException(422, "Maximum 200,000 rows per import.")
        try:
            day = _date(r.get(cols["day"]) or "")
            if day >= today:
                raise ValueError("future")
            cc = _country(r.get(cols["country"], "")) if "country" in cols else "ww"
            stream = _choice(r.get(cols["stream"], ""), STREAM_VALUES, "stream") if "stream" in cols and (r.get(cols["stream"]) or "").strip() else default_stream
            network = (r.get(cols["network"]) or "").strip()[:60] if "network" in cols and stream == "ads" else ""
            fmt_raw = (r.get(cols["ad_format"]) or "").strip() if "ad_format" in cols and stream == "ads" else ""
            fmt = _choice(fmt_raw, FORMATS, "ad format") if fmt_raw else ""
            cur = ((r.get(cols["currency"]) or "").strip().upper() if "currency" in cols else "") or header_currency or default_currency.upper()
            if not re.fullmatch(r"[A-Z]{3}", cur):
                raise ValueError("currency")
            vals = {k: (_money(r.get(cols[k], "")) if k in ("gross", "proceeds") else _count(r.get(cols[k], ""))) if k in cols else None for k in FIELDS}
        except (ValueError, TypeError, AttributeError) as e:
            raise HTTPException(422, f"Invalid value in row {i} ({e}). Dates must be completed past days, money a number, counts whole numbers, "
                                     "stream one of iap / subscription / paid / ads / web, ad format banner / interstitial / rewarded / native / app open.")
        if all(v is None for v in vals.values()):
            continue
        currencies.add(cur)
        key = (day, cc, stream, network.lower(), fmt)
        row = sums.setdefault(key, {"day": day, "country": cc, "stream": stream, "network": network, "ad_format": fmt, **{k: None for k in FIELDS}})
        for k, v in vals.items():
            if v is not None:
                row[k] = (row[k] or 0) + v
    if len(currencies) > 1:
        raise HTTPException(422, f"This file mixes currencies ({', '.join(sorted(currencies))}). Export one currency, for example Play Console's "
                                 "'merchant currency' amounts or App Store Connect proceeds in your bank currency.")
    if not sums:
        raise HTTPException(422, "CSV has no revenue values.")
    rows = list(sums.values())
    for r in rows:
        for k in ("gross", "proceeds"):
            if r[k] is not None:
                r[k] = round(r[k], 6)
    return rows, (currencies.pop() if currencies else default_currency.upper())


@router.get("/template")
def template(_: User = Depends(current_user)):
    return {"csv": TEMPLATE, "streams": STREAM_LABELS, "aliases": {k: list(v) for k, v in ALIASES.items()},
            "notes": ["One currency per file. Leave country blank (or 'ww') for worldwide; country names or 2-letter codes both work.",
                      "gross = what players or advertisers paid; proceeds = what reached you after store or network fees. AdMob's "
                      "'Estimated earnings' is proceeds.",
                      "Rows with the same date, country, stream, network and format are added together, so per-ad-unit or per-order exports work.",
                      "Without a stream column, every row gets the stream you choose (AdMob → Advertising)."]}


@router.post("/{app_id:int}/import")
def import_revenue(app_id: int, body: RevenueImport, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    own_app(db, user, app_id)
    rows, currency = parse_revenue_csv(body.csv, body.stream, body.currency)
    filled = {k: sum(1 for r in rows if r[k] is not None) for k in FIELDS}
    summary = {"rows": len(rows), "from": str(min(r["day"] for r in rows)), "to": str(max(r["day"] for r in rows)), "currency": currency,
               "streams": sorted({r["stream"] for r in rows}), "countries": sorted({r["country"] for r in rows}),
               "networks": sorted({r["network"] for r in rows if r["network"]}), "formats": sorted({r["ad_format"] for r in rows if r["ad_format"]}),
               "columns": {k: v for k, v in filled.items() if v}, "source": body.source,
               "totals": {k: round(sum(r[k] or 0 for r in rows), 2) for k in ("gross", "proceeds") if filled[k]}}
    if body.preview:
        return {"preview": True, **summary, "sample": [{**r, "day": str(r["day"])} for r in rows[:5]]}
    existing = {(r.day, r.country, r.stream, r.network.lower(), r.ad_format): r for r in db.scalars(select(OwnedRevenueDaily).where(
        OwnedRevenueDaily.org_id == user.org_id, OwnedRevenueDaily.app_id == app_id,
        OwnedRevenueDaily.day.between(min(r["day"] for r in rows), max(r["day"] for r in rows))))}
    new = updated = 0
    for r in rows:
        row = existing.get((r["day"], r["country"], r["stream"], r["network"].lower(), r["ad_format"]))
        if row is None:
            row = OwnedRevenueDaily(org_id=user.org_id, app_id=app_id, day=r["day"], country=r["country"], stream=r["stream"],
                                    network=r["network"], ad_format=r["ad_format"])
            db.add(row)
            new += 1
        else:
            updated += 1
        for k in FIELDS:   # a re-import replaces the values it supplies; omitted columns keep earlier values
            if r[k] is not None:
                setattr(row, k, r[k])
        row.currency, row.source, row.imported_at = currency, body.source, utcnow()
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="revenue.import", target=str(app_id), meta={**summary, "new": new, "updated": updated}))
    db.commit()
    return {"preview": False, **summary, "new": new, "updated": updated}


@router.delete("/{app_id:int}/data")
def clear_revenue(app_id: int, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    own_app(db, user, app_id)
    n = db.execute(delete(OwnedRevenueDaily).where(OwnedRevenueDaily.org_id == user.org_id, OwnedRevenueDaily.app_id == app_id)).rowcount
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="revenue.clear", target=str(app_id), meta={"rows": n}))
    db.commit()
    return {"deleted": n}


@router.get("/apps")
def revenue_apps(user: User = Depends(current_user), db: Session = Depends(get_db)):
    tracked = db.scalars(select(TrackedApp).where(TrackedApp.org_id == user.org_id, TrackedApp.kind == "own")).all()
    cov = {a: (n, lo, hi) for a, n, lo, hi in db.execute(
        select(OwnedRevenueDaily.app_id, func.count(), func.min(OwnedRevenueDaily.day), func.max(OwnedRevenueDaily.day))
        .where(OwnedRevenueDaily.org_id == user.org_id).group_by(OwnedRevenueDaily.app_id))}
    usage = {a for (a,) in db.execute(select(OwnedUsageDaily.app_id).where(OwnedUsageDaily.org_id == user.org_id).distinct())}
    return {"data": [{"id": t.app_id, "name": t.app.name, "store": t.app.store, "icon_url": t.app.icon_url,
                      "rows": cov.get(t.app_id, (0,))[0], "from": str(cov[t.app_id][1]) if t.app_id in cov else None,
                      "to": str(cov[t.app_id][2]) if t.app_id in cov else None, "has_usage": t.app_id in usage} for t in tracked]}


# ------------------------------------------------------------------ first-party metrics
def _div(a, b, scale=1.0, digits=4):
    return round(a / b * scale, digits) if a is not None and b else None


def revenue_of(r: OwnedRevenueDaily) -> Optional[float]:
    """Revenue = gross where the report gave it, otherwise proceeds (ad networks report only what you earn)."""
    return r.gross if r.gross is not None else r.proceeds


def _scope(rows: List[OwnedRevenueDaily]) -> List[OwnedRevenueDaily]:
    """Per day and stream: the worldwide rows when supplied, otherwise the country rows (no double counting)."""
    groups = defaultdict(list)
    for r in rows:
        groups[(r.day, r.stream)].append(r)
    out = []
    for rs in groups.values():
        ww = [r for r in rs if r.country == "ww"]
        out += ww or rs
    return out


def _download_days(db: Session, org_id: int, app_id: int, cc: str) -> Dict[dt.date, int]:
    rows = db.scalars(select(OwnedDailyDownload).where(OwnedDailyDownload.org_id == org_id, OwnedDailyDownload.app_id == app_id)).all()
    by = defaultdict(list)
    for r in rows:
        if not cc or r.country.lower() == cc:
            by[r.day].append(r)
    out = {}
    for d, rs in by.items():
        ww = [r for r in rs if r.country.lower() in ("ww", "")]
        out[d] = sum(r.downloads for r in (ww or rs))
    return out


def _breakdown(rows: List[OwnedRevenueDaily], key) -> List[dict]:
    agg = defaultdict(lambda: {"revenue": 0.0, "proceeds": None, "impressions": None, "rev_with_impr": 0.0, "days": set()})
    for r in rows:
        v = revenue_of(r)
        if v is None and r.impressions is None:
            continue
        a = agg[key(r)]
        a["revenue"] += v or 0
        if r.proceeds is not None:
            a["proceeds"] = (a["proceeds"] or 0) + r.proceeds
        if r.impressions is not None:
            a["impressions"] = (a["impressions"] or 0) + r.impressions
            a["rev_with_impr"] += v or 0
        a["days"].add(r.day)
    total = sum(a["revenue"] for a in agg.values())
    return sorted([{"key": k or "unspecified", "revenue": round(a["revenue"], 2), "proceeds": round(a["proceeds"], 2) if a["proceeds"] is not None else None,
                    "impressions": a["impressions"], "ecpm": _div(a["rev_with_impr"], a["impressions"], 1000, 3),
                    "share_pct": _div(a["revenue"], total, 100, 2), "days": len(a["days"])} for k, a in agg.items()], key=lambda x: -x["revenue"])


@router.get("/{app_id:int}/metrics")
def metrics(app_id: int, start: Optional[dt.date] = None, end: Optional[dt.date] = None, country: str = "", currency: str = "",
            user: User = Depends(current_user), db: Session = Depends(get_db)):
    app = own_app(db, user, app_id)
    q = select(OwnedRevenueDaily).where(OwnedRevenueDaily.org_id == user.org_id, OwnedRevenueDaily.app_id == app_id)
    if start:
        q = q.where(OwnedRevenueDaily.day >= start)
    if end:
        q = q.where(OwnedRevenueDaily.day <= end)
    all_rows = db.scalars(q.order_by(OwnedRevenueDaily.day)).all()
    by_cur = Counter()
    for r in all_rows:
        by_cur[r.currency] += abs(revenue_of(r) or 0) or 1
    cur = (currency or "").upper() or (by_cur.most_common(1)[0][0] if by_cur else "USD")
    rows = [r for r in all_rows if r.currency == cur]
    cc = country.lower().strip()
    scoped = [r for r in rows if r.country == cc] if cc else _scope(rows)

    uq = select(OwnedUsageDaily).where(OwnedUsageDaily.org_id == user.org_id, OwnedUsageDaily.app_id == app_id)
    if start:
        uq = uq.where(OwnedUsageDaily.day >= start)
    if end:
        uq = uq.where(OwnedUsageDaily.day <= end)
    urows = db.scalars(uq).all()
    usage = day_totals([u for u in urows if u.country == cc] if cc else urows)
    downloads = _download_days(db, user.org_id, app_id, cc)

    days: Dict[dt.date, dict] = defaultdict(lambda: {**{s: None for s in STREAMS}, "revenue": None, "gross": None, "proceeds": None,
                                                     "impressions": None, "ads_with_impr": None, "payers": None, "transactions": None,
                                                     "fee_gross": None, "fee_proceeds": None})
    for r in scoped:
        d = days[r.day]
        v = revenue_of(r)
        if v is not None:
            d[r.stream] = (d[r.stream] or 0) + v
            d["revenue"] = (d["revenue"] or 0) + v
        for k in ("gross", "proceeds", "transactions"):
            if getattr(r, k) is not None:
                d[k] = (d[k] or 0) + getattr(r, k)
        if r.gross is not None and r.proceeds is not None:   # fees only where the report gave both amounts
            d["fee_gross"] = (d["fee_gross"] or 0) + r.gross
            d["fee_proceeds"] = (d["fee_proceeds"] or 0) + r.proceeds
        if r.stream in PURCHASE_STREAMS and r.payers is not None:
            d["payers"] = (d["payers"] or 0) + r.payers
        if r.stream == "ads" and r.impressions is not None:
            d["impressions"] = (d["impressions"] or 0) + r.impressions
            d["ads_with_impr"] = (d["ads_with_impr"] or 0) + (v or 0)

    series = []
    for day in sorted(days):
        d, u = days[day], usage.get(day, {})
        dau, sessions, playtime = u.get("dau"), u.get("sessions"), u.get("playtime_seconds")
        purchases = sum(d[s] for s in PURCHASE_STREAMS if d[s] is not None) if any(d[s] is not None for s in PURCHASE_STREAMS) else None
        series.append({"date": str(day), **{k: (round(v, 4) if isinstance(v, float) else v) for k, v in d.items() if k not in ("ads_with_impr", "fee_gross", "fee_proceeds")},
                       "dau": dau, "mau": u.get("mau"), "sessions": sessions, "downloads": downloads.get(day),
                       "arpdau": _div(d["revenue"], dau), "ad_arpdau": _div(d["ads"], dau), "purchase_arpdau": _div(purchases, dau),
                       "ad_per_session": _div(d["ads"], sessions), "ad_per_minute": _div(d["ads"], playtime, 60),
                       "impressions_per_dau": _div(d["impressions"], dau, 1, 2), "ecpm": _div(d["ads_with_impr"], d["impressions"], 1000, 3),
                       "arppu": _div(purchases, d["payers"], 1, 3), "payer_rate": _div(d["payers"], dau, 100, 3),
                       "rpd": _div(d["revenue"], downloads.get(day), 1, 4), "fees": round(d["fee_gross"] - d["fee_proceeds"], 4)
                       if d["fee_gross"] is not None else None, "fee_gross": d["fee_gross"]})

    def tot(k, rows_=series):
        xs = [x[k] for x in rows_ if x.get(k) is not None]
        return round(sum(xs), 2) if xs else None

    def paired(num, den, scale=1.0, digits=4):
        """Ratio over the days that have both values, so days without usage data don't dilute it."""
        both = [x for x in series if x.get(num) is not None and x.get(den)]
        return _div(sum(x[num] for x in both), sum(x[den] for x in both), scale, digits) if both else None

    ads_impr = sum(days[d]["ads_with_impr"] or 0 for d in days)
    impr = tot("impressions")
    for x in series:
        x["purchases"] = sum(x[s] for s in PURCHASE_STREAMS if x[s] is not None) if any(x[s] is not None for s in PURCHASE_STREAMS) else None
    summary = {"revenue": tot("revenue"), "gross": tot("gross"), "proceeds": tot("proceeds"), "fees": tot("fees"),
               **{s: tot(s) for s in STREAMS}, "impressions": impr, "transactions": tot("transactions"), "payers_daily_sum": tot("payers"),
               "arpdau": paired("revenue", "dau"), "ad_arpdau": paired("ads", "dau"), "purchase_arpdau": paired("purchases", "dau"),
               "ad_per_session": paired("ads", "sessions"),
               "ad_per_minute": _div(sum(x["ads"] for x in series if x["ads"] is not None and usage.get(dt.date.fromisoformat(x["date"]), {}).get("playtime_seconds")),
                                     sum(usage[dt.date.fromisoformat(x["date"])]["playtime_seconds"] for x in series
                                         if x["ads"] is not None and usage.get(dt.date.fromisoformat(x["date"]), {}).get("playtime_seconds")), 60),
               "impressions_per_dau": paired("impressions", "dau", 1, 2), "ecpm": _div(ads_impr, impr, 1000, 3),
               "arppu": paired("purchases", "payers", 1, 3), "payer_rate": paired("payers", "dau", 100, 3),
               "rpd": paired("revenue", "downloads"), "days_with_revenue": sum(1 for x in series if x["revenue"] is not None),
               "days_with_usage": sum(1 for x in series if x["dau"] is not None),
               "fee_rate_pct": _div(tot("fees"), tot("fee_gross"), 100, 2),
               "last_day": series[-1]["date"] if series else None}
    summary["mix"] = [{"stream": s, "label": STREAM_LABELS[s], "revenue": summary[s], "share_pct": _div(summary[s], summary["revenue"], 100, 2)}
                      for s in STREAMS if summary[s]]

    months = defaultdict(lambda: {"revenue": 0.0, "days": 0, "dau": [], "mau": None, "mau_day": None, "downloads": 0})
    for x in series:
        m = months[x["date"][:7]]
        if x["revenue"] is not None:
            m["revenue"] += x["revenue"]
            m["days"] += 1
        if x["dau"] is not None:
            m["dau"].append(x["dau"])
        if x["downloads"] is not None:
            m["downloads"] += x["downloads"]
    for day, u in usage.items():   # ARPU uses the month's latest reported MAU
        k = str(day)[:7]
        if u.get("mau") and k in months and (months[k]["mau_day"] is None or day > months[k]["mau_day"]):
            months[k]["mau"], months[k]["mau_day"] = u["mau"], day
    by_month = [{"month": k, "revenue": round(m["revenue"], 2), "days_with_revenue": m["days"], "mau": m["mau"],
                 "arpu": _div(m["revenue"], m["mau"], 1, 4), "avg_dau": round(sum(m["dau"]) / len(m["dau"]), 1) if m["dau"] else None,
                 "downloads": m["downloads"] or None} for k, m in sorted(months.items())]

    ads_rows = [r for r in scoped if r.stream == "ads"]
    geo_rows = [r for r in rows if r.country != "ww"]
    return {"app": {"id": app.id, "name": app.name, "icon_url": app.icon_url, "store": app.store}, "currency": cur,
            "other_currencies": sorted(c for c in by_cur if c != cur), "series": series, "summary": summary, "by_month": by_month,
            "by_network": _breakdown(ads_rows, lambda r: r.network),
            "by_format": _breakdown(ads_rows, lambda r: r.ad_format),
            "by_country": _breakdown(geo_rows, lambda r: r.country.upper() if r.country != "zz" else "Other countries"),
            "by_country_ads": _breakdown([r for r in geo_rows if r.stream == "ads"], lambda r: r.country.upper() if r.country != "zz" else "Other countries"),
            "countries": sorted({r.country for r in rows if r.country not in ("ww",)}), "sources": sorted({r.source for r in rows}),
            "meta": {"provenance": "first_party", "country": cc or "all",
                     "note": "Imported from your own reports. Revenue = gross where your report gave it, otherwise proceeds. Missing days are unknown, not zero. "
                             "Per-user metrics use only days that have both revenue and your imported usage."}}


# ------------------------------------------------------------------ public market and competitors
GAME_CATS = {"google_play": "GAME", "ios": "6014"}


def latest_chart(db: Session, store: str, country: str, chart: str, limit: int = 100) -> tuple[Optional[dt.datetime], List[tuple[int, App]]]:
    hour = db.scalar(select(func.max(RankSnapshot.captured_hour)).where(RankSnapshot.store == store, RankSnapshot.country == country,
                                                                       RankSnapshot.category_id == GAME_CATS[store], RankSnapshot.chart == chart))
    if not hour:
        return None, []
    rows = db.execute(select(RankSnapshot.rank, App).join(App, App.id == RankSnapshot.app_id).where(
        RankSnapshot.store == store, RankSnapshot.country == country, RankSnapshot.category_id == GAME_CATS[store],
        RankSnapshot.chart == chart, RankSnapshot.captured_hour == hour).order_by(RankSnapshot.rank).limit(limit)).all()
    return hour, [(r, a) for r, a in rows]


def model_of(f: Optional[AppMonetization], app: App) -> str:
    """Business model from listing facts. Apple doesn't publish 'contains ads', so App Store games are split by IAP only."""
    if app.price:
        return "paid"
    if f is None or f.status != "ok":
        return "unknown"
    if app.store == "ios":
        return "iap" if f.has_iap else "no_iap"
    if f.contains_ads and f.has_iap:
        return "hybrid"
    if f.has_iap:
        return "iap_only"
    if f.contains_ads:
        return "ads_only"
    return "neither"


MODEL_LABELS = {"hybrid": "Ads + in-app purchases", "iap_only": "In-app purchases only", "ads_only": "Ads only", "neither": "No ads or IAP",
                "paid": "Paid download", "iap": "Has in-app purchases (ads not published)", "no_iap": "No in-app purchases (ads not published)",
                "unknown": "Not checked yet"}


def _facts(db: Session, ids: List[int]) -> Dict[int, AppMonetization]:
    return {f.app_id: f for f in db.scalars(select(AppMonetization).where(AppMonetization.app_id.in_(ids)))} if ids else {}


def _ag(db: Session, ids: List[int]) -> Dict[int, AppgazersEstimate]:
    return {e.app_id: e for e in db.scalars(select(AppgazersEstimate).where(AppgazersEstimate.app_id.in_(ids)))} if ids else {}


def _ag_dict(e: Optional[AppgazersEstimate]) -> Optional[dict]:
    if e is None:
        return None
    return {"status": e.status, "revenue_low": e.revenue_low, "revenue_mid": e.revenue_mid, "revenue_high": e.revenue_high,
            "revenue_display": e.revenue_display, "downloads_mid": e.downloads_mid, "downloads_display": e.downloads_display,
            "rpd": _div(e.revenue_mid, e.downloads_mid, 1, 4) if e.status == "estimated" else None,
            "period": e.period_label, "updated_on": e.updated_on, "source_url": e.source_url}


def _fact_dict(f: Optional[AppMonetization]) -> Optional[dict]:
    if f is None:
        return None
    return {"contains_ads": f.contains_ads, "has_iap": f.has_iap, "iap_range": f.iap_range, "top_iaps": f.top_iaps or [],
            "has_subscription": f.has_subscription, "price_text": f.price_text, "status": f.status, "fetched_at": f.fetched_at.isoformat() + "Z"}


def app_brief(a: App, f, e, rank=None) -> dict:
    return {"id": a.id, "name": a.name, "icon_url": a.icon_url, "store": a.store, "genre": a.primary_genre, "price": a.price, "currency": a.currency,
            "publisher": a.publisher.name if a.publisher else "", "rank": rank, "model": model_of(f, a), "facts": _fact_dict(f), "estimate": _ag_dict(e),
            "installs": a.play_listing.min_installs if a.store == "google_play" and a.play_listing else None}


@router.get("/market")
def market(store: str = Query("google_play", pattern="^(google_play|ios)$"), country: str = Query("pk", pattern="^[a-z]{2}$"),
           chart: str = Query("grossing", pattern="^(free|paid|grossing)$"), limit: int = Query(100, ge=10, le=200),
           _: User = Depends(current_user), db: Session = Depends(get_db)):
    """One top chart with each game's listing facts and AppGazers band, plus the business-model mix of free + grossing charts."""
    hour, rows = latest_chart(db, store, country, chart, limit)
    ids = [a.id for _, a in rows]
    facts, ests = _facts(db, ids), _ag(db, ids)
    games = [app_brief(a, facts.get(a.id), ests.get(a.id), r) for r, a in rows]

    mix_ids: Dict[int, App] = {}
    for ch in ("free", "grossing"):
        for _, a in latest_chart(db, store, country, ch, 100)[1]:
            mix_ids[a.id] = a
    mf = _facts(db, list(mix_ids))
    models = Counter(model_of(mf.get(i), a) for i, a in mix_ids.items())
    by_genre = defaultdict(Counter)
    for i, a in mix_ids.items():
        by_genre[a.primary_genre or "Unknown"][model_of(mf.get(i), a)] += 1
    checked = sum(v for k, v in models.items() if k != "unknown")
    ads_known = [mf[i] for i in mix_ids if i in mf and mf[i].status == "ok" and mf[i].contains_ads is not None]
    estimated = [g["estimate"] for g in games if g["estimate"] and g["estimate"]["status"] == "estimated"]
    return {"store": store, "country": country, "chart": chart, "captured_at": hour.isoformat() + "Z" if hour else None, "games": games,
            "mix": {"games": len(mix_ids), "checked": checked,
                    "models": [{"model": k, "label": MODEL_LABELS[k], "games": v, "share_pct": _div(v, checked, 100, 1) if k != "unknown" else None}
                               for k, v in models.most_common()],
                    "contains_ads_pct": _div(sum(1 for f in ads_known if f.contains_ads), len(ads_known), 100, 1) if ads_known else None,
                    "has_iap_pct": _div(sum(1 for i in mix_ids if i in mf and mf[i].has_iap), sum(1 for i in mix_ids if i in mf and mf[i].status == "ok"), 100, 1),
                    "by_genre": sorted([{"genre": g, "games": sum(c.values()), **{k: c.get(k, 0) for k in MODEL_LABELS}} for g, c in by_genre.items()],
                                       key=lambda x: -x["games"])},
            "estimates": {"games_estimated": len(estimated), "total_mid": round(sum(e["revenue_mid"] or 0 for e in estimated), 0) if estimated else None,
                          "median_mid": median([e["revenue_mid"] for e in estimated if e["revenue_mid"] is not None]) if estimated else None},
            "meta": {"facts_source": "Public store listings (Google Play web client, App Store catalog); observed",
                     "estimate_source": "AppGazers public app reports: modeled 30-day worldwide gross in-app spend, P10–P90 band; estimated",
                     "note": "Apple does not publish whether a game contains ads. AppGazers covers in-app spend only, not ad revenue."}}


@router.get("/competitors")
def competitors(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Your games and tracked competitors: AppGazers bands, listing facts, ad networks (app-ads.txt), your actual last 30 days."""
    tracked = db.scalars(select(TrackedApp).where(TrackedApp.org_id == user.org_id)).all()
    ids = [t.app_id for t in tracked]
    facts, ests = _facts(db, ids), _ag(db, ids)
    scans = {s.publisher_id: s for s in db.scalars(select(AppAdsScan).where(
        AppAdsScan.publisher_id.in_([t.app.publisher_id for t in tracked if t.app.publisher_id])))} if tracked else {}
    out = []
    for t in tracked:
        a = t.app
        row = app_brief(a, facts.get(a.id), ests.get(a.id))
        s = scans.get(a.publisher_id)
        row["kind"] = t.kind
        row["ad_networks"] = [n.get("name") or n.get("key") for n in (s.summary or {}).get("networks", []) if n.get("kind") != "other"][:12] if s and s.state == "ok" else None
        row["actual_30d"] = None
        if t.kind == "own":
            last = db.scalar(select(func.max(OwnedRevenueDaily.day)).where(OwnedRevenueDaily.org_id == user.org_id, OwnedRevenueDaily.app_id == a.id))
            if last:
                rs = db.scalars(select(OwnedRevenueDaily).where(OwnedRevenueDaily.org_id == user.org_id, OwnedRevenueDaily.app_id == a.id,
                                                                OwnedRevenueDaily.day > last - dt.timedelta(days=30))).all()
                cur = Counter(r.currency for r in rs).most_common(1)[0][0]
                scoped = _scope([r for r in rs if r.currency == cur])
                purchases = sum(revenue_of(r) or 0 for r in scoped if r.stream in ("iap", "subscription"))
                row["actual_30d"] = {"to": str(last), "currency": cur, "revenue": round(sum(revenue_of(r) or 0 for r in scoped), 2),
                                     "in_app": round(purchases, 2), "ads": round(sum(revenue_of(r) or 0 for r in scoped if r.stream == "ads"), 2),
                                     "days": len({r.day for r in scoped})}
        out.append(row)
    return {"data": out, "meta": {"estimate_source": "AppGazers: modeled 30-day worldwide gross in-app spend (P10–P90), estimated",
                                  "note": "Your actual = sum of your imported revenue for the 30 days up to your latest imported day."}}


@router.get("/ad-networks")
def ad_networks(store: str = Query("google_play", pattern="^(google_play|ios)$"), country: str = Query("pk", pattern="^[a-z]{2}$"),
                _: User = Depends(current_user), db: Session = Depends(get_db)):
    """Which ad networks the studios behind today's top free + grossing games hold DIRECT accounts with (app-ads.txt)."""
    pubs: Dict[int, List[str]] = defaultdict(list)
    for ch in ("free", "grossing"):
        for _, a in latest_chart(db, store, country, ch, 100)[1]:
            if a.publisher_id and a.name not in pubs[a.publisher_id]:
                pubs[a.publisher_id].append(a.name)
    scans = db.scalars(select(AppAdsScan).where(AppAdsScan.publisher_id.in_(list(pubs)))).all() if pubs else []
    ok = [s for s in scans if s.state == "ok"]
    counts, examples = Counter(), defaultdict(list)
    for s in ok:
        for n in (s.summary or {}).get("networks", []):
            if n.get("kind") == "other" or not n.get("direct_count"):
                continue
            name = n.get("name") or n.get("key")
            counts[name] += 1
            if len(examples[name]) < 4:
                examples[name] += pubs[s.publisher_id][:1]
    return {"studios": len(pubs), "scanned": len(scans), "with_file": len(ok),
            "networks": [{"network": k, "studios": v, "share_pct": _div(v, len(ok), 100, 1), "examples": examples[k]} for k, v in counts.most_common(40)],
            "states": dict(Counter(s.state for s in scans)),
            "meta": {"source": "app-ads.txt on each studio's website (IAB spec), DIRECT lines; observed",
                     "note": "A DIRECT line means the studio has an account with that network. It does not say how much revenue flows through it."}}


# ------------------------------------------------------------------ collecting public monetization facts
def _targets(db: Session, limit: int) -> List[App]:
    ids: Dict[int, None] = {}
    for (aid,) in db.execute(select(TrackedApp.app_id).distinct()):
        ids[aid] = None
    for store in ("google_play", "ios"):
        for cc in ("pk", "us"):
            for ch in ("grossing", "free", "paid"):
                for _, a in latest_chart(db, store, cc, ch, 100)[1]:
                    ids[a.id] = None
    if not ids:
        return []
    fetched = {f.app_id: f.fetched_at for f in db.scalars(select(AppMonetization).where(AppMonetization.app_id.in_(list(ids))))}
    stale = utcnow() - dt.timedelta(days=7)
    order = [i for i in ids if i not in fetched] + sorted((i for i in ids if i in fetched and fetched[i] < stale), key=lambda i: fetched[i])
    return list(db.scalars(select(App).where(App.id.in_(order[:limit])))) if order else []


def _save(db: Session, a: App, **kw):
    f = db.get(AppMonetization, a.id) or AppMonetization(app_id=a.id, store=a.store)
    for k, v in kw.items():
        setattr(f, k, v)
    f.fetched_at = utcnow()
    db.merge(f)


def refresh_facts(db: Session, limit: int = 200, play_briefs=None, appstore_details=None) -> dict:
    """Daily step: listing facts for tracked apps and today's top game charts, missing first, then older than 7 days."""
    from app import store_details as sd
    play_briefs = play_briefs or sd.play_briefs
    appstore_details = appstore_details or sd.appstore_details
    apps = _targets(db, limit)
    out = {"play": 0, "ios": 0, "unavailable": 0, "errors": 0}
    play = [a for a in apps if a.store == "google_play"]
    if play:
        try:
            briefs = play_briefs([a.external_id for a in play], "us")
        except Exception as e:   # one failed batch must not stop the App Store part
            log.warning("play briefs failed: %s", e)
            briefs, out["errors"] = {}, out["errors"] + 1
        for a in play:
            b = briefs.get(a.external_id)
            if b:
                _save(db, a, contains_ads=b.get("contains_ads"), has_iap=b.get("has_iap"), iap_range=(b.get("iap_range") or "")[:120],
                      top_iaps=[], has_subscription=None, price_text="Free" if not a.price else f"{a.price} {a.currency}".strip(), country="us", status="ok")
                out["play"] += 1
            elif briefs:
                _save(db, a, status="unavailable", country="us", iap_range="", top_iaps=[], price_text="")
                out["unavailable"] += 1
    for a in (x for x in apps if x.store == "ios"):
        try:
            d = appstore_details(a.external_id, "us")
        except Exception as e:
            log.info("app store details failed for %s: %s", a.external_id, e)
            out["errors"] += 1
            continue
        if not d.get("available"):
            _save(db, a, status="unavailable", country="us", iap_range="", top_iaps=[], price_text="")
            out["unavailable"] += 1
            continue
        m = d.get("monetization") or {}
        iaps = [i for i in (m.get("top_iaps") or []) if i.get("name")][:10]
        _save(db, a, contains_ads=None, has_iap=m.get("has_iap"), iap_range="", top_iaps=iaps,
              has_subscription=any(i.get("subscription") for i in iaps) if iaps else (False if m.get("has_iap") is False else None),
              price_text=(m.get("price_text") or "")[:40], country="us", status="ok")
        out["ios"] += 1
    db.commit()
    return out


@router.post("/facts/refresh")
def refresh_facts_now(limit: int = Query(60, ge=1, le=200), _: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    return refresh_facts(db, limit)


@router.get("/facts/status")
def facts_status(_: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.execute(select(AppMonetization.store, AppMonetization.status, func.count(), func.max(AppMonetization.fetched_at))
                      .group_by(AppMonetization.store, AppMonetization.status)).all()
    return {"data": [{"store": s, "status": st, "apps": n, "latest": t.isoformat() + "Z" if t else None} for s, st, n, t in rows]}
