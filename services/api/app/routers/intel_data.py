"""First-party datasets for Web, Audience and Retail Media intelligence, plus public Tranco ranks for websites.

What is measured where:
  * web: the organization's own web analytics exports (GA4, Plausible, Matomo, Search Console...). Visits, users,
    channels, referrers, devices, countries, landing pages and conversions of the sites they own.
  * audience: breakdown exports (GA4/Firebase demographics & interests, Play Console, attribution tools, ad platform
    audience reports). Long format: one row per date, property, dimension, segment.
  * retail: retail media reports the organization receives (Amazon Ads, Walmart Connect, Instacart, Noon, Daraz...).
  * Competitor websites: only the public Tranco top-sites rank (https://tranco-list.eu). Visits of sites you do
    not own are never estimated.
Blank metrics stay unknown; missing days are never zero. Re-importing the same date + dimensions replaces that row.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
import math
import re
from collections import defaultdict
from typing import Dict, List, Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import App, AuditLog, IntelRecord, OwnedUsageDaily, TrackedApp, TrackedWebsite, User, utcnow
from app.security import current_user, require_role

router = APIRouter(prefix="/api/intel", tags=["web-audience-retail"])

AI_DOMAINS = {
    "ChatGPT": ("chatgpt.com", "chat.openai.com", "openai.com"),
    "Perplexity": ("perplexity.ai",),
    "Gemini": ("gemini.google.com", "bard.google.com"),
    "Copilot": ("copilot.microsoft.com", "bing.com/chat", "copilot.cloud.microsoft"),
    "Claude": ("claude.ai",),
    "DeepSeek": ("deepseek.com", "chat.deepseek.com"),
    "Meta AI": ("meta.ai",),
    "Grok": ("grok.com", "x.ai"),
    "Mistral Le Chat": ("chat.mistral.ai",),
    "You.com": ("you.com",),
}


def ai_platform(source: str) -> Optional[str]:
    s = (source or "").lower()
    if not s:
        return None
    for name, domains in AI_DOMAINS.items():
        if any(d in s for d in domains):
            return name
    return None


# dimension/metric specs per dataset: aliases are matched case-insensitively with non-alphanumerics removed.
SPECS = {
    "web": {
        "required": ("date", "site"),
        "dims": {
            "site": ("site", "hostname", "domain", "property", "website", "streamname"),
            "channel": ("channel", "defaultchannelgroup", "sessiondefaultchannelgroup", "channelgroup", "medium", "sessionmedium"),
            "source": ("source", "sessionsource", "referrer", "referringdomain", "sessionsourcemedium", "sourcemedium"),
            "device": ("device", "devicecategory", "devicetype"),
            "country": ("country", "countrycode", "countryid"),
            "landing_page": ("landingpage", "landingpageplusquerystring", "page", "entrypage", "pagepath"),
        },
        "metrics": {
            "visits": ("visits", "sessions", "totalsessions"),
            "users": ("users", "totalusers", "activeusers", "uniquevisitors", "visitors"),
            "new_users": ("newusers",),
            "pageviews": ("pageviews", "views", "screenpageviews"),
            "engaged_sessions": ("engagedsessions",),
            "conversions": ("conversions", "keyevents", "goalcompletions", "goals"),
        },
        "money": {},
        "template": "date,site,channel,source,device,country,landing_page,visits,users,new_users,pageviews,engaged_sessions,conversions\n",
    },
    "audience": {
        "required": ("date", "property", "dimension", "segment"),
        "dims": {
            "property": ("property", "app", "appname", "site", "game"),
            "dimension": ("dimension", "breakdown", "type"),
            "segment": ("segment", "value", "bucket", "label"),
        },
        "metrics": {
            "users": ("users", "totalusers", "activeusers"),
            "new_users": ("newusers", "installs", "firstopens"),
            "sessions": ("sessions",),
            "engaged_users": ("engagedusers", "engagedsessions"),
            "conversions": ("conversions", "keyevents", "purchases"),
            "reach": ("reach", "accountsreached", "uniquereach"),
            "impressions": ("impressions",),
        },
        "money": {"revenue": ("revenue", "totalrevenue", "purchaserevenue")},
        "template": "date,property,dimension,segment,users,new_users,sessions,engaged_users,conversions,reach,impressions,revenue,currency\n",
    },
    "retail": {
        "required": ("date", "retailer", "brand"),
        "dims": {
            "retailer": ("retailer", "marketplace", "network", "store"),
            "brand": ("brand", "advertiser"),
            "product": ("product", "productname", "asin", "sku", "item"),
            "campaign": ("campaign", "campaignname"),
            "placement": ("placement", "adtype", "adproduct", "format"),
            "channel_type": ("channeltype", "onsiteoffsite", "inventory"),
            "co_brand": ("cobrand", "partnerbrand", "copartner"),
            "search_term": ("searchterm", "keyword", "customersearchterm", "query"),
            "creative": ("creative", "creativename", "adname"),
        },
        "metrics": {"impressions": ("impressions",), "clicks": ("clicks",), "units": ("units", "unitssold", "orders")},
        "money": {"spend": ("spend", "cost", "adspend"), "sales": ("sales", "attributedsales", "revenue", "adsales")},
        "template": "date,retailer,brand,product,campaign,placement,channel_type,co_brand,search_term,creative,impressions,clicks,units,spend,sales,currency\n",
    },
}
AUDIENCE_DIMENSIONS = ("age", "gender", "interest", "segment", "country", "region", "city", "platform", "device",
                       "other_app", "campaign", "ad_network", "language")
# GA4-style wide exports: a column named like a dimension becomes dimension + segment.
AUDIENCE_DIM_ALIASES = {"age": ("age", "agebracket", "agerange"), "gender": ("gender", "sex"),
                        "interest": ("interests", "interest", "affinitycategory", "inmarketsegment"),
                        "country": ("country",), "region": ("region", "state"), "city": ("city", "metro"),
                        "platform": ("platform", "os", "operatingsystem"), "device": ("devicecategory", "device"),
                        "other_app": ("otherapp", "alsoinstalled", "alsouses", "overlapapp"),
                        "campaign": ("campaign", "campaignname"), "ad_network": ("adnetwork", "mediasource", "network", "partner"),
                        "language": ("language",), "segment": ("audience", "audiencename", "segment")}
RATIOS = {
    "web": [("visits_per_user", "visits", "users", 1), ("pages_per_visit", "pageviews", "visits", 1),
            ("conversion_rate", "conversions", "visits", 100), ("engagement_rate", "engaged_sessions", "visits", 100)],
    "audience": [("conversion_rate", "conversions", "users", 100), ("frequency", "impressions", "reach", 1),
                 ("sessions_per_user", "sessions", "users", 1)],
    "retail": [("ctr", "clicks", "impressions", 100)],
}


def _k(h: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (h or "").lower())


def _num(v: str, line: int, col: str) -> Optional[float]:
    v = (v or "").strip().replace(",", "").rstrip("%")
    if v in ("", "-", "—", "(not set)"):
        return None
    try:
        n = float(v)
    except ValueError:
        raise HTTPException(422, f"Row {line}: {col} must be a number, got {v[:30]!r}")
    if not math.isfinite(n) or n < 0 or n > 1e15:
        raise HTTPException(422, f"Row {line}: {col} must be a finite, nonnegative number below 1e15")
    return n


def _date(v: str, line: int) -> dt.date:
    v = (v or "").strip()
    for fmt in ("%Y-%m-%d", "%Y%m%d", "%d/%m/%Y", "%m/%d/%Y", "%Y/%m/%d"):
        try:
            d = dt.datetime.strptime(v, fmt).date()
            break
        except ValueError:
            continue
    else:
        raise HTTPException(422, f"Row {line}: date must look like 2026-11-30, got {v[:20]!r}")
    if d > dt.date.today():
        raise HTTPException(422, f"Row {line}: future dates are not allowed")
    return d


class ImportIn(BaseModel):
    csv: str = Field(max_length=5_000_000)
    source: str = Field(min_length=1, max_length=200)
    preview: bool = True
    default_site: str = Field(default="", max_length=253)


def parse(dataset: str, body: ImportIn) -> List[dict]:
    spec = SPECS[dataset]
    text = body.csv.lstrip("﻿")
    # GA4 CSV exports start with '#' comment lines.
    text = "\n".join(l for l in text.splitlines() if not l.startswith("#"))
    reader = csv.DictReader(io.StringIO(text))
    fields = [f for f in (reader.fieldnames or []) if f is not None]
    norm = {_k(f): f for f in fields}
    cols: Dict[str, str] = {}
    for target, names in [("date", ("date", "day", "reportdate", "datehour"))] + list(spec["dims"].items()) + list(spec["metrics"].items()) + list(spec["money"].items()) + [("currency", ("currency", "currencycode"))]:
        for n in names:
            if _k(n) in norm and norm[_k(n)] not in cols.values():
                cols[target] = norm[_k(n)]
                break
    wide_dim = None
    if dataset == "audience" and "dimension" not in cols:
        for dim, names in AUDIENCE_DIM_ALIASES.items():
            hit = next((norm[_k(n)] for n in names if _k(n) in norm and norm[_k(n)] not in cols.values()), None)
            if hit:
                wide_dim = (dim, hit)
                break
    missing = [c for c in spec["required"] if c not in cols
               and not (c == "site" and body.default_site.strip())
               and not (dataset == "audience" and c in ("dimension", "segment") and wide_dim)]
    if missing:
        raise HTTPException(422, f"CSV needs columns: {', '.join(spec['required'])}. Missing: {', '.join(missing)}. Template: {spec['template'].strip()}")
    if not set(spec["metrics"]) & set(cols) and not set(spec["money"]) & set(cols):
        raise HTTPException(422, f"CSV has no metric columns. Recognized metrics: {', '.join(list(spec['metrics']) + list(spec['money']))}")
    if set(spec["money"]) & set(cols) and "currency" not in cols:
        raise HTTPException(422, "Money columns (spend, sales, revenue) need a currency column")
    rows, keys = [], set()
    for line, raw in enumerate(reader, 2):
        if len(rows) >= 50_000:
            raise HTTPException(422, "Maximum 50,000 rows per import")
        if not any((v or "").strip() for v in raw.values() if isinstance(v, str)):
            continue
        get = lambda c: (raw.get(cols[c]) or "").strip() if c in cols else ""
        day = _date(get("date").split("T")[0].split(" ")[0], line)
        dims = {}
        for d in spec["dims"]:
            v = get(d)
            if d == "site" and not v:
                v = body.default_site.strip()
            if d == "site":
                v = re.sub(r"^https?://", "", v.lower()).split("/")[0].removeprefix("www.")
            if d == "country":
                v = v.upper() if len(v) == 2 else v
            if len(v) > 300:
                raise HTTPException(422, f"Row {line}: {d} is longer than 300 characters")
            dims[d] = v
        if wide_dim:
            dims["dimension"], dims["segment"] = wide_dim[0], (raw.get(wide_dim[1]) or "").strip()
        if dataset == "audience":
            dims["dimension"] = re.sub(r"[^a-z_]", "_", dims["dimension"].lower().strip()).strip("_")
            if dims["dimension"] in ("interests", "affinity", "in_market"):
                dims["dimension"] = "interest"
            if dims["dimension"] not in AUDIENCE_DIMENSIONS:
                raise HTTPException(422, f"Row {line}: dimension must be one of {', '.join(AUDIENCE_DIMENSIONS)}")
        for c in spec["required"]:
            if c != "date" and not dims.get(c):
                raise HTTPException(422, f"Row {line}: {c} is required")
        if dataset == "retail":
            ct = dims["channel_type"].lower()
            dims["channel_type"] = "onsite" if ct.startswith("on") or ct in ("sponsored products", "sponsored brands", "search") else "offsite" if ct.startswith("off") or ct in ("dsp", "display") else ct
        if dataset == "web":
            dims["ai_platform"] = ai_platform(dims["source"]) or ""
        metrics = {m: _num(get(m), line, m) for m in spec["metrics"] if m in cols}
        money = {m: _num(get(m), line, m) for m in spec["money"] if m in cols}
        cur = get("currency").upper()
        if any(v is not None for v in money.values()) and not re.fullmatch(r"[A-Z]{3}", cur):
            raise HTTPException(422, f"Row {line}: spend/sales/revenue need a 3-letter currency")
        if all(v is None for v in list(metrics.values()) + list(money.values())):
            continue  # nothing measured on this row
        key = hashlib.sha256(json.dumps([dataset, day.isoformat(), sorted((k, v) for k, v in dims.items() if k != "ai_platform")]).encode()).hexdigest()
        if key in keys:
            raise HTTPException(422, f"Row {line}: duplicate row for the same date and dimensions. Export one granularity per file (don't mix totals with breakdowns).")
        keys.add(key)
        rows.append({"day": day, "key": key, "payload": {**dims, **metrics, **money, "currency": cur}})
    if not rows:
        raise HTTPException(422, "CSV contains no data rows with a measured value")
    return rows


def _dataset(dataset: str) -> str:
    if dataset not in SPECS:
        raise HTTPException(404, "Unknown dataset")
    return dataset


@router.get("/{dataset}/template")
def template(dataset: str, _: User = Depends(current_user)):
    spec = SPECS[_dataset(dataset)]
    return {"csv": spec["template"], "dimensions": list(spec["dims"]), "metrics": list(spec["metrics"]) + list(spec["money"]),
            "audience_dimensions": AUDIENCE_DIMENSIONS if dataset == "audience" else None}


@router.post("/{dataset}/import")
def import_rows(dataset: str, body: ImportIn, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    rows = parse(_dataset(dataset), body)
    existing = {r.record_key: r for r in db.scalars(select(IntelRecord).where(
        IntelRecord.org_id == user.org_id, IntelRecord.dataset == dataset, IntelRecord.record_key.in_([r["key"] for r in rows])))}
    if not body.preview:
        for r in rows:
            row = existing.get(r["key"])
            if row is None:
                row = IntelRecord(org_id=user.org_id, dataset=dataset, record_key=r["key"], day=r["day"])
                db.add(row)
            row.payload, row.source, row.imported_at = r["payload"], body.source.strip(), utcnow()
        db.add(AuditLog(org_id=user.org_id, user_id=user.id, action=f"intel.{dataset}.import", meta={"rows": len(rows), "source": body.source}))
        db.commit()
    days = sorted(r["day"] for r in rows)
    present = sorted({k for r in rows for k, v in r["payload"].items() if v not in (None, "")})
    return {"preview": body.preview, "rows": len(rows), "new": len(rows) - len(existing), "replaced": len(existing),
            "from": days[0].isoformat(), "to": days[-1].isoformat(), "columns": present,
            "sample": [{"date": r["day"].isoformat(), **r["payload"]} for r in rows[:5]]}


@router.delete("/{dataset}/data")
def clear(dataset: str, source: str = "", user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    q = delete(IntelRecord).where(IntelRecord.org_id == user.org_id, IntelRecord.dataset == _dataset(dataset))
    if source:
        q = q.where(IntelRecord.source == source)
    n = db.execute(q).rowcount
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action=f"intel.{dataset}.clear", meta={"rows": n, "source": source}))
    db.commit()
    return {"deleted": n}


def summarize(dataset: str, rows: List[dict]) -> dict:
    spec = SPECS[dataset]
    out: dict = {"rows": len(rows)}
    for m in spec["metrics"]:
        vals = [r[m] for r in rows if r.get(m) is not None]
        out[m] = round(sum(vals), 4) if vals else None
        out[m + "_rows"] = len(vals)
    for m in spec["money"]:
        per = defaultdict(float)
        for r in rows:
            if r.get(m) is not None:
                per[r["currency"]] += r[m]
        out[m] = {k: round(v, 2) for k, v in per.items()}
    for name, num, den, scale in RATIOS[dataset]:
        paired = [r for r in rows if r.get(num) is not None and r.get(den)]
        d = sum(r[den] for r in paired)
        out[name] = round(sum(r[num] for r in paired) / d * scale, 3) if d else None
        out[name + "_rows"] = len(paired)
    if dataset == "retail":
        roas, cpc = {}, {}
        for cur in out["spend"]:
            p = [r for r in rows if r["currency"] == cur and r.get("spend") and r.get("sales") is not None]
            s = sum(r["spend"] for r in p)
            roas[cur] = round(sum(r["sales"] for r in p) / s, 3) if s else None
            c = [r for r in rows if r["currency"] == cur and r.get("spend") is not None and r.get("clicks")]
            cl = sum(r["clicks"] for r in c)
            cpc[cur] = round(sum(r["spend"] for r in c) / cl, 4) if cl else None
        out["roas"], out["cpc"] = roas, cpc
    return out


PRIMARY = {"web": "visits", "audience": "users", "retail": "impressions"}


@router.get("/{dataset}/summary")
def summary(dataset: str, group: str = "", start: Optional[dt.date] = None, end: Optional[dt.date] = None,
            filters: str = Query("{}", max_length=4000), contains: str = Query("{}", max_length=4000),
            nonempty: str = Query("", max_length=200),
            user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Totals, daily series and one breakdown over the organization's imported rows.

    filters = JSON {dimension: exact value}; contains = JSON {dimension: [substrings]} (case-insensitive, any match);
    nonempty = comma-separated dimensions that must have a value.
    """
    spec = SPECS[_dataset(dataset)]
    try:
        flt, con = json.loads(filters or "{}"), json.loads(contains or "{}")
        assert isinstance(flt, dict) and isinstance(con, dict)
    except (ValueError, AssertionError):
        raise HTTPException(422, "filters/contains must be JSON objects")
    dims = list(spec["dims"]) + (["ai_platform"] if dataset == "web" else [])
    need = [k for k in nonempty.split(",") if k in dims]
    if group and group not in dims:
        raise HTTPException(422, f"group must be one of {', '.join(dims)}")
    q = select(IntelRecord).where(IntelRecord.org_id == user.org_id, IntelRecord.dataset == dataset)
    if start:
        q = q.where(IntelRecord.day >= start)
    if end:
        q = q.where(IntelRecord.day <= end)
    all_rows, sources = [], set()
    for r in db.scalars(q):
        p = {**r.payload, "date": r.day.isoformat()}
        all_rows.append(p)
        sources.add(r.source)
    rows = [p for p in all_rows
            if all(str(p.get(k, "")).casefold() == str(v).casefold() for k, v in flt.items() if v not in (None, ""))
            and all(any(str(s).casefold() in str(p.get(k, "")).casefold() for s in (v if isinstance(v, list) else [v])) for k, v in con.items() if v)
            and all(p.get(k) for k in need)]
    values = {d: sorted({str(p.get(d) or "") for p in all_rows} - {""})[:300] for d in dims}
    daily = defaultdict(list)
    for p in rows:
        daily[p["date"]].append(p)
    groups = []
    if group:
        b = defaultdict(list)
        for p in rows:
            b[p.get(group) or "Not supplied"].append(p)
        prim = PRIMARY[dataset]
        tot = sum(p[prim] for p in rows if p.get(prim) is not None) or 0
        for name, rs in b.items():
            s = summarize(dataset, rs)
            s["share_pct"] = round((s[prim] or 0) / tot * 100, 2) if tot and s.get(prim) is not None else None
            s["first"], s["last"] = min(x["date"] for x in rs), max(x["date"] for x in rs)
            groups.append({"name": name, **s})
        groups.sort(key=lambda g: (-(g.get(prim) or 0), -g["rows"], g["name"]))
    days = sorted(daily)
    return {"totals": summarize(dataset, rows), "daily": [{"date": d, **summarize(dataset, daily[d])} for d in days],
            "groups": groups, "values": values, "sources": sorted(sources), "range": [days[0], days[-1]] if days else None,
            "all_rows": len(all_rows),
            "meta": {"note": "Your imported data only. Blank metrics are unknown and excluded; rates use rows that have both inputs. "
                             "Missing dates mean no data was imported, not zero activity."}}


