"""ASO intelligence: keyword traffic (autocomplete depth), opportunity, listing audit with icon/screenshot analysis.

Keyword traffic is an *estimate*: the stores publish no search volume. We type the keyword one letter at a time into
each store's own autocomplete (App Store search hints, Google Play's suggestion RPC) and record the shortest prefix
at which the keyword is suggested and its position. Popular searches surface after very few letters, near the top.
"""
from __future__ import annotations

import json
import math
import re
import struct
import time
import zlib
from collections import Counter
from statistics import median
from typing import Dict, List, Optional
from urllib.parse import quote

import httpx

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
STOREFRONT = {"us": 143441, "pk": 143477, "gb": 143444, "in": 143467, "ae": 143481, "sa": 143479, "de": 143443,
              "fr": 143442, "jp": 143462, "ca": 143455, "au": 143460, "br": 143503, "id": 143476, "tr": 143480}
_cache: Dict[str, tuple] = {}


def _cached(key, ttl, fn):
    hit = _cache.get(key)
    if hit and hit[0] > time.time():
        return hit[1]
    v = fn()
    _cache[key] = (time.time() + ttl, v)
    return v


def norm_term(t: str) -> str:
    return re.sub(r"\s+", " ", (t or "").strip().lower())


# ------------------------------------------------------------------ autocomplete
def apple_hints(prefix: str, country: str = "us") -> List[str]:
    def fetch():
        sf = STOREFRONT.get(country.lower(), 143441)
        r = httpx.get("https://search.itunes.apple.com/WebObjects/MZSearchHints.woa/wa/hints",
                      params={"clientApplication": "Software", "term": prefix, "media": "software"},
                      headers={"User-Agent": UA, "X-Apple-Store-Front": f"{sf}-1,29"}, timeout=15)
        r.raise_for_status()
        terms = re.findall(r"<key>term</key>\s*<string>([^<]*)</string>", r.text)
        return [norm_term(re.sub(r"&amp;", "&", t)) for t in terms]
    return _cached(f"ah|{country}|{prefix}", 24 * 3600, fetch)


def play_suggest(prefix: str, country: str = "us") -> List[str]:
    def fetch():
        inner = json.dumps([[None, [prefix], [10], [2], 4]])
        body = "f.req=" + quote(json.dumps([[["IJ4APc", inner, None, "generic"]]]))
        r = httpx.post(f"https://play.google.com/_/PlayStoreUi/data/batchexecute?rpcids=IJ4APc&hl=en&gl={country.upper()}&rt=c",
                       content=body, headers={"Content-Type": "application/x-www-form-urlencoded;charset=UTF-8", "User-Agent": UA}, timeout=15)
        r.raise_for_status()
        for line in r.text.split("\n"):
            if line.startswith('[["wrb.fr"'):
                frame = json.loads(line)[0]
                if not isinstance(frame[2], str):
                    return []
                p = json.loads(frame[2])
                return [norm_term(x[0]) for x in ((p[0][0] if p and p[0] else []) or []) if x and isinstance(x[0], str)]
        return []
    return _cached(f"ps|{country}|{prefix}", 24 * 3600, fetch)


def suggestions(term: str, store: str, country: str) -> List[str]:
    term = norm_term(term)
    out = (play_suggest if store == "google_play" else apple_hints)(term, country)
    return [s for s in out if s != term]


