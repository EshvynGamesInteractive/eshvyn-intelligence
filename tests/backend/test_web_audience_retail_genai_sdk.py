import datetime as dt
import io
import json
import zipfile

import httpx

from app.models import App, Organization, TrackedApp, TrackedWebsite, User
from app.routers import genai, intel_data
from app.routers.sdk_intel import scan_archive


def d(n):
    return (dt.date.today() - dt.timedelta(days=n)).isoformat()


# ---------------------------------------------------------------- web dataset
GA4 = "\n".join([
    "# GA4 export",
    "Date,Hostname,Session default channel group,Session source,Device category,Country,Sessions,Total users,Key events",
    f"{d(2).replace('-', '')},www.mygame.com,Organic Search,google,mobile,PK,100,80,5",
    f"{d(2).replace('-', '')},mygame.com,Referral,chatgpt.com,desktop,US,20,15,2",
    f"{d(1).replace('-', '')},mygame.com,Paid Search,google,mobile,PK,50,,1",
])


def test_web_import_ga4_preview_then_summary(client, owner):
    prev = client.post("/api/intel/web/import", json={"csv": GA4, "source": "GA4"}).json()
    assert prev["preview"] and prev["rows"] == 3
    assert client.get("/api/intel/web/summary").json()["totals"]["rows"] == 0      # preview saves nothing
    done = client.post("/api/intel/web/import", json={"csv": GA4, "source": "GA4", "preview": False}).json()
    assert done["new"] == 3
    again = client.post("/api/intel/web/import", json={"csv": GA4, "source": "GA4", "preview": False}).json()
    assert again["replaced"] == 3 and again["new"] == 0                               # re-import replaces, no double count
    s = client.get("/api/intel/web/summary", params={"group": "channel"}).json()
    t = s["totals"]
    assert t["visits"] == 170 and t["users"] == 95 and t["users_rows"] == 2           # blank users stays unknown
    assert t["visits_per_user"] == round(120 / 95, 3)                                  # paired rows only
    assert s["groups"][0]["name"] == "Organic Search" and s["groups"][0]["share_pct"] == round(100 / 170 * 100, 2)
    ai = client.get("/api/intel/web/summary", params={"group": "ai_platform", "nonempty": "ai_platform"}).json()
    assert ai["totals"]["visits"] == 20 and ai["groups"][0]["name"] == "ChatGPT"
    mob = client.get("/api/intel/web/summary", params={"contains": json.dumps({"device": ["mobile"]})}).json()
    assert mob["totals"]["visits"] == 150
    assert s["values"]["site"] == ["mygame.com"]                                       # www. and case normalised


def test_web_import_rejects_bad_rows(client, owner):
    r = client.post("/api/intel/web/import", json={"csv": "date,site,visits\n2020-01-01,a.com,-5", "source": "x"})
    assert r.status_code == 422 and "nonnegative" in r.text
    r = client.post("/api/intel/web/import", json={"csv": "date,visits\n2020-01-01,5", "source": "x"})
    assert r.status_code == 422 and "site" in r.text
    ok = client.post("/api/intel/web/import", json={"csv": "date,visits\n2020-01-01,5", "source": "x", "default_site": "https://Example.com/path"})
    assert ok.status_code == 200 and ok.json()["sample"][0]["site"] == "example.com"
    future = (dt.date.today() + dt.timedelta(days=3)).isoformat()
    assert client.post("/api/intel/web/import", json={"csv": f"date,site,visits\n{future},a.com,1", "source": "x"}).status_code == 422
    dup = "date,site,visits\n2020-01-01,a.com,1\n2020-01-01,a.com,2"
    assert "duplicate" in client.post("/api/intel/web/import", json={"csv": dup, "source": "x"}).text


# ---------------------------------------------------------------- audience + retail
def test_audience_wide_ga4_age_export_and_validation(client, owner):
    csv = f"Date,App,Age,Total users,Conversions\n{d(3)},My Game,18-24,500,10\n{d(3)},My Game,25-34,300,\n"
    done = client.post("/api/intel/audience/import", json={"csv": csv, "source": "GA4 demographics", "preview": False}).json()
    assert done["rows"] == 2
    s = client.get("/api/intel/audience/summary", params={"group": "segment", "filters": json.dumps({"dimension": "age"})}).json()
    assert [g["name"] for g in s["groups"]] == ["18-24", "25-34"] and s["groups"][0]["share_pct"] == 62.5
    assert s["totals"]["conversion_rate"] == 2.0                                        # 10 / 500 on paired rows
    bad = client.post("/api/intel/audience/import", json={"csv": f"date,property,dimension,segment,users\n{d(1)},G,zodiac,leo,5", "source": "x"})
    assert bad.status_code == 422 and "dimension must be one of" in bad.text


