"""Rich public store-listing details (Spyglass-style), computed on demand and cached in memory.

Sources (all public, no credentials, no cookies):
- Google Play: the Play web client's own `batchexecute` RPC (`Ws7gDc`) with a field mask. One POST returns
  fields the HTML parser never exposes: exact install counter, per-star rating counts, review count,
  per-device averages, IAP price range, developer DSA contact (legal name, address, phone), data-safety
  detail, permissions, target/min SDK, availability list (countries), chart badge, PC-games support.
- App Store: the catalog JSON that apps.apple.com itself loads (age-rating descriptors, privacy labels,
  per-star counts, languages, version history, top in-app purchases, chart position).
- app-ads.txt from the developer website (IAB spec): ad networks with a DIRECT account.
- App Store availability: iTunes Lookup per storefront (HEAD; a hit has a non-empty body).

Google may change the RPC shape at any time: every parser returns None/[] rather than guessing, and the UI
labels each block "Observed" with the fetch time.
"""
from __future__ import annotations

import concurrent.futures as cf
import datetime as dt
import html
import json
import re
import threading
import time
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import quote, urlparse

import httpx

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
TIMEOUT = 20.0
TTL_S = 6 * 3600
_cache: Dict[str, tuple] = {}
_lock = threading.Lock()


def _cached(key: str, ttl: float, fn: Callable[[], Any]) -> Any:
    now = time.time()
    with _lock:
        hit = _cache.get(key)
        if hit and hit[0] > now:
            return hit[1]
    value = fn()
    with _lock:
        _cache[key] = (now + ttl, value)
    return value


def _at(node: Any, *path) -> Any:
    for p in path:
        if isinstance(p, int):
            if not isinstance(node, list) or p >= len(node) or p < -len(node):
                return None
            node = node[p]
        else:
            if not isinstance(node, dict):
                return None
            node = node.get(p)
    return node


def _text(v: Any) -> str:
    return v if isinstance(v, str) else ""


def _num(v: Any) -> Optional[float]:
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _html_to_text(s: Any) -> str:
    if not isinstance(s, str) or not s:
        return ""
    s = re.sub(r"<\s*br\s*/?\s*>", "\n", s, flags=re.I)
    s = re.sub(r"<\s*/\s*(p|div|li|h[1-6])\s*>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]*>", "", s)
    return html.unescape(s).replace("\r\n", "\n").strip()


def _safe_url(u: Any) -> str:
    u = _text(u).strip()
    return u if re.match(r"^https?://", u, re.I) else ""


# --------------------------------------------------------------------------------------------- regions
_REGIONS = {
    "Asia": "AF AM AZ BH BD BT BN KH CN CY GE HK IN ID IR IQ IL JP JO KZ KW KG LA LB MO MY MV MN MM NP KP OM PK PS PH QA SA SG KR LK SY TW TJ TH TL TR TM AE UZ VN YE",
    "Europe": "AX AL AD AT BY BE BA BG HR CZ DK EE FO FI FR DE GI GR GG HU IS IE IM IT JE XK LV LI LT LU MT MD MC ME NL MK NO PL PT RO RU SM RS SK SI ES SJ SE CH UA GB VA",
    "North America": "AI AG AW BS BB BZ BM BQ VG CA KY CR CU CW DM DO SV GL GD GP GT HT HN JM MQ MX MS NI PA PR BL KN LC MF PM VC SX TT TC US VI",
    "South America": "AR BO BR CL CO EC FK GF GY PY PE SR UY VE",
    "Africa": "DZ AO BJ BW BF BI CV CM CF TD KM CG CD CI DJ EG GQ ER SZ ET GA GM GH GN GW KE LS LR LY MG MW ML MR MU YT MA MZ NA NE NG RE RW SH ST SN SC SL SO ZA SS SD TZ TG TN UG EH ZM ZW",
    "Oceania": "AS AU CK FJ PF GU KI MH FM NR NC NZ NU NF MP PW PG PN WS SB TK TO TV UM VU WF",
}
REGION_OF = {cc: r for r, codes in _REGIONS.items() for cc in codes.split()}


def _group_countries(codes: List[str], universe: Optional[List[str]] = None) -> Dict[str, Any]:
    listed = set(codes)
    groups: Dict[str, Dict[str, Any]] = {r: {"region": r, "listed": [], "unlisted": []} for r in _REGIONS}
    groups["Rest of the world"] = {"region": "Rest of the world", "listed": [], "unlisted": []}
    for cc in sorted(set(codes) | set(universe or [])):
        g = groups[REGION_OF.get(cc, "Rest of the world")]
        g["listed" if cc in listed else "unlisted"].append(cc)
    return {"listed_count": len(listed), "total": len(set(codes) | set(universe or [])) or None,
            "regions": [g for g in groups.values() if g["listed"] or g["unlisted"]]}


# --------------------------------------------------------------------------------------------- Google Play RPC
BATCHEXECUTE = "https://play.google.com/_/PlayStoreUi/data/batchexecute"
F = {"contentRating": 10, "released": 11, "installs": 14, "iap": 20, "containsAds": 49, "ratings": 52, "offers": 58,
     "chart": 59, "developer": 69, "developerContact": 70, "permissions": 75, "category": 80, "countries": 85,
     "privacyPolicy": 100, "video": 101, "gameTags": 119, "dataSafetySummary": 137, "dataSafety": 138,
     "versionAndSdk": 141, "whatsNew": 145, "updated": 146, "deviceRatings": 151, "pcGame": 155, "pcRequirements": 187}