def traffic(term: str, store: str, country: str) -> dict:
    """Autocomplete-depth traffic score 0–100 (estimated). 100 = suggested at the top after one or two letters."""
    term = norm_term(term)
    key = f"tr|{store}|{country}|{term}"

    def compute():
        fn = play_suggest if store == "google_play" else apple_hints
        found_len = found_pos = None
        head_len = head_pos = None              # first time a longer search starting with the term is suggested
        checked = 0
        for n in range(1, len(term) + 1):
            prefix = term[:n]
            if n > 1 and prefix.endswith(" "):
                continue
            checked += 1
            sugg = fn(prefix, country)
            if term in sugg:
                found_len, found_pos = n, sugg.index(term) + 1
                break
            if head_len is None:
                hit = next((i for i, x in enumerate(sugg) if x.startswith(term + " ")), None)
                if hit is not None:
                    head_len, head_pos = n, hit + 1
        as_head = False
        if found_len is None and head_len is not None:
            found_len, found_pos, as_head = head_len, head_pos, True
        if found_len is None:
            return {"score": 0, "label": "Very low", "prefix": None, "position": None, "letters_checked": checked,
                    "note": "Never suggested by the store's autocomplete, even when fully typed"}
        depth = (found_len - 1) / max(1, len(term) - 1) if len(term) > 1 else 0   # 0 = 1st letter, 1 = full term
        score = 100 * (1 - depth) ** 1.3 * (1 - 0.07 * (found_pos - 1))
        if found_len == len(term) and not as_head:
            # Short words only surface once fully typed (shorter prefixes match bigger brands), so being a top
            # suggestion for the exact word still says something: give a floor that drops with position.
            floor = (30 if len(term) <= 5 else 15) - (6 if len(term) <= 5 else 3) * (found_pos - 1)
            score = max(score, floor)
        score = round(max(1.0, min(100.0, (score + (8 if found_len <= 2 else 0)) * (0.85 if as_head else 1))))
        label = "Very high" if score >= 75 else "High" if score >= 55 else "Medium" if score >= 30 else "Low" if score >= 10 else "Very low"
        return {"score": score, "label": label, "prefix": term[:found_len], "position": found_pos, "letters_checked": checked,
                "note": (f"Not suggested on its own, but searches starting with it are (position {found_pos} after typing “{term[:found_len]}”)"
                         if as_head else f"Suggested at position {found_pos} after typing “{term[:found_len]}” ({found_len} of {len(term)} letters)")}
    return {**_cached(key, 24 * 3600, compute), "term": term, "store": store, "country": country,
            "provenance": "estimated", "method": "autocomplete depth"}


def opportunity(traffic_score: Optional[int], difficulty: Optional[int]) -> Optional[int]:
    """High traffic and low competition → high opportunity. Geometric blend so both must be decent."""
    if traffic_score is None or difficulty is None:
        return None
    return round(math.sqrt(max(0, traffic_score) * max(0, 100 - difficulty)))