def test_retail_currency_required_and_roas(client, owner):
    no_cur = client.post("/api/intel/retail/import", json={"csv": f"date,retailer,brand,spend\n{d(1)},Amazon,Acme,10", "source": "x"})
    assert no_cur.status_code == 422
    csv = (f"date,retailer,brand,channel_type,search_term,impressions,clicks,spend,sales,currency\n"
           f"{d(1)},Amazon,Acme,Sponsored Products,toy car,1000,50,20,100,USD\n"
           f"{d(1)},Daraz,Acme,off-site,,500,5,1000,,PKR\n")
    client.post("/api/intel/retail/import", json={"csv": csv, "source": "Amazon Ads", "preview": False})
    t = client.get("/api/intel/retail/summary", params={"group": "channel_type"}).json()
    assert t["totals"]["spend"] == {"USD": 20.0, "PKR": 1000.0}                         # currencies never summed together
    assert t["totals"]["roas"]["USD"] == 5.0 and t["totals"]["roas"]["PKR"] is None
    assert t["totals"]["ctr"] == round(55 / 1500 * 100, 3)
    assert {g["name"] for g in t["groups"]} == {"onsite", "offsite"}


# ---------------------------------------------------------------- websites (Tranco)
class R:
    def __init__(self, status, data):
        self.status_code, self._d = status, data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("x", request=None, response=None)

    def json(self):
        return self._d


def test_tranco_ranks_merge_and_errors(db):
    s = TrackedWebsite(org_id=1, domain="example.com", ranks={"2026-01-01": 900})
    intel_data.fetch_tranco(s, get=lambda url: R(200, {"ranks": [{"date": "2026-02-01", "rank": 800}]}))
    assert s.ranks == {"2026-01-01": 900, "2026-02-01": 800} and s.rank_error == ""
    intel_data.fetch_tranco(s, get=lambda url: R(429, {}))
    assert "rate limit" in s.rank_error and len(s.ranks) == 2
    out = intel_data.site_out(s, {})
    assert out["rank"] == 800 and out["rank_change_28d"] == 100


def test_add_site_validates_domain(client, owner, monkeypatch):
    monkeypatch.setattr(intel_data, "fetch_tranco", lambda s, get=None: None)
    assert client.post("/api/intel/websites", json={"domain": "not a domain"}).status_code == 422
    r = client.post("/api/intel/websites", json={"domain": "https://www.Rival.com/x", "kind": "competitor"}).json()
    assert r["domain"] == "rival.com"
    assert client.get("/api/intel/websites").json()["data"][0]["domain"] == "rival.com"


# ---------------------------------------------------------------- generative AI
def test_mentions_are_whole_word_and_aliases(db):
    from app.models import AiBrand
    b = [AiBrand(name="Ludo King", aliases=["LudoKing"]), AiBrand(name="Carrom", aliases=[])]
    m = genai.find_mentions("Try LudoKing first, then Carrom Pool. Not carromania.", b)
    assert m["Ludo King"] == 4 and m["Carrom"] is not None
    assert genai.find_mentions("carromania", b)["Carrom"] is None


def test_panel_run_and_visibility(client, owner, monkeypatch):
    monkeypatch.setattr(genai, "local_models", lambda: {"available": True, "models": ["llama3.2"]})
    answers = iter(["Ludo Star is great, Ludo King too.", "Nothing relevant here."])
    monkeypatch.setattr(genai, "generate", lambda *a, **k: next(answers))
    client.post("/api/genai/brands", json={"name": "Ludo King", "kind": "own"})
    client.post("/api/genai/brands", json={"name": "Ludo Star"})
    client.post("/api/genai/prompts", json={"prompt": "Best ludo game?", "category": "Board"})
    client.post("/api/genai/prompts", json={"prompt": "Best puzzle game?", "category": "Puzzle"})
    assert client.post("/api/genai/panel/run", json={"model": "missing"}).status_code == 422
    assert client.post("/api/genai/panel/run", json={"model": "llama3.2"}).json()["ran"] == 2
    v = client.get("/api/genai/visibility").json()
    king = next(b for b in v["overall"] if b["brand"] == "Ludo King")
    star = next(b for b in v["overall"] if b["brand"] == "Ludo Star")
    assert king["mention_rate_pct"] == 50.0 and king["avg_rank"] == 2 and star["avg_rank"] == 1
    assert king["share_of_voice_pct"] == 50.0 and {c["category"] for c in v["by_category"]} == {"Board", "Puzzle"}


def test_assistant_requires_running_model_and_saves_evidence(client, owner, monkeypatch):
    monkeypatch.setattr(genai, "local_models", lambda: {"available": False, "models": [], "message": "Ollama is not running."})
    r = client.post("/api/genai/assistant/run", json={"kind": "roadmap", "model": "llama3.2"})
    assert r.status_code == 503 and "Ollama" in r.text
    monkeypatch.setattr(genai, "local_models", lambda: {"available": True, "models": ["llama3.2"]})
    seen = {}
    monkeypatch.setattr(genai, "generate", lambda model, system, prompt, **k: seen.setdefault("p", prompt) and "## Month 1\n- Idea")
    rep = client.post("/api/genai/assistant/run", json={"kind": "roadmap", "model": "llama3.2"}).json()
    assert rep["text"].startswith("## Month 1") and "opportunity_concepts" in rep["context"]
    assert "EVIDENCE" in seen["p"]
    assert client.get("/api/genai/assistant/reports").json()["data"][0]["kind"] == "roadmap"
    assert client.post("/api/genai/assistant/run", json={"kind": "ask", "model": "llama3.2", "question": ""}).status_code == 422