_CTX = [[[1, None, 1], None, [[[]]], None, None, None, None, [None, 2]] + [None] * 14 + [[1]],
        [None, [[[]]], None, None, [1]], [None, [[[]]], None, [1]], [None, [[[]]]], None, None, None, None,
        [[[[]]]], [[[[]]]]]
FORM_FACTORS = {2: "Phone", 3: "Tablet", 4: "Watch", 5: "Chromebook", 6: "TV", 7: "Car", 8: "PC"}


def _device_ctx(code: int):
    return [[None] * 23 + [[code]]]


def _batch(envelopes: List[list], hl: str, gl: str, client: httpx.Client) -> Dict[str, Any]:
    """POST up to ~10 Ws7gDc envelopes; returns {envelope_id: reader-or-error-string}."""
    ids = [str(i + 1) for i in range(len(envelopes))]
    body = [[["Ws7gDc", json.dumps(inner), None, ids[i]] for i, inner in enumerate(envelopes)]]
    url = f"{BATCHEXECUTE}?rpcids=Ws7gDc&hl={quote(hl)}&gl={quote(gl.upper())}&rt=c"
    r = client.post(url, content="f.req=" + quote(json.dumps(body)),
                    headers={"Content-Type": "application/x-www-form-urlencoded;charset=UTF-8", "User-Agent": UA})
    if r.status_code in (401, 403, 429):
        raise RuntimeError(f"Google Play refused the request (HTTP {r.status_code})")
    r.raise_for_status()
    out: Dict[str, Any] = {}
    for line in r.text.split("\n"):
        if not line.startswith("["):
            continue
        try:
            chunk = json.loads(line)
        except ValueError:
            continue
        for frame in chunk if isinstance(chunk, list) else []:
            if not isinstance(frame, list) or not frame or frame[0] != "wrb.fr" or len(frame) < 7:
                continue
            fid = frame[6]
            if not isinstance(frame[2], str):
                status = _at(frame, 5, 0)
                out[fid] = "not_found" if status == 5 else f"error {status}"
                continue
            node = _at(json.loads(frame[2]), 1, 2)
            out[fid] = _reader(node) if node is not None else "parse"
    return out


def _reader(node: Any) -> Callable[[int], Any]:
    if isinstance(node, dict):
        return lambda n: node.get(str(n))
    if not isinstance(node, list):
        return lambda n: None
    tail = node[-1] if node and isinstance(node[-1], dict) else None
    dense = len(node) - (1 if tail is not None else 0)

    def read(n: int):
        if tail is not None and str(n) in tail:
            return tail[str(n)]
        return node[n - 1] if 1 <= n <= dense else None
    return read


def _play_date(f: Any) -> Optional[str]:
    secs = _at(f, 1, 0)
    if _num(secs):
        return dt.datetime.fromtimestamp(secs, dt.timezone.utc).date().isoformat()
    return None


def _parse_data_safety(f138: Any) -> Optional[Dict[str, Any]]:
    sections = _at(f138, 4)
    if not isinstance(sections, list) or len(sections) < 2:
        return None

    def section(cats):
        out = []
        for cat in cats if isinstance(cats, list) else []:
            items = [{"name": _text(_at(it, 0)), "optional": _at(it, 1) is True, "purposes": _text(_at(it, 2))}
                     for it in (_at(cat, 4) or []) if _text(_at(it, 0))]
            name = _text(_at(cat, 0, 1))
            if name or items:
                out.append({"category": name, "items": items})
        return out
    practices = []
    for item in _at(f138, 9, 2) or []:
        name = _text(_at(item, 1))
        if name and name not in practices:
            practices.append(name)
    return {"shared": section(_at(sections, 0, 0)), "collected": section(_at(sections, 1, 0)),
            "shared_note": _text(_at(sections, 0, 1)) if not _at(sections, 0, 0) else "",
            "collected_note": _text(_at(sections, 1, 1)) if not _at(sections, 1, 0) else "",
            "security_practices": practices}


def _parse_permissions(f75: Any) -> List[Dict[str, Any]]:
    out, loose = [], []
    for chunk in _at(f75, 2) or []:
        for entry in chunk if isinstance(chunk, list) else []:
            if not isinstance(entry, list):
                continue
            group, lone = _text(_at(entry, 0)), _text(_at(entry, 1))
            if not group and lone:
                loose.append(lone)
                continue
            items = []
            for p in _at(entry, 2) or []:
                t = _text(_at(p, 1))
                if t and t not in items:
                    items.append(t)
            if group or items:
                out.append({"group": group, "items": items})
    if loose:
        other = next((g for g in out if g["group"] == "Other"), None)
        if other is None:
            out.append({"group": "Other", "items": []})
            other = out[-1]
        other["items"] += [x for x in sorted(set(loose)) if x not in other["items"]]
    return out


def _parse_version(f141: Any) -> Dict[str, Any]:
    version = _text(_at(f141, 0, 0, 0))
    min_node = _at(f141, 1, 1, 0, 0)
    min_sdk = _at(min_node, 0) if isinstance(_at(min_node, 0), int) else None
    target = _at(f141, 1, 0, 0)
    target_sdk = _at(target, 0) if isinstance(target, list) and len(target) == 1 and isinstance(_at(target, 0), int) else None
    if target_sdk is not None and min_sdk is not None and target_sdk < min_sdk:
        target_sdk = None
    return {"version": version, "min_sdk": min_sdk, "min_android": _text(_at(min_node, 1)), "target_sdk": target_sdk}