# ------------------------------------------------------------------ tiny PNG decoder (8-bit RGB/RGBA/palette/grey)
def decode_png(data: bytes):
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    pos, idat, plte, trns = 8, b"", None, None
    w = h = depth = ctype = interlace = 0
    while pos < len(data):
        length, kind = struct.unpack(">I4s", data[pos:pos + 8])
        chunk = data[pos + 8:pos + 8 + length]
        if kind == b"IHDR":
            w, h, depth, ctype, _, _, interlace = struct.unpack(">IIBBBBB", chunk)
        elif kind == b"PLTE":
            plte = chunk
        elif kind == b"tRNS":
            trns = chunk
        elif kind == b"IDAT":
            idat += chunk
        elif kind == b"IEND":
            break
        pos += 12 + length
    if depth != 8 or interlace:
        raise ValueError("unsupported PNG")
    bpp = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[ctype]
    raw = zlib.decompress(idat)
    stride = w * bpp
    rows, prev, i = [], bytearray(stride), 0
    for _ in range(h):
        f = raw[i]
        line = bytearray(raw[i + 1:i + 1 + stride])
        i += 1 + stride
        for x in range(stride):
            a = line[x - bpp] if x >= bpp else 0
            b = prev[x]
            c = prev[x - bpp] if x >= bpp else 0
            if f == 1:
                line[x] = (line[x] + a) & 255
            elif f == 2:
                line[x] = (line[x] + b) & 255
            elif f == 3:
                line[x] = (line[x] + (a + b) // 2) & 255
            elif f == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append(bytes(line))
        prev = line
    px = []
    for line in rows:
        for x in range(w):
            o = x * bpp
            if ctype == 2:
                px.append((line[o], line[o + 1], line[o + 2], 255))
            elif ctype == 6:
                px.append((line[o], line[o + 1], line[o + 2], line[o + 3]))
            elif ctype == 0:
                px.append((line[o], line[o], line[o], 255))
            elif ctype == 4:
                px.append((line[o], line[o], line[o], line[o + 1]))
            else:
                k = line[o]
                alpha = trns[k] if trns and k < len(trns) else 255
                px.append((plte[3 * k], plte[3 * k + 1], plte[3 * k + 2], alpha))
    return w, h, px


def png_size(data: bytes):
    """(width, height) for PNG, JPEG or WebP bytes, else None."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", data[16:24])
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker, seg = data[i + 1], struct.unpack(">H", data[i + 2:i + 4])[0]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                h, w = struct.unpack(">HH", data[i + 5:i + 9])
                return w, h
            i += 2 + seg
        return None
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        kind = data[12:16]
        if kind == b"VP8 ":
            w, h = struct.unpack("<HH", data[26:30])
            return w & 0x3FFF, h & 0x3FFF
        if kind == b"VP8L":
            b = data[21:25]
            return 1 + (((b[1] & 0x3F) << 8) | b[0]), 1 + (((b[3] & 0xF) << 10) | (b[2] << 2) | ((b[1] & 0xC0) >> 6))
        if kind == b"VP8X":
            return 1 + int.from_bytes(data[24:27], "little"), 1 + int.from_bytes(data[27:30], "little")
    return None


def small_image_url(url: str, size: int = 16) -> str:
    if "googleusercontent" in url:
        return re.sub(r"=[^/]*$", "", url) + f"=s{size}"
    if "mzstatic" in url:
        return re.sub(r"/\d+x\d+[a-z]*\.(jpg|jpeg|png|webp)$", f"/{size}x{size}bb.png", url)
    return url


def icon_features(url: str) -> Optional[dict]:
    if not url:
        return None

    def compute():
        r = httpx.get(small_image_url(url, 16), headers={"User-Agent": UA}, timeout=15, follow_redirects=True)
        r.raise_for_status()
        w, h, px = decode_png(r.content)
        solid = [p for p in px if p[3] > 128]
        if not solid:
            return None
        lum = [0.2126 * p[0] + 0.7152 * p[1] + 0.0722 * p[2] for p in solid]
        sats, hues = [], Counter()
        for r_, g, b, _ in solid:
            mx, mn = max(r_, g, b), min(r_, g, b)
            s = 0 if mx == 0 else (mx - mn) / mx
            sats.append(s)
            if s > 0.25 and mx > 40:
                if mx == r_:
                    hue = (60 * ((g - b) / (mx - mn)) + 360) % 360
                elif mx == g:
                    hue = 60 * ((b - r_) / (mx - mn)) + 120
                else:
                    hue = 60 * ((r_ - g) / (mx - mn)) + 240
                hues[HUE_NAMES[int(((hue + 15) % 360) // 30)]] += 1
        avg = tuple(round(sum(p[i] for p in solid) / len(solid)) for i in range(3))
        total = len(solid)
        dominant = [{"color": n, "share": round(c / total, 2)} for n, c in hues.most_common(3)]
        neutral = 1 - sum(hues.values()) / total
        if neutral > 0.25:
            dominant.append({"color": "white/grey/black", "share": round(neutral, 2)})
        return {"avg_rgb": avg, "avg_hex": "#%02x%02x%02x" % avg, "brightness": round(sum(lum) / len(lum) / 255, 2),
                "contrast": round((max(lum) - min(lum)) / 255, 2), "saturation": round(sum(sats) / len(sats), 2),
                "dominant": sorted(dominant, key=lambda d: -d["share"])[:3], "transparent_share": round(1 - total / len(px), 2)}
    try:
        return _cached(f"icon|{url}", 7 * 86400, compute)
    except Exception:
        return None


HUE_NAMES = ["red", "orange", "yellow", "lime", "green", "teal", "cyan", "sky", "blue", "violet", "purple", "pink"]


def _color_distance(a, b) -> float:
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b))) / 441.7


def screenshot_orientation(urls: List[str]) -> dict:
    """Portrait/landscape from the first screenshots' pixel sizes (tiny PNG variants)."""
    out = Counter()
    for u in urls[:4]:
        m = re.search(r"/(\d+)x(\d+)[a-z]*\.(?:jpg|jpeg|png|webp)$", u)
        if m:
            w, h = int(m.group(1)), int(m.group(2))
        else:
            try:
                r = httpx.get(small_image_url(u, 64), headers={"User-Agent": UA}, timeout=10)
                size = png_size(r.content)
                if not size:
                    continue
                w, h = size
            except httpx.HTTPError:
                continue
        out["landscape" if w > h else "portrait"] += 1
    return dict(out)


# ------------------------------------------------------------------ screenshot sets (Google Play)
def play_screenshot_sets(packages: List[str], country: str = "us") -> Dict[str, List[dict]]:
    """Group each app's Play screenshots by exact pixel size (one group per uploaded set: phone, tablet, …).

    Play doesn't label the device of a set, so the largest same-size group is treated as the app's main set."""
    from app import store_details as sd
    out: Dict[str, List[dict]] = {}
    todo = []
    for pkg in dict.fromkeys(packages):
        hit = _cache.get(f"shots|{pkg}")
        if hit and hit[0] > time.time():
            out[pkg] = hit[1]
        else:
            todo.append(pkg)
    if todo:
        with httpx.Client(timeout=20) as client:
            for i in range(0, len(todo), 10):
                chunk = todo[i:i + 10]
                try:
                    res = sd._batch([[None, None, [[79]], sd._CTX, None, [[p, 7]]] for p in chunk], "en", country, client)
                except Exception:
                    continue
                for j, pkg in enumerate(chunk):
                    read = res.get(str(j + 1))
                    if not callable(read):
                        continue
                    groups = Counter()
                    for node in (sd._at(read(79), 0) or []):
                        w, h = sd._at(node, 2, 1), sd._at(node, 2, 0)
                        if isinstance(w, int) and isinstance(h, int) and w > 0 and h > 0:
                            groups[(w, h)] += 1
                    sets = [{"width": w, "height": h, "count": n, "orientation": "landscape" if w > h else "portrait"}
                            for (w, h), n in groups.most_common()]
                    out[pkg] = sets
                    _cache[f"shots|{pkg}"] = (time.time() + 24 * 3600, sets)
    return out


def keyword_relevance(term: str, app, ranked_terms: set, category_terms: set) -> Optional[str]:
    """Why a tracked keyword applies to this app, or None if it has nothing to do with it."""
    if term in ranked_terms:
        return "the app ranks for it"
    text = " ".join([app.name or "", app.description or "", app.primary_genre or "", " ".join(app.genres or [])]).lower()
    words = [w for w in re.findall(r"[a-z0-9]+", term.lower()) if len(w) >= 3 and w not in STOP]
    if words and all(re.search(r"\b" + re.escape(w), text) for w in words):
        return "its words appear in the listing"
    if term in category_terms:
        return "apps in its category rank for it"
    return None


# ------------------------------------------------------------------ listing audit
TITLE_LIMIT = {"ios": 30, "google_play": 30}
STOP = set("the a an and or to of in for with on your you is are it this that be as at by from our can all more game games play "
           "new now get will has have not but its it's out up so if no do just one".split())
GENERIC = set("world enjoy every best fun time like make way friends also many most much any each own other over into than "
              "them then they their there these those what when where which while who why how very well even ever first great "
              "help here keep let lot need only right same some start still take try use want way way works year years day "
              "today download downloads free features feature experience amazing awesome easy simple love player players "
              "never always become came come comes find give goes going good got know level levels life little look made "
              "more must next place real see show something thing things through top used using without".split())


def listing_audit(db, app, tracked_terms: List[str]) -> dict:
    from sqlalchemy import select
    from app.models import App
    title = app.name or ""
    desc = app.description or ""
    words = re.findall(r"[a-z0-9']+", desc.lower())
    lines = [l.strip() for l in desc.splitlines() if l.strip()]
    peers = list(db.scalars(select(App).where(App.store == app.store, App.primary_genre_id == app.primary_genre_id, App.id != app.id,
                                              App.rating_count.isnot(None)).order_by(App.rating_count.desc()).limit(12)))
    peer_words = [len(re.findall(r"[a-z0-9']+", (p.description or "").lower())) for p in peers if p.description]
    peer_titles = [len(p.name or "") for p in peers]
    peer_shots = [len(p.screenshots or []) for p in peers if p.screenshots]
    # keyword coverage: tracked keywords + the category's most common description terms the app doesn't use
    kw = []
    for t in tracked_terms:
        pat = r"\b" + re.escape(t) + r"\b"
        n = len(re.findall(pat, desc.lower()))
        kw.append({"term": t, "in_title": bool(re.search(pat, title.lower())), "description_mentions": n,
                   "density_pct": round(100 * n * max(1, len(t.split())) / max(1, len(words)), 2)})
    mine = Counter(w for w in words if w not in STOP and len(w) > 2)
    peer_terms = Counter()
    for p in peers:
        peer_terms.update({w for w in re.findall(r"[a-z0-9']+", (p.description or "").lower()) if w not in STOP and len(w) > 2})
    missing_terms = [w for w, c in peer_terms.most_common(80)
                     if c >= max(3, len(peers) // 3) and w not in mine and w not in GENERIC and len(w) >= 4][:12]
    # icon vs category leaders
    import concurrent.futures as cf
    with cf.ThreadPoolExecutor(8) as pool:   # image downloads only (no database work in threads)
        icon_future = pool.submit(icon_features, app.icon_url)
        peer_feats = list(pool.map(lambda p: icon_features(p.icon_url), peers[:8]))
        orient_future = pool.submit(screenshot_orientation, app.screenshots or [])
        peer_orients = list(pool.map(lambda p: screenshot_orientation(p.screenshots or []), peers[:5]))
        icon = icon_future.result()
        own_orient = orient_future.result()
    peer_icons = [(p, f) for p, f in zip(peers[:8], peer_feats) if f]
    similar = None
    if icon and peer_icons:
        dists = sorted(((_color_distance(icon["avg_rgb"], f["avg_rgb"]), p, f) for p, f in peer_icons), key=lambda x: x[0])
        uniq = sum(d for d, _, _ in dists) / len(dists)
        similar = {"uniqueness": round(min(1.0, uniq * 2.2), 2), "closest": {"id": dists[0][1].id, "name": dists[0][1].name,
                   "icon_url": dists[0][1].icon_url, "distance": round(dists[0][0], 2)},
                   "peer_dominant": Counter(f["dominant"][0]["color"] for _, f in peer_icons if f["dominant"]).most_common(3)}
    shots = app.screenshots or []
    orient = own_orient if shots else {}
    peer_orient = Counter()
    for o in peer_orients:
        peer_orient.update(o)
    # Compare like with like: each app's main screenshot set (largest group of same-size images, usually the phone
    # set). Leaders often add tablet/Chromebook sets on top, which would inflate a total-count comparison.
    sets, main_count, peer_main = [], len(shots), []
    if app.store == "google_play":
        by_pkg = play_screenshot_sets([app.external_id] + [p.external_id for p in peers], app.metadata_country or "us")
        sets = by_pkg.get(app.external_id) or []
        if sets:
            main_count = sets[0]["count"]
            orient = {sets[0]["orientation"]: sets[0]["count"]}
        peer_main = [by_pkg[p.external_id][0]["count"] for p in peers if by_pkg.get(p.external_id)]
        peer_orient = Counter()
        for p in peers:
            if by_pkg.get(p.external_id):
                peer_orient[by_pkg[p.external_id][0]["orientation"]] += 1
    else:
        peer_main = peer_shots   # App Store data here is the iPhone set only
    peer_main_median = int(median(peer_main)) if peer_main else None
    recs: List[dict] = []

    def rec(area, text, priority="medium"):
        recs.append({"area": area, "text": text, "priority": priority})
    limit = TITLE_LIMIT.get(app.store, 30)
    if len(title) < limit * 0.6:
        rec("Title", f"Title uses {len(title)} of {limit} characters; add a high-traffic keyword (see Keyword Traffic).", "high")
    if len(title) > limit:
        rec("Title", f"Title is {len(title)} characters; the store truncates after {limit}.", "high")
    for k in kw:
        if not k["in_title"] and k["description_mentions"] == 0:
            rec("Keywords", f"Tracked keyword “{k['term']}” is missing from the title and description.", "high")
        elif k["density_pct"] > 4:
            rec("Keywords", f"“{k['term']}” density is {k['density_pct']}%: above ~3% can read as keyword stuffing.", "medium")
    if peer_words and len(words) < 0.6 * median(peer_words):
        rec("Description", f"Description has {len(words)} words vs {int(median(peer_words))} for category leaders.", "medium")
    if lines and len(lines[0]) > 170:
        rec("Description", "First line is long; the first ~170 characters are what users see before “more”.", "low")
    if missing_terms:
        rec("Description", f"Common category terms you don't use: {', '.join(missing_terms[:6])}.", "low")
    if icon and similar and similar["uniqueness"] < 0.25:
        rec("Icon", f"Icon colors are very close to {similar['closest']['name']}; a more distinct palette helps it stand out in search.", "medium")
    if icon and icon["contrast"] < 0.3:
        rec("Icon", "Low icon contrast; small icons in search results may look flat.", "low")
    if peer_main_median and main_count < peer_main_median:
        rec("Screenshots", f"Main screenshot set has {main_count} images vs {peer_main_median} for category leaders' main sets.", "medium")
    if app.store == "ios" and len(shots) < 5:
        rec("Screenshots", "The App Store allows up to 10 screenshots; leaders typically use 5+.", "medium")
    if not shots:
        rec("Screenshots", "No screenshots collected; refresh the app.", "high")
    order = {"high": 0, "medium": 1, "low": 2}
    return {
        "app": {"id": app.id, "name": app.name, "store": app.store, "icon_url": app.icon_url, "primary_genre": app.primary_genre},
        "metadata": {"title": title, "title_length": len(title), "title_limit": limit,
                     "peer_title_median": int(median(peer_titles)) if peer_titles else None, "keywords": kw},
        "description": {"words": len(words), "lines": len(lines), "peer_median_words": int(median(peer_words)) if peer_words else None,
                        "first_line": lines[0][:300] if lines else "", "bullets": sum(1 for l in lines if re.match(r"^[•\-\*★✓✔]", l)),
                        "emoji": len(re.findall(r"[\U0001F300-\U0001FAFF☀-➿]", desc)),
                        "top_terms": [{"term": w, "count": c} for w, c in mine.most_common(20)], "missing_category_terms": missing_terms},
        "icon": {"url": app.icon_url, "features": icon, "vs_peers": similar, "peers": [{"id": p.id, "name": p.name, "icon_url": p.icon_url, "avg_hex": f["avg_hex"]} for p, f in peer_icons]},
        "screenshots": {"count": len(shots), "main_set": main_count, "sets": sets, "urls": shots[:10], "orientation": orient,
                        "peer_median": peer_main_median, "peer_total_median": int(median(peer_shots)) if peer_shots else None,
                        "peer_orientation": dict(peer_orient),
                        "basis": "main set (largest group of same-size screenshots, usually the phone set)" if app.store == "google_play"
                                 else "iPhone screenshots"},
        "recommendations": sorted(recs, key=lambda r: order[r["priority"]]),
        "peers": len(peers),
        "meta": {"provenance": "observed", "note": "Analysis of the public listing compared with the category's most-rated apps. Store ranking algorithms are not public; treat as guidance."},
    }
