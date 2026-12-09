"""Ad previews from Google Ads Transparency: the real video/image, promoted game and CTA of an observed creative.

Google renders each creative with a preview script (content.js). We fetch that script once per creative and read
what it would display. Parsing is best effort: anything not found stays empty (never guessed).
"""
from __future__ import annotations

import html
import re
import time
from typing import Optional
from urllib.parse import unquote

import httpx

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
PREVIEW_HOST = "https://displayads-formats.googleusercontent.com/"
_last = [0.0]


class PreviewBlocked(RuntimeError):
    """Google refused preview requests (rate limit): stop for this run, retry on a later run."""


def _decode(js: str) -> str:
    """content.js embeds HTML as JS string escapes (\\x3c, \\x22) and HTML entities (&quot;, &amp;)."""
    s = re.sub(r"\\x([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), js)
    s = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), s)
    s = s.replace("\\/", "/")
    for _ in range(2):  # entities are sometimes escaped twice (&amp;quot;)
        s = html.unescape(s)
    return s


def _text(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


# Creatives keep the language they were built in; normalize the common store buttons to English.
CTA_EN = {
    "installieren": "Install", "installer": "Install", "instalar": "Install", "installa": "Install", "installeren": "Install",
    "yükle": "Install", "установить": "Install", "インストール": "Install", "설치": "Install", "安装": "Install", "تثبيت": "Install",
    "jetzt spielen": "Play now", "jouer": "Play now", "jugar": "Play now", "jogar": "Play now", "gioca": "Play now",
    "herunterladen": "Download", "télécharger": "Download", "descargar": "Download", "baixar": "Download",
}


def _cta(text: str) -> str:
    t = _text(text)
    return CTA_EN.get(t.casefold(), t)


def parse_preview(js: str) -> dict:
    s = _decode(js)
    out = {"video_id": "", "thumbnail": "", "image": "", "app_name": "", "cta": "", "store_url": "", "headline": ""}
    m = re.search(r"ytimg\.com/vi/([A-Za-z0-9_-]{11})/", s)
    if m:
        out["video_id"] = m.group(1)
        out["thumbnail"] = f"https://i.ytimg.com/vi/{m.group(1)}/hqdefault.jpg"
    if not out["video_id"]:
        imgs = (re.findall(r"https://tpc\.googlesyndication\.com/(?:archive/)?simgad/\d+", s)
                or [u.replace("\\", "") for u in re.findall(r"https://encrypted-tbn\d\.gstatic\.com/[^\"'\s)<>]+", s)])
        if imgs:
            out["image"] = imgs[0][:2000]
    m = re.search(r"ochAppName[^>]*>([^<]{1,120})<", s)
    if m:
        out["app_name"] = _text(m.group(1))
    m = re.search(r'class="[^"]*(?:install-button|cta-button|call-to-action)[^"]*"[^>]*>\s*<span[^>]*>([^<]{1,40})<', s)
    if m:
        out["cta"] = _cta(m.group(1))
    m = re.search(r"adurl=(https?%3A%2F%2F(?:play\.google\.com|apps\.apple\.com|itunes\.apple\.com)[^&\"'\s]+)", s)
    if m:
        out["store_url"] = unquote(m.group(1))[:500]
    m = re.search(r"ochTitle[^>]*>([^<]{2,150})<", s) or re.search(r"ochHeadline[^>]*>([^<]{2,150})<", s)
    if m:
        out["headline"] = _text(m.group(1))
    return out


def fetch_preview(url: str, client: Optional[httpx.Client] = None, min_gap: float = 2.0) -> dict:
    if not url.startswith(PREVIEW_HOST):
        raise ValueError("Not a Google ad preview URL")
    wait = min_gap - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    _last[0] = time.time()
    get = (client or httpx).get
    r = get(url + ("&" if "?" in url else "?") + "hl=en", headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"}, timeout=20)
    if r.status_code in (403, 429) or (r.status_code in (301, 302) and "/sorry/" in r.headers.get("location", "")):
        raise PreviewBlocked(f"Google preview server answered {r.status_code}")
    r.raise_for_status()
    return parse_preview(r.text)