def _game_tags(f119: Any, exclude: List[str]) -> List[str]:
    out: List[str] = []

    def walk(node, depth):
        if not isinstance(node, list) or depth > 8:
            return
        if node and isinstance(node[0], str) and len(node) > 1 and isinstance(node[1], list):
            if node[0] and _text(_at(node, 2)) not in exclude and node[0] not in out:
                out.append(node[0])
            return
        for child in node:
            walk(child, depth + 1)
    walk(f119, 0)
    return out


_US_STATES = set("AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR "
                 "PA RI SC SD TN TX UT VT VA WA WV WI WY DC".split())


def _country_from_address(lines: List[str]) -> Optional[str]:
    """Last address lines → ISO country. Strips postcodes ("Singapore 079903"); 'RI 02903' style → US."""
    from app.play_ingest import _COUNTRY_ISO
    for line in reversed(lines[-3:]):
        for part in reversed([p.strip(" .") for p in line.split(",") if p.strip(" .")]):
            words = re.sub(r"[\d-]+", " ", part).strip().lower()
            words = re.sub(r"\s+", " ", words)
            if words in _COUNTRY_ISO:
                return _COUNTRY_ISO[words]
            for name, iso in _COUNTRY_ISO.items():
                if len(name) > 3 and (words.startswith(name + " ") or words.endswith(" " + name)):
                    return iso
            m = re.match(r"^([A-Z]{2})\s+\d{5}(-\d{4})?$", part)
            if m and m.group(1) in _US_STATES:
                return "US"
    return None


# ---------------------------------------------------------------------- ASO quick card (P.day Est & co.)
# Reverse-engineered from the "Play Store ASO Tweak" browser extension (v1.6.0, content.js):
#   P.day Est  = 2.5 x exact lifetime installs / max(1, whole days since first publish)   (N/A if < 1 day old)
#   Age tag    = NEW (<= 30 days) | MID (<= 365 days) | OLD (older)
#   Account    = "Organization" when Google Play shows a DSA trader phone, else "Individual" if the
#                listing's contact block was returned, else N/A.
# The 2.5 multiplier is the extension's own heuristic (lifetime averages lag current velocity); it is a
# rough estimate, not an observed figure.
PER_DAY_MULTIPLIER = 2.5


def _round_half_down(v: float) -> int:
    whole = int(v)
    return whole + 1 if v - whole > 0.5 else whole


def _compact(v: float) -> str:
    units = [(1e9, "B"), (1e6, "M"), (1e3, "K")]
    for i, (div, suf) in enumerate(units):
        if v >= div:
            r = round(v / div)
            return f"1{units[i - 1][1]}" if r >= 1000 and i > 0 else f"{r}{suf}"
    return str(_round_half_down(v))


def aso_card(released: Optional[str], installs_exact: Optional[float], phone: str = "",
             contact_known: bool = False, today: Optional[dt.date] = None) -> Dict[str, Any]:
    today = today or dt.datetime.utcnow().date()
    age_days = None
    if released:
        try:
            age_days = (today - dt.date.fromisoformat(released)).days
        except ValueError:
            age_days = None
    per_day, reason = None, ""
    if installs_exact is None or installs_exact < 0:
        reason = "Lifetime installs are not available"
    elif age_days is None:
        reason = "Release date is not available"
    elif age_days < 1:
        reason = "Released less than a day ago"
    else:
        per_day = PER_DAY_MULTIPLIER * installs_exact / max(1, age_days)
    tag = None if age_days is None else "NEW" if age_days <= 30 else "MID" if age_days <= 365 else "OLD"
    return {
        "per_day_est": round(per_day, 2) if per_day is not None else None,
        "per_day_text": _compact(per_day) if per_day is not None else "N/A",
        "per_day_reason": reason,
        "age_days": age_days, "age_tag": tag,
        "account_type": "Organization" if phone else "Individual" if contact_known else "N/A",
        "formula": f"{PER_DAY_MULTIPLIER} x lifetime installs / days since release",
    }


def play_details(package: str, country: str = "us", hl: str = "en") -> Dict[str, Any]:
    country = (country or "us").lower()
    return _cached(f"play|{package}|{country}|{hl}", TTL_S, lambda: _play_details(package, country, hl))


