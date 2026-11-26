"""Registry of all data providers, including ones that are honestly *not yet available*.

Providers with status 'awaiting_provider' have a defined contract but no implementation.
Free Google Play public observations are separate from licensed estimate providers.
"""
from __future__ import annotations

from typing import Dict, List

from collectors.apple import AppleChartsProvider, AppleLookupProvider, AppleReviewsProvider
from collectors.base import ProviderInfo
from collectors.google_play import GooglePlayProvider

IMPLEMENTED = {
    GooglePlayProvider.info.key: GooglePlayProvider,
    AppleChartsProvider.info.key: AppleChartsProvider,
    AppleLookupProvider.info.key: AppleLookupProvider,
    AppleReviewsProvider.info.key: AppleReviewsProvider,
}

PLANNED: List[ProviderInfo] = [
    ProviderInfo("google_play_licensed", "Google Play licensed estimates & extended coverage", "licensed",
                 "https://play.google.com/about/developer-content-policy/",
                 "Optional licensed feed for metrics/coverage beyond public listings. Public charts and listings use google_play_public.",
                 requires_credentials=True, status="awaiting_provider"),
    ProviderInfo("app_store_connect", "App Store Connect API (owned apps)", "first_party",
                 "https://developer.apple.com/documentation/appstoreconnectapi",
                 "Ground-truth downloads/revenue for Eshvyn Games' own apps; used to calibrate estimates.",
                 requires_credentials=True, status="awaiting_provider"),
    ProviderInfo("google_play_console", "Google Play Developer Reporting (owned apps)", "first_party",
                 "https://developers.google.com/play/developer/reporting",
                 "Ground truth for owned apps.", requires_credentials=True, status="awaiting_provider"),
    ProviderInfo("steam_web_api", "Steam Web API & store API", "observed",
                 "https://steamcommunity.com/dev/apiterms", "Milestone 5: app list, reviews, current players.",
                 status="awaiting_provider"),
    ProviderInfo("meta_ad_library", "Meta Ad Library API", "observed",
                 "https://www.facebook.com/ads/library/api", "Milestone 4: needs a verified Meta developer token.",
                 requires_credentials=True, status="awaiting_provider"),
    ProviderInfo("google_ads_transparency", "Google Ads Transparency Center", "observed",
                 "https://adstransparency.google.com/", "Milestone 4: no official bulk API; evaluate BigQuery public dataset.",
                 status="awaiting_provider"),
    ProviderInfo("tiktok_commercial_content", "TikTok Commercial Content API", "observed",
                 "https://developers.tiktok.com/products/commercial-content-api", "Milestone 4: application required.",
                 requires_credentials=True, status="awaiting_provider"),
    ProviderInfo("admob_reporting", "Google AdMob Reporting API (owned apps)", "first_party",
                 "https://developers.google.com/admob/api", "Ad revenue ground truth for owned apps.",
                 requires_credentials=True, status="awaiting_provider"),
    ProviderInfo("opt_in_panel", "Eshvyn opt-in research panel", "first_party", "",
                 "Required for DAU/MAU, retention, demographics. Needs consent design + legal review.",
                 status="awaiting_provider"),
]


def all_provider_infos() -> List[ProviderInfo]:
    return [cls.info for cls in IMPLEMENTED.values()] + PLANNED


def provider_map() -> Dict[str, ProviderInfo]:
    return {p.key: p for p in all_provider_infos()}