# ---------------------------------------------------------------- Web vs App
@router.get("/web/compare-app")
def web_vs_app(site: str, app_id: int, start: Optional[dt.date] = None, end: Optional[dt.date] = None,
               user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Daily web visits/users of your site next to daily active users of your app (both first-party imports)."""
    web = defaultdict(lambda: {"visits": None, "users": None})
    for r in db.scalars(select(IntelRecord).where(IntelRecord.org_id == user.org_id, IntelRecord.dataset == "web")):
        if r.payload.get("site") != site or (start and r.day < start) or (end and r.day > end):
            continue
        d = web[r.day.isoformat()]
        for m in ("visits", "users"):
            if r.payload.get(m) is not None:
                d[m] = (d[m] or 0) + r.payload[m]
    q = select(OwnedUsageDaily).where(OwnedUsageDaily.org_id == user.org_id, OwnedUsageDaily.app_id == app_id, OwnedUsageDaily.country == "ww")
    app = {}
    for u in db.scalars(q):
        if (start and u.day < start) or (end and u.day > end) or getattr(u, "city", "") not in ("", None):
            continue
        app[u.day.isoformat()] = {"dau": u.dau, "new_users": u.new_users}
    days = sorted(set(web) | set(app))
    series = [{"date": d, "web_visits": web[d]["visits"] if d in web else None, "web_users": web[d]["users"] if d in web else None,
               "app_dau": app.get(d, {}).get("dau"), "app_new_users": app.get(d, {}).get("new_users")} for d in days]
    both = [s for s in series if s["web_users"] is not None and s["app_dau"] is not None]
    return {"series": series, "overlap_days": len(both),
            "web_share_pct": round(sum(s["web_users"] for s in both) / (sum(s["web_users"] for s in both) + sum(s["app_dau"] for s in both)) * 100, 2) if both and (sum(s["web_users"] for s in both) + sum(s["app_dau"] for s in both)) else None,
            "meta": {"note": "Web users and app DAU are separate counts; the same person can be in both. Share = web users ÷ (web users + app DAU) on days with both."}}


# ---------------------------------------------------------------- Tracked websites + Tranco
DOMAIN_RE = re.compile(r"^(?=.{4,253}$)([a-z0-9](-?[a-z0-9])*\.)+[a-z]{2,63}$")
TRANCO = "https://tranco-list.eu/api/ranks/domain/"


def _clean_domain(v: str) -> str:
    d = re.sub(r"^https?://", "", (v or "").strip().lower()).split("/")[0].split(":")[0].removeprefix("www.")
    if not DOMAIN_RE.match(d):
        raise HTTPException(422, "Enter a domain like example.com")
    return d


def fetch_tranco(site: TrackedWebsite, get=None) -> None:
    get = get or (lambda url: httpx.get(url, timeout=15, headers={"User-Agent": "EshvynIntelligence/0.1"}))
    try:
        r = get(TRANCO + site.domain)
        if r.status_code == 429:
            site.rank_error = "Tranco rate limit; try again in a minute"
            return
        r.raise_for_status()
        ranks = {x["date"]: int(x["rank"]) for x in r.json().get("ranks", []) if x.get("rank")}
        site.ranks = {**(site.ranks or {}), **ranks}
        site.rank_error = "" if ranks or site.ranks else "Not in the Tranco top 1 million"
        site.fetched_at = utcnow()
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        site.rank_error = f"Tranco unavailable: {type(exc).__name__}"


def site_out(s: TrackedWebsite, web: Dict[str, dict]) -> dict:
    ranks = sorted((s.ranks or {}).items())
    latest = ranks[-1] if ranks else None
    month_ago = next((r for d, r in reversed(ranks) if latest and d <= (dt.date.fromisoformat(latest[0]) - dt.timedelta(days=28)).isoformat()), None)
    w = web.get(s.domain)
    return {"id": s.id, "domain": s.domain, "kind": s.kind, "rank": latest[1] if latest else None, "rank_date": latest[0] if latest else None,
            "rank_change_28d": (month_ago - latest[1]) if latest and month_ago else None,
            "ranks": [{"date": d, "rank": r} for d, r in ranks[-180:]], "rank_error": s.rank_error,
            "fetched_at": s.fetched_at.isoformat() + "Z" if s.fetched_at else None, "imported": w}


def _web_by_site(db: Session, org_id: int) -> Dict[str, dict]:
    out: Dict[str, dict] = {}
    for r in db.scalars(select(IntelRecord).where(IntelRecord.org_id == org_id, IntelRecord.dataset == "web")):
        s = out.setdefault(r.payload.get("site", ""), {"rows": 0, "visits": None, "users": None, "from": None, "to": None})
        s["rows"] += 1
        for m in ("visits", "users"):
            if r.payload.get(m) is not None:
                s[m] = (s[m] or 0) + r.payload[m]
        d = r.day.isoformat()
        s["from"] = min(s["from"] or d, d)
        s["to"] = max(s["to"] or d, d)
    return out


@router.get("/websites")
def websites(user: User = Depends(current_user), db: Session = Depends(get_db)):
    web = _web_by_site(db, user.org_id)
    sites = db.scalars(select(TrackedWebsite).where(TrackedWebsite.org_id == user.org_id).order_by(TrackedWebsite.kind.desc(), TrackedWebsite.domain)).all()
    tracked = {s.domain for s in sites}
    return {"data": [site_out(s, web) for s in sites],
            "untracked_imported": [{"domain": d, **v} for d, v in web.items() if d and d not in tracked],
            "meta": {"source": "Tranco research top-sites list (tranco-list.eu): a 30-day aggregate of Chrome UX, Cloudflare Radar, Umbrella, Majestic and Farsight ranks",
                     "note": "Rank 1 = most popular. A rank is a popularity order, not a visit count; competitor visits are not estimated. Sites outside the top 1M have no rank."}}


class SiteIn(BaseModel):
    domain: str = Field(min_length=3, max_length=300)
    kind: str = Field(default="competitor", pattern="^(own|competitor)$")


@router.post("/websites")
def add_site(body: SiteIn, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    d = _clean_domain(body.domain)
    s = db.scalar(select(TrackedWebsite).where(TrackedWebsite.org_id == user.org_id, TrackedWebsite.domain == d))
    if s is None:
        if db.scalar(select(func.count()).select_from(TrackedWebsite).where(TrackedWebsite.org_id == user.org_id)) >= 200:
            raise HTTPException(422, "Track at most 200 websites")
        s = TrackedWebsite(org_id=user.org_id, domain=d, ranks={})
        db.add(s)
    s.kind = body.kind
    fetch_tranco(s)
    db.commit()
    return site_out(s, _web_by_site(db, user.org_id))


@router.post("/websites/{site_id}/refresh")
def refresh_site(site_id: int, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    s = db.get(TrackedWebsite, site_id)
    if not s or s.org_id != user.org_id:
        raise HTTPException(404, "Website not found")
    fetch_tranco(s)
    db.commit()
    return site_out(s, _web_by_site(db, user.org_id))


@router.delete("/websites/{site_id}")
def remove_site(site_id: int, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    s = db.get(TrackedWebsite, site_id)
    if not s or s.org_id != user.org_id:
        raise HTTPException(404, "Website not found")
    db.delete(s)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- Audience helpers
@router.get("/audience/context")
def audience_context(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Names of your apps and tracked competitors, so audience rows can be matched to them."""
    tracked = db.scalars(select(TrackedApp).where(TrackedApp.org_id == user.org_id)).all()
    return {"own": sorted({t.app.name for t in tracked if t.kind == "own"}),
            "competitors": sorted({t.app.name for t in tracked if t.kind == "competitor"}),
            "own_apps": [{"id": t.app.id, "name": t.app.name, "store": t.app.store} for t in tracked if t.kind == "own"]}