def _play_details(package: str, country: str, hl: str) -> Dict[str, Any]:
    fields = sorted(F.values())
    with httpx.Client(timeout=TIMEOUT) as client:
        res = _batch([[None, None, [fields], _CTX, None, [[package, 7]]]], hl, country, client)
        read = res.get("1")
        if not callable(read):
            if read == "not_found":
                return {"available": False, "reason": f"Not listed in the {country.upper()} Google Play store", "store": "google_play"}
            raise RuntimeError(f"Google Play RPC returned no data ({read})")
        # Per-device rating counts: one envelope per form factor the listing reports.
        device_codes = [c for c in (_at(read(F["deviceRatings"]), 0) or []) if isinstance(c, int) and c > 0][:8]
        device_rows = []
        if device_codes:
            try:
                dres = _batch([[None, None, [[F["ratings"], F["deviceRatings"]]], _device_ctx(c), None, [[package, 7]]]
                               for c in device_codes], hl, country, client)
                for i, code in enumerate(device_codes):
                    r = dres.get(str(i + 1))
                    if not callable(r) or code not in (_at(r(F["deviceRatings"]), 0) or []):
                        continue
                    avg, cnt = _num(_at(r(F["ratings"]), 0, 1)), _num(_at(r(F["ratings"]), 2, 1))
                    if cnt:
                        device_rows.append({"device": FORM_FACTORS.get(code, str(code)), "average": round(avg, 2) if avg else None,
                                            "ratings": int(cnt)})
            except (httpx.HTTPError, RuntimeError, ValueError):
                device_rows = []
    total_dev = sum(d["ratings"] for d in device_rows) or None
    for d in device_rows:
        d["share"] = d["ratings"] / total_dev if total_dev else None
    if not device_rows:  # fall back to averages only
        for row in _at(read(F["deviceRatings"]), 1) or []:
            avg = _num(_at(row, 1, 1))
            if isinstance(_at(row, 0), int) and avg:
                device_rows.append({"device": FORM_FACTORS.get(row[0], str(row[0])), "average": round(avg, 2), "ratings": None, "share": None})

    ratings = read(F["ratings"])
    hist = {}
    for star in range(1, 6):
        c = _num(_at(ratings, 1, star, 1))
        if c is not None:
            hist[str(star)] = int(c)
    hist_total = sum(hist.values()) or None
    installs = read(F["installs"])
    categories = [{"name": _text(_at(c, 0)), "id": _text(_at(c, 2))} for c in (_at(read(F["category"]), 0) or []) if isinstance(c, list)]
    cat_ids = [c["id"] for c in categories if c["id"]]
    price = _at(read(F["offers"]), 0, 0, 0, 0, 1, 0)
    dev = read(F["developer"])
    contact = read(F["developerContact"])
    legal = _at(contact, 4) or []
    address_lines = [l.strip() for l in _text(_at(legal, 2, 0)).split("\n") if l.strip()]
    dev_country = _country_from_address(address_lines)
    rating_node = read(F["contentRating"])
    countries_node = read(F["countries"])
    country_codes = [x[0] for x in (_at(countries_node, 4) or []) if isinstance(x, list) and isinstance(_at(x, 0), str)]
    country_names = {x[0]: _text(_at(x, 1)) for x in (_at(countries_node, 4) or []) if isinstance(x, list) and isinstance(_at(x, 0), str)}
    ver = _parse_version(read(F["versionAndSdk"]))
    pc = read(F["pcGame"])
    reqs = [{"label": _text(_at(it, 0)).strip(), "value": _text(_at(it, 1)).strip()}
            for it in (_at(read(F["pcRequirements"]), 0) or []) if _text(_at(it, 1)).strip()]
    ds_summary = _at(read(F["dataSafetySummary"]), 0, 1)
    perms = read(F["permissions"])
    perm_groups = _parse_permissions(perms) if perms is not None else None
    chart = read(F["chart"])
    video_id = _text(_at(read(F["video"]), 0, 0, 2))
    website = _safe_url(_at(contact, 0, 5, 2))
    released = _play_date(read(F["released"]))
    phone = _text(_at(legal, 3)).strip()
    card = aso_card(released, _num(_at(installs, 2)), phone, contact is not None)
    card["permission_count"] = (len({i for g in perm_groups for i in g["items"]}) if perm_groups is not None else None)
    return {
        "aso_card": card,
        "available": True, "store": "google_play", "country": country, "fetched_at": dt.datetime.utcnow().isoformat() + "Z",
        "source": "Google Play web RPC (Ws7gDc), public, no sign-in",
        "listed_in_country": True,
        "released": _play_date(read(F["released"])), "updated": _play_date(_at(read(F["updated"]), 0)),
        "installs": {"text": _text(_at(installs, 0)), "exact": _num(_at(installs, 2)), "short": _text(_at(installs, 3))},
        "rating": {
            "average": _num(_at(ratings, 0, 1)), "ratings_worldwide": _num(_at(ratings, 2, 1)),
            "reviews_in_country": _num(_at(ratings, 3, 1)),
            "histogram": hist, "histogram_share": {k: v / hist_total for k, v in hist.items()} if hist_total else {},
            "by_device": device_rows,
        },
        "monetization": {
            "contains_ads": bool(read(F["containsAds"])),
            "iap_range": _text(_at(read(F["iap"]), 0)) or (None if read(F["iap"]) is None else "Has in-app purchases"),
            "has_iap": read(F["iap"]) is not None,
            "price_micros": _num(_at(price, 0)), "currency": _text(_at(price, 1)), "price_text": _text(_at(price, 2)) or "Free",
        },
        "category": {"primary": categories[0]["name"] if categories else "", "primary_id": cat_ids[0] if cat_ids else "",
                     "tags": _game_tags(read(F["gameTags"]), cat_ids)},
        "chart": {"label": _text(_at(chart, 0)), "rank": _text(_at(chart, 2))} if _text(_at(chart, 2)) else None,
        "content_rating": {"label": _text(_at(rating_node, 0)), "descriptors": [x for x in [_text(_at(rating_node, 2, 1))] if x],
                           "interactive": [x for x in [_text(_at(rating_node, 3, 1))] if x]} if rating_node else None,
        "developer": {
            "name": _text(_at(dev, 0)), "id": _text(_at(dev, 2)),
            "page_url": ("https://play.google.com" + _text(_at(dev, 1, 4, 2))) if _text(_at(dev, 1, 4, 2)).startswith("/") else "",
            "website": website, "email": _text(_at(contact, 1, 0)).strip().lower(),
            "legal_name": _text(_at(legal, 0)), "legal_email": _text(_at(legal, 1, 0)), "phone": _text(_at(legal, 3)).strip(),
            "address_lines": address_lines, "country": dev_country,
            "country_source": "inferred from DSA address" if dev_country else "",
        },
        "privacy": {
            "policy_url": _safe_url(_at(read(F["privacyPolicy"]), 0, 5, 2)),
            "collects_data": _at(ds_summary, 0) if isinstance(_at(ds_summary, 0), bool) else None,
            "shares_data": _at(ds_summary, 1) if isinstance(_at(ds_summary, 1), bool) else None,
            "data_safety": _parse_data_safety(read(F["dataSafety"])),
            "permission_groups": perm_groups,
        },
        "compat": {**ver, "pc_games": {"supported": True, "requirements": reqs} if isinstance(_at(pc, 0), list) or _at(pc, 1) else None},
        "whats_new": _html_to_text(_at(read(F["whatsNew"]), 1, 1)),
        "video_url": f"https://www.youtube.com/watch?v={video_id}" if re.match(r"^[\w-]+$", video_id or "-") and video_id else "",
        "availability": {**_group_countries(country_codes), "names": country_names},
    }


