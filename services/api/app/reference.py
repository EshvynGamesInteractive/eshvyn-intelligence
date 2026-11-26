"""Reference data: countries and Apple App Store genre IDs (public, from Apple's genre list)."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import Category, Country, DataSource, FeatureFlag

COUNTRIES = [
    ("us", "United States", "NA"), ("pk", "Pakistan", "APAC"), ("in", "India", "APAC"), ("gb", "United Kingdom", "EU"),
    ("ae", "United Arab Emirates", "MEA"), ("sa", "Saudi Arabia", "MEA"), ("ca", "Canada", "NA"), ("au", "Australia", "APAC"),
    ("de", "Germany", "EU"), ("fr", "France", "EU"), ("jp", "Japan", "APAC"), ("kr", "South Korea", "APAC"),
    ("br", "Brazil", "LATAM"), ("mx", "Mexico", "LATAM"), ("id", "Indonesia", "APAC"), ("tr", "Turkey", "EU"),
    ("bd", "Bangladesh", "APAC"), ("eg", "Egypt", "MEA"), ("ng", "Nigeria", "MEA"), ("ph", "Philippines", "APAC"),
]

# (external_id, name, parent, is_game)
APPLE_GENRES = [
    ("0", "Overall", None, False),
    ("6000", "Business", None, False), ("6001", "Weather", None, False), ("6002", "Utilities", None, False),
    ("6003", "Travel", None, False), ("6004", "Sports", None, False), ("6005", "Social Networking", None, False),
    ("6006", "Reference", None, False), ("6007", "Productivity", None, False), ("6008", "Photo & Video", None, False),
    ("6009", "News", None, False), ("6010", "Navigation", None, False), ("6011", "Music", None, False),
    ("6012", "Lifestyle", None, False), ("6013", "Health & Fitness", None, False), ("6014", "Games", None, True),
    ("6015", "Finance", None, False), ("6016", "Entertainment", None, False), ("6017", "Education", None, False),
    ("6018", "Books", None, False), ("6020", "Medical", None, False), ("6023", "Food & Drink", None, False),
    ("6024", "Shopping", None, False), ("6026", "Developer Tools", None, False), ("6027", "Graphics & Design", None, False),
    ("7001", "Action", "6014", True), ("7002", "Adventure", "6014", True), ("7003", "Casual", "6014", True),
    ("7004", "Board", "6014", True), ("7005", "Card", "6014", True), ("7006", "Casino", "6014", True),
    ("7009", "Family", "6014", True), ("7011", "Music (Games)", "6014", True), ("7012", "Puzzle", "6014", True),
    ("7013", "Racing", "6014", True), ("7014", "Role Playing", "6014", True), ("7015", "Simulation", "6014", True),
    ("7016", "Sports (Games)", "6014", True), ("7017", "Strategy", "6014", True), ("7018", "Trivia", "6014", True),
    ("7019", "Word", "6014", True),
]

GAME_SUBGENRES = [g[0] for g in APPLE_GENRES if g[2] == "6014"]
PUZZLE_GENRE_ID = "7012"

FEATURE_FLAGS = [
    ("ai_assistant", False, "AI analyst (Milestone 7). Requires ESHVYN_ANTHROPIC_API_KEY or OPENAI key."),
    ("estimates", False, "Download/revenue estimates (Milestone 3). Off until a calibrated model passes backtests."),
    ("public_signup", True, "Allow self-registration (internal use: first user becomes owner)."),
]


def seed_reference(db: Session) -> None:
    from collectors.registry import all_provider_infos

    for code, name, region in COUNTRIES:
        if not db.get(Country, code):
            db.add(Country(code=code, name=name, region=region))
    existing = {c.external_id for c in db.query(Category).filter_by(store="ios")}
    for ext, name, parent, is_game in APPLE_GENRES:
        if ext not in existing:
            db.add(Category(store="ios", external_id=ext, name=name, parent_external_id=parent, is_game=is_game))
    from app.play_ingest import PLAY_CATEGORIES
    from sqlalchemy import select
    for gid, name in PLAY_CATEGORIES:
        if not db.scalar(select(Category).where(Category.store == "google_play", Category.external_id == gid)):
            db.add(Category(store="google_play", external_id=gid, name=name,
                            parent_external_id="GAME" if gid.startswith("GAME_") else None,
                            is_game=gid.startswith("GAME")))
    for info in all_provider_infos():
        ds = db.get(DataSource, info.key)
        if not ds:
            db.add(DataSource(key=info.key, name=info.name, kind=info.kind, status=info.status,
                              terms_url=info.terms_url, notes=info.notes))
        else:
            ds.name, ds.notes, ds.terms_url = info.name, info.notes, info.terms_url
            if ds.status in ("active", "awaiting_provider"):
                ds.status = info.status
    from app.config import get_settings as _gs
    af = db.get(DataSource, "appfigures")
    if af:
        af.status = "active" if _gs().appfigures_token else "awaiting_provider"
    known = {i.key for i in all_provider_infos()} | {"eshvyn_estimation"}
    for ds in db.query(DataSource).all():
        if ds.key not in known and ds.status in ("active", "awaiting_provider"):
            ds.status = "disabled"
            ds.notes = (ds.notes + " " if ds.notes else "") + "(Retired: superseded by another provider entry.)"
    for key, enabled, desc in FEATURE_FLAGS:
        if not db.get(FeatureFlag, key):
            db.add(FeatureFlag(key=key, enabled=enabled, description=desc))
    db.commit()
