"""SDK Intelligence from app packages the user supplies (APK, XAPK/APKS bundles, IPA).

The app never downloads packages from Google Play or the App Store. Users upload files they are entitled to analyze
(their own builds, or packages a developer provided). We read the archive in place: native library names, DEX class
descriptors, iOS framework names and META-INF/*.version files give the game engine, SDKs and (where shipped) versions.
Only the scan result is stored; the uploaded file is deleted immediately.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import io
import os
import re
import tempfile
import zipfile
from collections import Counter, defaultdict
from typing import Dict, List, Optional, Tuple

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import App, AuditLog, RankSnapshot, SdkScan, User
from app.security import current_user, require_role

router = APIRouter(prefix="/api/sdk", tags=["sdk"])
MAX_BYTES = 600 * 1024 * 1024

# key: (name, category, dex/class prefixes, iOS framework / file markers, META-INF artifact substrings)
SDKS: Dict[str, Tuple[str, str, Tuple[str, ...], Tuple[str, ...], Tuple[str, ...]]] = {
    # mediation
    "applovin_max": ("AppLovin MAX", "Mediation", ("Lcom/applovin/mediation/",), ("AppLovinSDK.framework",), ("applovin-sdk",)),
    "levelplay": ("Unity LevelPlay (ironSource)", "Mediation", ("Lcom/ironsource/mediationsdk/", "Lcom/unity3d/mediation/"), ("IronSource.framework",), ("mediationsdk",)),
    "admob_mediation": ("Google AdMob Mediation", "Mediation", ("Lcom/google/android/gms/ads/mediation/",), ("GoogleMobileAdsMediation",), ()),
    "tradplus": ("TradPlus", "Mediation", ("Lcom/tradplus/",), ("TradPlusAds.framework",), ()),
    "topon": ("TopOn", "Mediation", ("Lcom/anythink/",), ("AnyThinkSDK.framework",), ()),
    "yandex_mediation": ("Yandex Mobile Ads Mediation", "Mediation", ("Lcom/yandex/mobile/ads/mediation/",), (), ()),
    # ad networks
    "admob": ("Google AdMob", "Ad network", ("Lcom/google/android/gms/ads/",), ("GoogleMobileAds.framework",), ("play-services-ads",)),
    "applovin": ("AppLovin", "Ad network", ("Lcom/applovin/sdk/",), ("AppLovinSDK.framework",), ("applovin-sdk",)),
    "unity_ads": ("Unity Ads", "Ad network", ("Lcom/unity3d/ads/", "Lcom/unity3d/services/"), ("UnityAds.framework",), ("unity-ads",)),
    "ironsource_ads": ("ironSource Ads", "Ad network", ("Lcom/ironsource/sdk/", "Lcom/ironsource/adapters/"), ("IronSource.framework",), ()),
    "meta_an": ("Meta Audience Network", "Ad network", ("Lcom/facebook/ads/",), ("FBAudienceNetwork.framework",), ("audience-network-sdk",)),
    "liftoff": ("Liftoff Monetize (Vungle)", "Ad network", ("Lcom/vungle/",), ("VungleAdsSDK.framework", "VungleSDK.framework"), ("vungle",)),
    "mintegral": ("Mintegral", "Ad network", ("Lcom/mbridge/msdk/", "Lcom/mintegral/"), ("MTGSDK.framework",), ()),
    "pangle": ("Pangle (TikTok)", "Ad network", ("Lcom/bytedance/sdk/openadsdk/",), ("BUAdSDK.framework", "PAGAdSDK.framework"), ()),
    "chartboost": ("Chartboost", "Ad network", ("Lcom/chartboost/",), ("ChartboostSDK.framework", "ChartboostMediationSDK.framework"), ()),
    "inmobi": ("InMobi", "Ad network", ("Lcom/inmobi/",), ("InMobiSDK.framework",), ()),
    "dt_exchange": ("Digital Turbine (Fyber)", "Ad network", ("Lcom/fyber/", "Lcom/digitalturbine/"), ("IASDKCore.framework",), ()),
    "moloco": ("Moloco", "Ad network", ("Lcom/moloco/sdk/",), ("MolocoSDK.framework",), ()),
    "bigo": ("Bigo Ads", "Ad network", ("Lsg/bigo/ads/",), ("BigoADS.framework",), ()),
    "yandex_ads": ("Yandex Mobile Ads", "Ad network", ("Lcom/yandex/mobile/ads/",), ("YandexMobileAds.framework",), ()),
    "adcolony": ("AdColony", "Ad network", ("Lcom/adcolony/",), ("AdColony.framework",), ()),
    "amazon_aps": ("Amazon Publisher Services", "Ad network", ("Lcom/amazon/device/ads/",), ("DTBiOSSDK.framework",), ()),
    "verve": ("Verve (PubNative)", "Ad network", ("Lnet/pubnative/",), ("HyBid.framework",), ()),
    "kidoz": ("Kidoz", "Ad network", ("Lcom/kidoz/",), (), ()),
    "superawesome": ("SuperAwesome", "Ad network", ("Ltv/superawesome/",), (), ()),
    # attribution
    "appsflyer": ("AppsFlyer", "Attribution", ("Lcom/appsflyer/",), ("AppsFlyerLib.framework",), ()),
    "adjust": ("Adjust", "Attribution", ("Lcom/adjust/sdk/",), ("AdjustSdk.framework", "Adjust.framework"), ()),
    "singular": ("Singular", "Attribution", ("Lcom/singular/sdk/",), ("Singular.framework",), ()),
    "branch": ("Branch", "Attribution", ("Lio/branch/",), ("Branch.framework", "BranchSDK.framework"), ()),
    "kochava": ("Kochava", "Attribution", ("Lcom/kochava/",), ("KochavaTracker.framework",), ()),
    "tenjin": ("Tenjin", "Attribution", ("Lcom/tenjin/",), ("TenjinSDK.framework",), ()),
    # analytics
    "firebase_analytics": ("Firebase Analytics", "Analytics", ("Lcom/google/firebase/analytics/",), ("FirebaseAnalytics.framework",), ("firebase-analytics",)),
    "gameanalytics": ("GameAnalytics", "Analytics", ("Lcom/gameanalytics/",), ("GameAnalytics.framework",), ()),
    "amplitude": ("Amplitude", "Analytics", ("Lcom/amplitude/",), ("Amplitude.framework", "AmplitudeSwift.framework"), ()),
    "mixpanel": ("Mixpanel", "Analytics", ("Lcom/mixpanel/",), ("Mixpanel.framework",), ()),
    "unity_analytics": ("Unity Analytics", "Analytics", ("Lcom/unity3d/services/analytics/", "Lcom/unity/services/analytics/"), (), ()),
    "devtodev": ("devtodev", "Analytics", ("Lcom/devtodev/",), (), ()),
    "facebook_sdk": ("Facebook SDK", "Analytics", ("Lcom/facebook/appevents/", "Lcom/facebook/FacebookSdk"), ("FBSDKCoreKit.framework",), ("facebook-core",)),
    # crash & performance
    "crashlytics": ("Firebase Crashlytics", "Crash reporting", ("Lcom/google/firebase/crashlytics/",), ("FirebaseCrashlytics.framework",), ("firebase-crashlytics",)),
    "sentry": ("Sentry", "Crash reporting", ("Lio/sentry/",), ("Sentry.framework",), ()),
    "bugsnag": ("Bugsnag", "Crash reporting", ("Lcom/bugsnag/",), ("Bugsnag.framework",), ()),
    # monetization / backend
    "play_billing": ("Google Play Billing", "Payments", ("Lcom/android/billingclient/",), (), ("billing",)),
    "revenuecat": ("RevenueCat", "Payments", ("Lcom/revenuecat/",), ("RevenueCat.framework",), ()),
    "unity_iap": ("Unity IAP", "Payments", ("Lcom/unity/purchasing/",), (), ()),
    "playfab": ("PlayFab", "Backend", ("Lcom/playfab/",), ("PlayFabSDK",), ()),
    "firebase_remote_config": ("Firebase Remote Config", "Backend", ("Lcom/google/firebase/remoteconfig/",), ("FirebaseRemoteConfig.framework",), ("firebase-config",)),
    "photon": ("Photon", "Backend", ("Lexitgames/client/photon/", "Lcom/exitgames/"), ("Photon",), ()),
    "play_games": ("Google Play Games Services", "Backend", ("Lcom/google/android/gms/games/",), (), ("play-services-games",)),
    # engagement
    "onesignal": ("OneSignal", "Engagement", ("Lcom/onesignal/",), ("OneSignal.framework", "OneSignalCore.framework"), ()),
    "fcm": ("Firebase Cloud Messaging", "Engagement", ("Lcom/google/firebase/messaging/",), ("FirebaseMessaging.framework",), ("firebase-messaging",)),
    "helpshift": ("Helpshift", "Engagement", ("Lcom/helpshift/",), ("HelpshiftX.framework",), ()),
    # consent
    "google_ump": ("Google UMP (consent)", "Consent", ("Lcom/google/android/ump/",), ("UserMessagingPlatform.framework",), ("user-messaging-platform",)),
    "didomi": ("Didomi", "Consent", ("Lio/didomi/",), ("Didomi.framework",), ()),
}
CATEGORY_ORDER = ["Mediation", "Ad network", "Attribution", "Analytics", "Crash reporting", "Payments", "Backend", "Engagement", "Consent"]

# (engine, archive name patterns)
ENGINES = [
    ("Unity", (r"lib/[^/]+/libunity\.so$", r"Frameworks/UnityFramework\.framework/", r"assets/bin/Data/")),
    ("Unreal Engine", (r"lib/[^/]+/libUE4\.so$", r"lib/[^/]+/libUnreal\.so$", r"\.app/[^/]+\.pak$", r"UE4Game")),
    ("Godot", (r"lib/[^/]+/libgodot_android\.so$", r"assets/.*\.pck$", r"\.app/.*\.pck$")),
    ("Cocos", (r"lib/[^/]+/libcocos2d\w*\.so$", r"lib/[^/]+/libcocos\w*\.so$", r"assets/res/.*\.ccbi$")),
    ("Defold", (r"lib/[^/]+/libdmengine\.so$",)),
    ("GameMaker", (r"lib/[^/]+/libyoyo\.so$", r"assets/game\.droid$")),
    ("Solar2D (Corona)", (r"lib/[^/]+/libcorona\.so$",)),
    ("libGDX", (r"lib/[^/]+/libgdx\.so$",)),
    ("Flutter", (r"lib/[^/]+/libflutter\.so$", r"Frameworks/Flutter\.framework/")),
    ("React Native", (r"assets/index\.android\.bundle$", r"lib/[^/]+/libreactnativejni\.so$", r"main\.jsbundle$")),
    ("Construct / HTML5", (r"assets/www/c3runtime\.js$", r"assets/www/c2runtime\.js$")),
    ("Cordova / Capacitor", (r"assets/www/cordova\.js$", r"assets/public/index\.html$")),
    ("Xamarin / .NET MAUI", (r"assemblies/assemblies\.blob$", r"lib/[^/]+/libmonodroid\.so$")),
]
UNITY_VERSION = re.compile(rb"(20[1-3]\d\.\d{1,2}\.\d{1,3}[abfpx]\d{1,3}|6000\.\d{1,2}\.\d{1,3}[abfpx]\d{1,3}|5\.\d\.\d+[abfp]\d+)")


def scan_archive(zf: zipfile.ZipFile, depth: int = 0) -> dict:
    names = zf.namelist()
    found: Dict[str, dict] = {}
    engine, engine_version, platform = "", "", "ios" if any(n.startswith("Payload/") for n in names) else "android"
    for eng, pats in ENGINES:
        if any(re.search(p, n) for p in pats for n in names):
            engine = eng
            break
    if engine == "Unity":
        for n in names:
            if n.endswith(("globalgamemanagers", "data.unity3d", "unity default resources")) and zf.getinfo(n).file_size:
                with zf.open(n) as fh:
                    m = UNITY_VERSION.search(fh.read(4096))
                if m:
                    engine_version = m.group(1).decode()
                    break
    if engine == "" and any(n.endswith("libil2cpp.so") for n in names):
        engine = "Unity"
    # versions from META-INF/<group>_<artifact>.version files (AndroidX / Google / many vendors ship them)
    versions: Dict[str, str] = {}
    for n in names:
        if n.startswith("META-INF/") and n.endswith(".version") and zf.getinfo(n).file_size < 200:
            with zf.open(n) as fh:
                versions[n[9:-8].lower()] = fh.read().decode("utf-8", "ignore").strip()[:40]
    dex = [n for n in names if re.fullmatch(r"classes\d*\.dex", n)]
    blobs = []
    for n in dex[:40]:
        with zf.open(n) as fh:
            blobs.append(fh.read())
    joined_names = "\n".join(names)
    for key, (name, cat, prefixes, markers, artifacts) in SDKS.items():
        hit = any(p.encode() in b for p in prefixes for b in blobs) or any(m in joined_names for m in markers)
        if not hit:
            continue
        ver = next((v for a, v in versions.items() for s in artifacts if s and s in a), "")
        found[key] = {"key": key, "name": name, "category": cat, "version": ver}
    # nested split APKs (XAPK / APKS / APKM)
    if depth == 0:
        for n in names:
            if n.endswith(".apk"):
                with zf.open(n) as fh:
                    data = fh.read()
                try:
                    inner = scan_archive(zipfile.ZipFile(io.BytesIO(data)), depth=1)
                except zipfile.BadZipFile:
                    continue
                engine = engine or inner["engine"]
                engine_version = engine_version or inner["engine_version"]
                for s in inner["sdks"]:
                    found.setdefault(s["key"], s)
                    if s["version"] and not found[s["key"]]["version"]:
                        found[s["key"]]["version"] = s["version"]
    # a mediation SDK implies its own network SDK; don't double count the bare AppLovin network when MAX is present
    if "applovin_max" in found and "applovin" in found:
        found["applovin"]["note"] = "bundled with AppLovin MAX"
    sdks = sorted(found.values(), key=lambda s: (CATEGORY_ORDER.index(s["category"]), s["name"]))
    return {"engine": engine or "Native / unknown", "engine_version": engine_version, "platform": platform, "sdks": sdks,
            "files": len(names), "dex_files": len(dex)}


def scan_out(s: SdkScan, apps: Dict[int, App]) -> dict:
    a = apps.get(s.app_id) if s.app_id else None
    return {"id": s.id, "app_id": s.app_id, "app_name": a.name if a else None, "icon_url": a.icon_url if a else None,
            "label": s.label, "version": s.version, "platform": s.platform, "file_name": s.file_name, "size": s.size,
            "sha256": s.file_sha256, "engine": s.engine, "engine_version": s.engine_version, "sdks": s.sdks,
            "scanned_at": s.scanned_at.isoformat() + "Z"}


@router.post("/scan")
async def scan(request: Request, label: str = Query("", max_length=200), version: str = Query("", max_length=60),
               app_id: Optional[int] = None, file_name: str = Query("", max_length=300),
               user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    """Upload the raw package bytes as the request body (application/octet-stream)."""
    if app_id is not None and not db.get(App, app_id):
        raise HTTPException(404, "App not found")
    h, size = hashlib.sha256(), 0
    fd, path = tempfile.mkstemp(suffix=".pkg")
    try:
        with os.fdopen(fd, "wb") as out:
            async for chunk in request.stream():
                size += len(chunk)
                if size > MAX_BYTES:
                    raise HTTPException(413, "File is larger than 600 MB")
                h.update(chunk)
                out.write(chunk)
        if size == 0:
            raise HTTPException(422, "Empty file")
        try:
            with zipfile.ZipFile(path) as zf:
                result = scan_archive(zf)
        except zipfile.BadZipFile:
            raise HTTPException(422, "Not an APK, XAPK, APKS or IPA file (they are ZIP archives)")
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
    app = db.get(App, app_id) if app_id else None
    s = SdkScan(org_id=user.org_id, app_id=app_id, label=(label.strip() or (app.name if app else file_name) or "Unnamed package")[:200],
                version=version.strip(), platform=result["platform"], file_name=file_name[:300], file_sha256=h.hexdigest(), size=size,
                engine=result["engine"], engine_version=result["engine_version"], sdks=result["sdks"])
    db.add(s)
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="sdk.scan", meta={"label": s.label, "sdks": len(result["sdks"]), "sha256": s.file_sha256}))
    db.commit()
    return {**scan_out(s, {app.id: app} if app else {}), "files": result["files"], "dex_files": result["dex_files"]}


@router.delete("/scans/{scan_id}")
def delete_scan(scan_id: int, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    s = db.get(SdkScan, scan_id)
    if not s or s.org_id != user.org_id:
        raise HTTPException(404, "Scan not found")
    db.delete(s)
    db.commit()
    return {"ok": True}


def _pk_app_ids(db: Session) -> set:
    ids = set()
    for store, cat in (("google_play", "GAME"), ("ios", "6014")):
        for chart in ("free", "grossing", "paid"):
            hour = db.scalar(select(func.max(RankSnapshot.captured_hour)).where(RankSnapshot.store == store, RankSnapshot.country == "pk",
                                                                               RankSnapshot.category_id == cat, RankSnapshot.chart == chart))
            if hour:
                ids |= set(db.scalars(select(RankSnapshot.app_id).where(RankSnapshot.store == store, RankSnapshot.country == "pk",
                                                                        RankSnapshot.category_id == cat, RankSnapshot.chart == chart,
                                                                        RankSnapshot.captured_hour == hour)))
    return ids


@router.get("/overview")
def overview(scope: str = Query("all", pattern="^(all|pk)$"), user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Everything the SDK pages need: catalog, scans, latest scan per package, adoption, engines, mediation, timelines."""
    scans = db.scalars(select(SdkScan).where(SdkScan.org_id == user.org_id).order_by(SdkScan.scanned_at)).all()
    pk_ids = _pk_app_ids(db) if scope == "pk" else None
    if pk_ids is not None:
        scans = [s for s in scans if s.app_id in pk_ids]
    apps = {a.id: a for a in db.scalars(select(App).where(App.id.in_({s.app_id for s in scans if s.app_id})))} if scans else {}
    ident = lambda s: f"app:{s.app_id}" if s.app_id else f"label:{s.label.lower()}"
    latest: Dict[str, SdkScan] = {}
    history: Dict[str, List[SdkScan]] = defaultdict(list)
    for s in scans:
        latest[ident(s)] = s
        history[ident(s)].append(s)
    packages = list(latest.values())
    n = len(packages)
    usage = Counter(x["key"] for s in packages for x in s.sdks)
    catalog = []
    for key, (name, cat, *_r) in SDKS.items():
        users = [s for s in packages if any(x["key"] == key for x in s.sdks)]
        vers = Counter(next((x["version"] for x in s.sdks if x["key"] == key), "") or "unknown" for s in users)
        catalog.append({"key": key, "name": name, "category": cat, "apps": len(users), "share_pct": round(len(users) / n * 100, 1) if n else None,
                        "versions": [{"version": v, "apps": c} for v, c in vers.most_common()],
                        "app_list": [{"scan_id": s.id, "label": s.label, "app_id": s.app_id, "version": next((x["version"] for x in s.sdks if x["key"] == key), "")} for s in users]})
    cat_share = {}
    for cat in CATEGORY_ORDER:
        rows = [c for c in catalog if c["category"] == cat and c["apps"]]
        tot = sum(c["apps"] for c in rows)
        cat_share[cat] = [{"key": c["key"], "name": c["name"], "apps": c["apps"], "share_of_category_pct": round(c["apps"] / tot * 100, 1)} for c in sorted(rows, key=lambda c: -c["apps"])]
    engines = Counter(s.engine for s in packages)
    engine_versions = Counter(f"{s.engine} {s.engine_version}".strip() for s in packages if s.engine_version)
    mediation = Counter()
    for s in packages:
        meds = [x["name"] for x in s.sdks if x["category"] == "Mediation"]
        mediation["No mediation SDK found" if not meds else " + ".join(sorted(meds))] += 1
    # adoption by scan month: share of packages whose latest scan up to that month contains the SDK
    months = sorted({s.scanned_at.strftime("%Y-%m") for s in scans})
    adoption = []
    for m in months:
        snap = {}
        for s in scans:
            if s.scanned_at.strftime("%Y-%m") <= m:
                snap[ident(s)] = s
        tot = len(snap)
        row = {"month": m, "packages": tot}
        for key, c in usage.most_common(12):
            row[SDKS[key][0]] = round(sum(1 for s in snap.values() if any(x["key"] == key for x in s.sdks)) / tot * 100, 1) if tot else None
        adoption.append(row)
    timelines = []
    for k, hs in history.items():
        events, prev = [], None
        for s in hs:
            cur = {x["key"]: x for x in s.sdks}
            if prev is None:
                events.append({"scan_id": s.id, "version": s.version, "date": s.scanned_at.date().isoformat(), "added": [x["name"] for x in cur.values()], "removed": [], "updated": [], "first": True})
            else:
                pk = {x["key"]: x for x in prev.sdks}
                events.append({"scan_id": s.id, "version": s.version, "date": s.scanned_at.date().isoformat(), "first": False,
                               "added": [cur[x]["name"] for x in cur.keys() - pk.keys()], "removed": [pk[x]["name"] for x in pk.keys() - cur.keys()],
                               "updated": [f"{cur[x]['name']} {pk[x]['version'] or '?'} → {cur[x]['version'] or '?'}" for x in cur.keys() & pk.keys()
                                           if cur[x]["version"] != pk[x]["version"]],
                               "engine_change": f"{prev.engine} {prev.engine_version} → {s.engine} {s.engine_version}" if (prev.engine, prev.engine_version) != (s.engine, s.engine_version) else None})
            prev = s
        timelines.append({"package": hs[-1].label, "app_id": hs[-1].app_id, "scans": len(hs), "events": events})
    return {"packages": n, "scans": [scan_out(s, apps) for s in reversed(scans)], "latest": [scan_out(s, apps) for s in packages],
            "catalog": sorted(catalog, key=lambda c: (-c["apps"], CATEGORY_ORDER.index(c["category"]), c["name"])),
            "categories": CATEGORY_ORDER, "category_share": cat_share,
            "engines": [{"engine": e, "apps": c, "share_pct": round(c / n * 100, 1)} for e, c in engines.most_common()],
            "engine_versions": [{"engine": e, "apps": c} for e, c in engine_versions.most_common(20)],
            "mediation": [{"stack": m, "apps": c, "share_pct": round(c / n * 100, 1)} for m, c in mediation.most_common()],
            "adoption": adoption, "timelines": sorted(timelines, key=lambda t: t["package"].lower()),
            "scope": scope, "pk_charting_apps": len(pk_ids) if pk_ids is not None else None,
            "meta": {"note": "Covers only packages your team scanned; shares are of scanned packages, not the whole store. "
                             "Detection reads class names, native libraries and framework names; obfuscated or server-side SDKs can be missed. "
                             "Versions appear only when the package ships a META-INF version file or Unity version string.",
                     "signatures": len(SDKS)}}