BRIEF_FIELDS = [1, F["released"], F["installs"], F["iap"], F["containsAds"], F["ratings"], F["developer"],
                F["developerContact"], F["category"], 96, F["updated"]]


def _brief(read: Callable[[int], Any]) -> Dict[str, Any]:
    ratings, installs, dev = read(F["ratings"]), read(F["installs"]), read(F["developer"])
    cats = [{"name": _text(_at(c, 0)), "id": _text(_at(c, 2))} for c in (_at(read(F["category"]), 0) or []) if isinstance(c, list)]
    contact = read(F["developerContact"])
    card = aso_card(_play_date(read(F["released"])), _num(_at(installs, 2)), _text(_at(contact, 4, 3)).strip(), contact is not None)
    return {
        "per_day_est": card["per_day_est"], "per_day_text": card["per_day_text"],
        "age_tag": card["age_tag"], "account_type": card["account_type"],
        "title": _text(_at(read(1), 0)), "icon": _safe_url(_at(read(96), 0, 3, 2)),
        "released": _play_date(read(F["released"])), "updated": _play_date(_at(read(F["updated"]), 0)),
        "installs_text": _text(_at(installs, 0)), "installs_min": _num(_at(installs, 1)), "installs_exact": _num(_at(installs, 2)),
        "rating": _num(_at(ratings, 0, 1)), "rating_count": _num(_at(ratings, 2, 1)),
        "contains_ads": bool(read(F["containsAds"])), "has_iap": read(F["iap"]) is not None,
        "iap_range": _text(_at(read(F["iap"]), 0)),
        "developer": _text(_at(dev, 0)), "developer_id": _text(_at(dev, 2)),
        "developer_website": _safe_url(_at(read(F["developerContact"]), 0, 5, 2)),
        "developer_legal_name": _text(_at(read(F["developerContact"]), 4, 0)),
        "developer_country": _country_from_address(
            [l.strip() for l in _text(_at(read(F["developerContact"]), 4, 2, 0)).split("\n") if l.strip()]),
        "category": cats[0]["name"] if cats else "", "category_id": cats[0]["id"] if cats else "",
    }


def play_briefs(packages: List[str], country: str = "us", hl: str = "en") -> Dict[str, Dict[str, Any]]:
    """Compact facts for many Play apps: 10 apps per POST. Missing/unlisted apps are simply absent from the result."""
    country = (country or "us").lower()
    out: Dict[str, Dict[str, Any]] = {}
    todo = []
    with _lock:
        for p in dict.fromkeys(packages):
            hit = _cache.get(f"brief|{p}|{country}")
            if hit and hit[0] > time.time():
                out[p] = hit[1]
            else:
                todo.append(p)
    with httpx.Client(timeout=TIMEOUT) as client:
        for i in range(0, len(todo), 10):
            chunk = todo[i:i + 10]
            res = _batch([[None, None, [sorted(BRIEF_FIELDS)], _CTX, None, [[p, 7]]] for p in chunk], hl, country, client)
            for j, p in enumerate(chunk):
                read = res.get(str(j + 1))
                if callable(read):
                    out[p] = _brief(read)
                    with _lock:
                        _cache[f"brief|{p}|{country}"] = (time.time() + TTL_S, out[p])
    return out


# --------------------------------------------------------------------------------------------- App Store catalog
APPLE_EXTEND = "ageRating,description,minimumOSVersion,privacy,privacyPolicyUrl,requirementsByDeviceFamily,versionHistory,websiteUrl,supportURLForLanguage"


def appstore_details(app_id: str, country: str = "us") -> Dict[str, Any]:
    country = (country or "us").lower()
    return _cached(f"ios|{app_id}|{country}", TTL_S, lambda: _appstore_details(app_id, country))