# ---------------------------------------------------------------- SDK scans
def apk(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for n, data in files.items():
            z.writestr(n, data)
    return buf.getvalue()


UNITY_APK = {
    "lib/arm64-v8a/libunity.so": b"x", "lib/arm64-v8a/libil2cpp.so": b"x",
    "assets/bin/Data/globalgamemanagers": b"\x00\x00\x00\x002022.3.21f1\x00",
    "classes.dex": b"dex\nLcom/applovin/mediation/MaxAdView;Lcom/applovin/sdk/AppLovinSdk;Lcom/google/android/gms/ads/AdView;Lcom/appsflyer/AppsFlyerLib;",
    "META-INF/com.google.android.gms_play-services-ads.version": b"23.1.0",
}


def test_scan_archive_detects_engine_sdks_versions():
    r = scan_archive(zipfile.ZipFile(io.BytesIO(apk(UNITY_APK))))
    keys = {s["key"]: s for s in r["sdks"]}
    assert r["engine"] == "Unity" and r["engine_version"] == "2022.3.21f1" and r["platform"] == "android"
    assert {"applovin_max", "applovin", "admob", "appsflyer"} <= set(keys)
    assert keys["admob"]["version"] == "23.1.0" and r["sdks"][0]["category"] == "Mediation"


def test_scan_xapk_nested_and_ios():
    xapk = apk({"manifest.json": b"{}", "base.apk": apk({"lib/arm64-v8a/libgodot_android.so": b"x", "classes.dex": b"Lcom/unity3d/ads/UnityAds;"})})
    r = scan_archive(zipfile.ZipFile(io.BytesIO(xapk)))
    assert r["engine"] == "Godot" and [s["key"] for s in r["sdks"]] == ["unity_ads"]
    ipa = apk({"Payload/G.app/Frameworks/UnityFramework.framework/UnityFramework": b"x", "Payload/G.app/Frameworks/AppLovinSDK.framework/A": b"x"})
    r = scan_archive(zipfile.ZipFile(io.BytesIO(ipa)))
    assert r["platform"] == "ios" and r["engine"] == "Unity" and "applovin_max" in {s["key"] for s in r["sdks"]}


def test_scan_endpoint_timeline_and_overview(client, owner, db):
    org, user = db.query(Organization).first(), db.query(User).first()
    a = App(store="google_play", external_id="com.my.game", name="My Game", is_game=True)
    db.add(a); db.commit()
    assert client.post("/api/sdk/scan", content=b"not a zip").status_code == 422
    v1 = client.post("/api/sdk/scan", params={"app_id": a.id, "version": "1.0", "file_name": "g.apk"}, content=apk(UNITY_APK)).json()
    assert v1["label"] == "My Game" and v1["engine"] == "Unity"
    v2files = dict(UNITY_APK)
    v2files["classes.dex"] = b"Lcom/applovin/mediation/X;Lcom/applovin/sdk/Y;Lcom/google/android/gms/ads/Z;Lcom/adjust/sdk/A;"
    v2files["META-INF/com.google.android.gms_play-services-ads.version"] = b"23.2.0"
    client.post("/api/sdk/scan", params={"app_id": a.id, "version": "1.1"}, content=apk(v2files))
    o = client.get("/api/sdk/overview").json()
    assert o["packages"] == 1 and len(o["scans"]) == 2                                  # latest scan per app counts once
    ev = o["timelines"][0]["events"][1]
    assert ev["added"] == ["Adjust"] and ev["removed"] == ["AppsFlyer"] and ev["updated"] == ["Google AdMob 23.1.0 → 23.2.0"]
    assert o["engines"][0] == {"engine": "Unity", "apps": 1, "share_pct": 100.0}
    assert o["mediation"][0]["stack"] == "AppLovin MAX"
    assert client.get("/api/sdk/overview", params={"scope": "pk"}).json()["packages"] == 0   # not charting in PK


def test_digital_ads_channel_filter(client, owner):
    base = {"advertiser": "Acme", "format": "video", "source_url": "https://example.com/a", "first_seen": d(5), "last_seen": d(1)}
    client.post("/api/advertising/creatives", json={**base, "title": "A", "network": "Meta", "placement": "Instagram Reels"})
    client.post("/api/advertising/creatives", json={**base, "title": "B", "network": "TikTok"})
    ig = client.get("/api/advertising/analysis", params={"channel": "instagram"}).json()
    assert [c["title"] for c in ig["creatives"]] == ["A"]
    tt = client.get("/api/advertising/analysis", params={"channel": "tiktok,pangle"}).json()
    assert [c["title"] for c in tt["creatives"]] == ["B"]
