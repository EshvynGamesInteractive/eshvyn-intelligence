"""Offline tests for the Spyglass-style store-details parsers (no network)."""
from app import store_details as sd


def test_app_ads_parse_counts_direct_networks_and_invalid_lines():
    text = "\n".join([
        "# comment", "OWNERDOMAIN=example.com",
        "applovin.com, abc, DIRECT", "applovin.com, def, DIRECT, 123", "google.com, pub-111, DIRECT",
        "pubmatic.com, 9, RESELLER", "singularads, 548745, reseller", "vidazoo.com, 6a33,", "RESELLER, b6ad",
        "placeholder.example.com, x, DIRECT",
    ])
    out = sd._parse_app_ads(text)
    assert out["state"] == "ok"
    assert out["platforms"] == 3 and out["direct_lines"] == 3 and out["reseller_lines"] == 1
    assert [(n["name"], n["direct_count"]) for n in out["networks"]] == [("AppLovin", 2), ("Google AdMob / Ad Manager", 1)]
    assert out["admob_publisher_ids"] == ["pub-111"]
    assert [s["line"] for s in out["invalid_samples"]] == [7, 8, 9]
    assert out["owner_domain"] == "example.com"


def test_country_from_dsa_address():
    assert sd._country_from_address(["10 Anson Road", "Singapore 079903"]) == "SG"
    assert sd._country_from_address(["1 Main St", "Providence, RI 02903"]) == "US"
    assert sd._country_from_address(["Lahore 54000, Pakistan"]) == "PK"
    assert sd._country_from_address([]) is None


def test_play_reader_handles_sparse_tail_and_versions():
    read = sd._reader(["title", None, {"141": [[["4.7.0"]], [[[36]], [[[21, "5.0"]]]]]}])
    assert read(1) == "title" and read(3) is None
    v = sd._parse_version(read(141))
    assert v == {"version": "4.7.0", "min_sdk": 21, "min_android": "5.0", "target_sdk": 36}


def test_permissions_merge_loose_items_into_other():
    f75 = [None, None, [[["Camera", None, [[None, "take pictures"]]], ["Other", None, [[None, "full network access"]]],
                         [None, "receive data from Internet"]]]]
    groups = sd._parse_permissions(f75)
    assert [g["group"] for g in groups] == ["Camera", "Other"]
    assert groups[1]["items"] == ["full network access", "receive data from Internet"]


def test_registrable_domain_and_shared_hosts():
    assert sd._registrable("www.magictavern.com") == "magictavern.com"
    assert sd._registrable("games.studio.co.uk") == "studio.co.uk"
    assert sd.app_ads("https://www.facebook.com/somegame")["state"] == "unlocatable"
    assert sd.app_ads("")["state"] == "no_website"


def test_aso_card_matches_extension_formula():
    import datetime as dt
    today = dt.date(2026, 11, 27)
    # 35,000 installs, released 122 days ago -> 2.5 * 35000 / 122 = 717.2 (the extension card shows ~716-717)
    c = sd.aso_card("2026-07-28", 35000, "+92 300 1234567", True, today=today)
    assert c["per_day_text"] == "717" and c["age_tag"] == "MID" and c["account_type"] == "Organization"
    assert sd.aso_card("2026-11-10", 1_000_000, "", True, today=today)["per_day_text"] == "147K"
    assert sd.aso_card("2020-01-01", 10, "", True, today=today)["age_tag"] == "OLD"
    assert sd.aso_card("2026-11-27", 10, today=today)["per_day_text"] == "N/A"
    assert sd.aso_card(None, 10, today=today)["per_day_reason"] == "Release date is not available"
    assert sd.aso_card("2026-11-20", None, today=today)["account_type"] == "N/A"