def _appstore_details(app_id: str, country: str) -> Dict[str, Any]:
    url = f"https://apps.apple.com/api/apps/v1/catalog/{country}/apps/{quote(str(app_id))}"
    params = {"platform": "iphone", "additionalPlatforms": "appletv,ipad,iphone,mac,realityDevice,watch",
              "extend": APPLE_EXTEND, "include": "developer", "views": "top-in-app-purchasables", "l": "en-US"}
    with httpx.Client(timeout=TIMEOUT, headers={"User-Agent": UA, "Origin": "https://apps.apple.com"}) as client:
        r = client.get(url, params=params)
    if r.status_code == 404:
        return {"available": False, "store": "ios", "reason": f"Not listed in the {country.upper()} App Store"}
    r.raise_for_status()
    node = _at(r.json(), "data", 0) or {}
    a = node.get("attributes") or {}
    ios = _at(a, "platformAttributes", "ios") or next(iter((a.get("platformAttributes") or {}).values()), {}) or {}
    ur = a.get("userRating") or {}
    counts = ur.get("ratingCountList") or []
    hist = {str(i + 1): int(c) for i, c in enumerate(counts)} if len(counts) == 5 else {}
    tot = sum(hist.values()) or None
    offers = ios.get("offers") or []
    size = _at(offers, 0, "assets", 0, "size")
    iaps = []
    for it in _at(node, "views", "top-in-app-purchasables", "data") or []:
        at_ = it.get("attributes") or {}
        iaps.append({"name": at_.get("name"), "price": _at(at_, "offers", 0, "priceFormatted"),
                     "subscription": bool(at_.get("isSubscription"))})
    age = a.get("ageRating") or {}
    descriptors = []
    for lvl in age.get("contentLevels") or []:
        for d in lvl.get("contentDescriptors") or []:
            descriptors.append(f"{lvl.get('level', '')}: {d.get('description', '')}".strip(": "))
    chart = _at(a, "chartPositions", "appStore")
    versions = [{"version": v.get("versionDisplay"), "date": v.get("releaseDate"), "notes": v.get("releaseNotes") or ""}
                for v in (ios.get("versionHistory") or [])[:30]]
    dev = _at(node, "relationships", "developer", "data", 0) or {}
    return {
        "available": True, "store": "ios", "country": country, "fetched_at": dt.datetime.utcnow().isoformat() + "Z",
        "source": "App Store catalog API used by apps.apple.com, public, no sign-in", "listed_in_country": True,
        "subtitle": ios.get("subtitle") or "",
        "released": ios.get("releaseDate"), "updated": versions[0]["date"] if versions else None,
        "rating": {"average": _num(ur.get("value")), "ratings_worldwide": None, "ratings_in_country": _num(ur.get("ratingCount")),
                   "histogram": hist, "histogram_share": {k: v / tot for k, v in hist.items()} if tot else {}, "by_device": []},
        "monetization": {"contains_ads": None, "has_iap": bool(ios.get("hasInAppPurchases")), "top_iaps": iaps,
                         "price_text": _at(offers, 0, "priceFormatted") or "Free", "currency": _at(offers, 0, "currencyCode") or ""},
        "category": {"primary": a.get("genreDisplayName") or "", "tags": []},
        "chart": {"label": f"{chart.get('chart', '').replace('-', ' ')} · {chart.get('genreName', '')}", "rank": f"#{chart.get('position')}",
                  "link": chart.get("chartLink")} if isinstance(chart, dict) and chart.get("position") else None,
        "content_rating": {"label": age.get("name") or _at(a, "contentRatingsBySystem", "appsApple", "name") or "",
                           "descriptors": descriptors,
                           "interactive": _at(a, "contentRatingsBySystem", "appsApple", "advisories") or []},
        "developer": {"name": a.get("artistName") or "", "id": dev.get("id") or "", "page_url": _at(dev, "attributes", "url") or "",
                      "seller": ios.get("seller") or a.get("sellerLabel") or "", "copyright": ios.get("copyright") or "",
                      "website": _safe_url(ios.get("websiteUrl") or a.get("websiteUrl")),
                      "support_url": _safe_url(ios.get("supportURLForLanguage") or a.get("supportURLForLanguage"))},
        "privacy": {"policy_url": _safe_url(ios.get("privacyPolicyUrl")),
                    "labels": [{"type": p.get("privacyType"), "categories": [c.get("dataCategory") for c in p.get("dataCategories") or []]}
                               for p in _at(a, "privacy", "privacyTypes") or []]},
        "compat": {"min_ios": ios.get("minimumOSVersion") or "", "size_bytes": size,
                   "devices": sorted(a.get("deviceFamilies") or []),
                   "requirements": [v.get("requirementString") for v in (a.get("requirementsByDeviceFamily") or {}).values() if v.get("requirementString")],
                   "game_center": ios.get("isGameCenterEnabled"), "game_controller": ios.get("supportsGameController"),
                   "mac_compatible": ios.get("minimumMacOSVersion") or None},
        "languages": ios.get("languageList") or [],
        "whats_new": versions[0]["notes"] if versions else "",
        "versions": versions,
    }


ITUNES_COUNTRIES = ("AE AG AI AL AM AO AR AT AU AZ BA BB BD BE BF BG BH BJ BM BN BO BR BS BT BW BY BZ CA CD CG CH CI CL CM CN CO CR "
                    "CV CY CZ DE DK DM DO DZ EC EE EG ES FI FJ FM FR GA GB GD GE GH GM GR GT GW GY HK HN HR HU ID IE IL IN IQ IS IT JM "
                    "JO JP KE KG KH KN KR KW KY KZ LA LB LC LK LR LT LU LV LY MA MD ME MG MK ML MM MN MO MR MS MT MU MV MW MX MY MZ NA "
                    "NE NG NI NL NO NP NR NZ OM PA PE PG PH PK PL PT PW PY QA RO RS RU RW SA SB SC SE SG SI SK SL SN SR ST SV SZ TC TD "
                    "TH TJ TM TN TO TR TT TW TZ UA UG US UY UZ VC VE VG VN VU XK YE ZA ZM ZW").split()


def appstore_availability(app_id: str) -> Dict[str, Any]:
    return _cached(f"iosavail|{app_id}", 24 * 3600, lambda: _appstore_availability(app_id))


def _appstore_availability(app_id: str) -> Dict[str, Any]:
    def probe(cc):
        try:
            r = client.get("https://itunes.apple.com/lookup", params={"id": app_id, "country": cc.lower()})
            if r.status_code != 200:
                return cc, None
            return cc, bool(r.json().get("resultCount"))
        except (httpx.HTTPError, ValueError):
            return cc, None
    with httpx.Client(timeout=15.0, headers={"User-Agent": UA}) as client, cf.ThreadPoolExecutor(8) as pool:
        marks = dict(pool.map(probe, ITUNES_COUNTRIES))
    hits = [cc for cc, m in marks.items() if m]
    failed = [cc for cc, m in marks.items() if m is None]
    return {**_group_countries(hits, [c for c in ITUNES_COUNTRIES if c not in failed]), "failed": failed,
            "fetched_at": dt.datetime.utcnow().isoformat() + "Z", "source": "iTunes Lookup API per storefront"}


# --------------------------------------------------------------------------------------------- app-ads.txt
_N = [  # (key, name, kind, domains)
    ("admob", "Google AdMob / Ad Manager", "sdk", "google.com"), ("meta", "Meta Audience Network", "sdk", "facebook.com"),
    ("applovin", "AppLovin", "sdk", "applovin.com"), ("unity", "Unity Ads", "sdk", "unity.com unity3d.com"),
    ("ironsource", "ironSource Ads (Unity LevelPlay)", "sdk", "ironsrc.com"),
    ("liftoff", "Liftoff Monetize (Vungle)", "sdk", "vungle.com liftoff.io"), ("mintegral", "Mintegral", "sdk", "mintegral.com"),
    ("pangle", "Pangle", "sdk", "pangleglobal.com"), ("inmobi", "InMobi", "sdk", "inmobi.com"),
    ("dt", "DT Exchange (Digital Turbine)", "sdk", "fyber.com digitalturbine.com"), ("aps", "Amazon Publisher Services", "sdk", "aps.amazon.com"),
    ("chartboost", "Chartboost", "sdk", "chartboost.com"), ("bidmachine", "BidMachine", "sdk", "bidmachine.io"),
    ("bigo", "Bigo Ads", "sdk", "bigo.sg"), ("moloco", "Moloco", "sdk", "moloco.com"), ("smaato", "Smaato", "sdk", "smaato.com"),
    ("verve", "Verve (PubNative)", "sdk", "pubnative.net verve.com"), ("yandex", "Yandex Ads", "sdk", "yandex.com yandex.ru"),
    ("mytarget", "myTarget", "sdk", "target.my.com"), ("vkads", "VK Ads", "sdk", "ads.vk.com"),
    ("mobilefuse", "MobileFuse", "sdk", "mobilefuse.com"), ("startio", "Start.io", "sdk", "start.io startapp.com"),
    ("adcolony", "AdColony", "sdk", "adcolony.com"), ("tappx", "Tappx", "sdk", "tappx.com"), ("ogury", "Ogury", "sdk", "ogury.com"),
    ("kidoz", "Kidoz", "sdk", "kidoz.net"), ("superawesome", "SuperAwesome", "sdk", "superawesome.tv"),
    ("tapjoy", "Tapjoy", "sdk", "tapjoy.com"), ("hyprmx", "HyprMX", "sdk", "hyprmx.com"), ("appodeal", "Appodeal", "sdk", "appodeal.com"),
    ("topon", "TopOn", "sdk", "toponad.com"), ("tradplus", "TradPlus", "sdk", "tradplusad.com"), ("cas", "CAS.AI", "sdk", "cas.ai"),
    ("magnite", "Magnite", "exchange", "rubiconproject.com"), ("pubmatic", "PubMatic", "exchange", "pubmatic.com"),
    ("openx", "OpenX", "exchange", "openx.com"), ("indexexchange", "Index Exchange", "exchange", "indexexchange.com"),
    ("xandr", "Microsoft Xandr", "exchange", "appnexus.com xandr.com"), ("equativ", "Equativ", "exchange", "smartadserver.com equativ.com"),
    ("criteo", "Criteo", "exchange", "criteo.com"), ("triplelift", "TripleLift", "exchange", "triplelift.com"),
    ("sharethrough", "Sharethrough", "exchange", "sharethrough.com"), ("onetag", "OneTag", "exchange", "onetag.com"),
    ("mediagrid", "TheMediaGrid", "exchange", "themediagrid.com"), ("medianet", "Media.net", "exchange", "media.net"),
    ("sovrn", "Sovrn", "exchange", "lijit.com sovrn.com"), ("yahoo", "Yahoo", "exchange", "yahoo.com aol.com advertising.com"),
    ("unruly", "Unruly", "exchange", "unrulymedia.com video.unrulymedia.com rhythmone.com"),
    ("nexxen", "Nexxen", "exchange", "tremorhub.com lkqd.net"), ("pulsepoint", "PulsePoint", "exchange", "contextweb.com"),
    ("improvedigital", "Improve Digital", "exchange", "improvedigital.com"), ("freewheel", "FreeWheel", "exchange", "freewheel.tv"),
    ("opera", "Opera Ads", "exchange", "opera.com"), ("sonobi", "Sonobi", "exchange", "sonobi.com"),
    ("33across", "33Across", "exchange", "33across.com"), ("adform", "Adform", "exchange", "adform.com"),
    ("teads", "Teads", "exchange", "teads.tv"), ("smartyads", "SmartyAds", "exchange", "smartyads.com"),
]
_AD_BY_DOMAIN = {d: (k, n, kind) for k, n, kind, ds in _N for d in ds.split()}
_SHARED_HOSTS = {"zendesk.com", "freshdesk.com", "helpshift.com", "zohodesk.com", "intercom.help", "facebook.com", "instagram.com",
                 "x.com", "twitter.com", "youtube.com", "tiktok.com", "discord.com", "discord.gg", "linkedin.com", "reddit.com",
                 "t.me", "vk.com", "weibo.com", "linktr.ee", "google.com", "apple.com", "microsoft.com", "amazon.com"}
_TWO_LEVEL_SUFFIX = re.compile(r"\.(co|com|net|org|gov|edu|ac|or|ne|go)\.[a-z]{2}$")


def _registrable(host: str) -> Optional[str]:
    host = host.lower().rstrip(".")
    if not host or re.match(r"^\d+(\.\d+){3}$", host) or "." not in host:
        return None
    labels = host.split(".")
    n = 3 if _TWO_LEVEL_SUFFIX.search(host) else 2
    return ".".join(labels[-n:]) if len(labels) >= n else host


def _parse_app_ads(text: str) -> Dict[str, Any]:
    records, invalid, variables = [], [], {"owner_domain": "", "manager_domains": [], "contact": ""}
    invalid_count = 0
    for idx, raw in enumerate(re.split(r"\r\n|\r|\n", text), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        m = re.match(r"^([A-Za-z][\w-]*)\s*=(.*)$", line)
        if m:
            key, val = m.group(1).upper(), m.group(2).strip()
            if key == "OWNERDOMAIN" and not variables["owner_domain"]:
                variables["owner_domain"] = val.lower()
            elif key == "MANAGERDOMAIN" and val and val.lower() not in variables["manager_domains"]:
                variables["manager_domains"].append(val.lower())
            elif key == "CONTACT" and not variables["contact"]:
                variables["contact"] = val
            continue
        fields = [f.strip() for f in line.split(";", 1)[0].split(",")]
        reason = None
        if len(fields) < 3:
            reason = "Too few fields: a record needs the ad platform domain, account ID and relationship, separated by commas"
        elif not re.match(r"^[a-z0-9-]+(\.[a-z0-9-]+)+$", fields[0].lower()):
            reason = "Invalid ad platform domain"
        elif not fields[1]:
            reason = "Missing account ID"
        elif fields[2].upper() not in ("DIRECT", "RESELLER"):
            reason = "Relationship isn't DIRECT or RESELLER"
        if reason:
            invalid_count += 1
            if len(invalid) < 5:
                invalid.append({"line": idx, "text": raw.strip()[:200], "reason": reason})
        elif fields[0].lower() != "placeholder.example.com":
            records.append((fields[0].lower(), fields[1], fields[2].upper()))
    tallies: Dict[str, Dict[str, Any]] = {}
    domains, admob = set(), set()
    direct = reseller = 0
    for domain, acct, rel in records:
        domains.add(domain)
        key, name, kind = _AD_BY_DOMAIN.get(domain, (domain, domain, "other"))
        t = tallies.setdefault(key, {"key": key, "name": name, "kind": kind, "ids": set()})
        if rel == "DIRECT":
            direct += 1
            t["ids"].add(acct)
            if domain == "google.com" and re.match(r"^pub-\d+$", acct):
                admob.add(acct)
        else:
            reseller += 1
    order = {"sdk": 0, "exchange": 1, "other": 2}
    networks = sorted(({"key": t["key"], "name": t["name"], "kind": t["kind"], "direct_count": len(t["ids"]),
                        "direct_ids": sorted(t["ids"])[:20]} for t in tallies.values() if t["ids"]),
                      key=lambda n: (order[n["kind"]], -n["direct_count"], n["name"]))
    return {"state": "ok" if records else "invalid", "platforms": len(domains), "direct_lines": direct, "reseller_lines": reseller,
            "invalid_lines": invalid_count, "invalid_samples": invalid, "networks": networks,
            "admob_publisher_ids": sorted(admob), **variables}


def app_ads(website: str) -> Dict[str, Any]:
    website = _safe_url(website)
    if not website:
        return {"state": "no_website"}
    host = (urlparse(website).hostname or "").lower()
    site = _registrable(host)
    if not site or site in _SHARED_HOSTS:
        return {"state": "unlocatable", "website": website}
    sub = host[: -len(site)].rstrip(".").split(".")[-1] if host != site else ""
    hosts = [site] if sub in ("", "www", "m") else [f"{sub}.{site}", site]
    return _cached(f"aa|{hosts[0]}", 12 * 3600, lambda: _fetch_app_ads(hosts, site))


def _fetch_app_ads(hosts: List[str], site: str) -> Dict[str, Any]:
    last = {"state": "not_found", "file_url": f"https://{hosts[-1]}/app-ads.txt"}
    with httpx.Client(timeout=10.0, follow_redirects=True, headers={"User-Agent": UA}) as client:
        for host in hosts:
            r = None
            for scheme in ("https", "http"):
                try:
                    r = client.get(f"{scheme}://{host}/app-ads.txt")
                    break
                except httpx.HTTPError:
                    continue
            if r is None:
                continue
            file_url = str(r.url)
            if r.status_code in (400, 404, 410):
                last = {"state": "not_found", "file_url": file_url, "http_status": r.status_code}
                continue
            if r.status_code in (401, 403):
                return {"state": "forbidden", "file_url": file_url, "http_status": r.status_code}
            if r.status_code >= 400:
                return {"state": "error", "file_url": file_url, "http_status": r.status_code}
            ctype = r.headers.get("content-type", "").split(";")[0].strip().lower()
            if ctype != "text/plain":
                return {"state": "not_text", "file_url": file_url, "http_status": r.status_code}
            final_site = _registrable(urlparse(file_url).hostname or "")
            out = _parse_app_ads(r.text[: 2 * 1024 * 1024])
            return {**out, "file_url": file_url, "http_status": r.status_code,
                    "delegated_to": final_site if final_site and final_site != site else ""}
    return last
