"""Relational model for Eshvyn Intelligence (portable across SQLite and PostgreSQL).

Milestone 1-2 tables are fully used. Later-milestone tables (estimates, model versions,
SDKs, creatives) exist so provider/estimation contracts are stable from day one.
"""
from __future__ import annotations

import datetime as dt
from typing import List, Optional

from sqlalchemy import (JSON, Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text,
                        UniqueConstraint, BigInteger)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)


# ---------------------------------------------------------------- tenancy / auth
class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    plan: Mapped[str] = mapped_column(String(40), default="internal")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"))
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200), default="")
    password_hash: Mapped[str] = mapped_column(String(300))
    role: Mapped[str] = mapped_column(String(20), default="member")  # owner|admin|analyst|member|viewer
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)
    last_login_at: Mapped[Optional[dt.datetime]] = mapped_column(DateTime, nullable=True)
    org: Mapped[Organization] = relationship()


class ApiKey(Base):
    __tablename__ = "api_keys"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(100))
    prefix: Mapped[str] = mapped_column(String(16), index=True)
    key_hash: Mapped[str] = mapped_column(String(300))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)
    last_used_at: Mapped[Optional[dt.datetime]] = mapped_column(DateTime, nullable=True)
    revoked_at: Mapped[Optional[dt.datetime]] = mapped_column(DateTime, nullable=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    user_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    action: Mapped[str] = mapped_column(String(100))
    target: Mapped[str] = mapped_column(String(300), default="")
    meta: Mapped[dict] = mapped_column(JSON, default=dict)
    at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow, index=True)


class FeatureFlag(Base):
    __tablename__ = "feature_flags"
    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    description: Mapped[str] = mapped_column(Text, default="")


# ---------------------------------------------------------------- reference
class Country(Base):
    __tablename__ = "countries"
    code: Mapped[str] = mapped_column(String(2), primary_key=True)  # lower-case ISO-3166 alpha-2
    name: Mapped[str] = mapped_column(String(100))
    region: Mapped[str] = mapped_column(String(20), default="")


class Category(Base):
    __tablename__ = "categories"
    __table_args__ = (UniqueConstraint("store", "external_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    store: Mapped[str] = mapped_column(String(20))  # ios|google_play|steam
    external_id: Mapped[str] = mapped_column(String(40))  # Apple genre id e.g. '6014', '0' = overall
    name: Mapped[str] = mapped_column(String(100))
    parent_external_id: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    is_game: Mapped[bool] = mapped_column(Boolean, default=False)


# ---------------------------------------------------------------- provenance
class DataSource(Base):
    __tablename__ = "data_sources"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)  # e.g. 'apple_itunes_rss'
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(30))  # observed|licensed|first_party|estimated
    status: Mapped[str] = mapped_column(String(30), default="active")  # active|awaiting_provider|disabled|error
    terms_url: Mapped[str] = mapped_column(String(500), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    last_success_at: Mapped[Optional[dt.datetime]] = mapped_column(DateTime, nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="")


class CollectionJob(Base):
    __tablename__ = "collection_jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    source_key: Mapped[str] = mapped_column(ForeignKey("data_sources.key"))
    job_type: Mapped[str] = mapped_column(String(60))
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="queued")  # queued|running|succeeded|failed|partial
    started_at: Mapped[Optional[dt.datetime]] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[Optional[dt.datetime]] = mapped_column(DateTime, nullable=True)
    requests_made: Mapped[int] = mapped_column(Integer, default=0)
    records_written: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow, index=True)


# ---------------------------------------------------------------- entities
class Publisher(Base):
    __tablename__ = "publishers"
    __table_args__ = (UniqueConstraint("store", "external_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    store: Mapped[str] = mapped_column(String(20))
    external_id: Mapped[str] = mapped_column(String(80))  # Apple artistId
    name: Mapped[str] = mapped_column(String(300), index=True)
    seller_name: Mapped[str] = mapped_column(String(300), default="")
    website: Mapped[str] = mapped_column(String(500), default="")
    country: Mapped[Optional[str]] = mapped_column(String(2), nullable=True)
    country_source: Mapped[str] = mapped_column(String(40), default="unknown")
    store_url: Mapped[str] = mapped_column(String(500), default="")
    first_seen: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)
    apps: Mapped[List["App"]] = relationship(back_populates="publisher")


class App(Base):
    __tablename__ = "apps"
    __table_args__ = (UniqueConstraint("store", "external_id"), Index("ix_apps_genre", "primary_genre_id"))
    id: Mapped[int] = mapped_column(primary_key=True)
    store: Mapped[str] = mapped_column(String(20))
    external_id: Mapped[str] = mapped_column(String(80))  # Apple trackId
    bundle_id: Mapped[str] = mapped_column(String(300), default="", index=True)
    publisher_id: Mapped[Optional[int]] = mapped_column(ForeignKey("publishers.id"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(300), index=True)
    icon_url: Mapped[str] = mapped_column(String(500), default="")
    store_url: Mapped[str] = mapped_column(String(500), default="")
    primary_genre_id: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    primary_genre: Mapped[str] = mapped_column(String(100), default="")
    genres: Mapped[list] = mapped_column(JSON, default=list)
    is_game: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    currency: Mapped[str] = mapped_column(String(3), default="")
    content_rating: Mapped[str] = mapped_column(String(20), default="")
    release_date: Mapped[Optional[dt.date]] = mapped_column(Date, nullable=True, index=True)
    current_version: Mapped[str] = mapped_column(String(60), default="")
    current_version_date: Mapped[Optional[dt.date]] = mapped_column(Date, nullable=True, index=True)
    rating: Mapped[Optional[float]] = mapped_column(Float, nullable=True, index=True)
    rating_count: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True, index=True)
    file_size_bytes: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    min_os: Mapped[str] = mapped_column(String(20), default="")
    languages: Mapped[list] = mapped_column(JSON, default=list)
    description: Mapped[str] = mapped_column(Text, default="")
    release_notes: Mapped[str] = mapped_column(Text, default="")
    screenshots: Mapped[list] = mapped_column(JSON, default=list)
    has_iap: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)  # unknown from Apple public APIs
    metadata_country: Mapped[str] = mapped_column(String(2), default="us")
    first_seen: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)
    last_seen: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)
    enriched_at: Mapped[Optional[dt.datetime]] = mapped_column(DateTime, nullable=True)
    # Set when someone opens the app page: viewed Play apps get their install counter collected daily for 30 days
    last_viewed_at: Mapped[Optional[dt.datetime]] = mapped_column(DateTime, nullable=True, index=True)
    publisher: Mapped[Optional[Publisher]] = relationship(back_populates="apps")
    play_listing: Mapped[Optional["PlayListing"]] = relationship(back_populates="app", uselist=False, lazy="selectin", cascade="all, delete-orphan")


class AppSnapshot(Base):
    """Daily metadata snapshot: drives update timeline and rating history."""
    __tablename__ = "app_snapshots"
    __table_args__ = (UniqueConstraint("app_id", "country", "captured_on"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id", ondelete="CASCADE"), index=True)
    country: Mapped[str] = mapped_column(String(2))
    captured_on: Mapped[dt.date] = mapped_column(Date)
    version: Mapped[str] = mapped_column(String(60), default="")
    version_date: Mapped[Optional[dt.date]] = mapped_column(Date, nullable=True)
    release_notes: Mapped[str] = mapped_column(Text, default="")
    rating: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    rating_count: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    name: Mapped[str] = mapped_column(String(300), default="")
    source_key: Mapped[str] = mapped_column(String(60), default="apple_itunes_lookup")
    # Google Play public install bracket observed that day (worldwide lifetime lower bound)
    min_installs: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    installs: Mapped[str] = mapped_column(String(80), default="")
    # Google Play page install counter ("maxInstalls"): precise worldwide lifetime count served publicly on the page
    max_installs: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)


class RankSnapshot(Base):
    __tablename__ = "rank_snapshots"
    __table_args__ = (
        UniqueConstraint("captured_hour", "store", "country", "category_id", "chart", "rank"),
        Index("ix_rank_app_time", "app_id", "captured_hour"),
        Index("ix_rank_lookup", "store", "country", "category_id", "chart", "captured_hour"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    captured_hour: Mapped[dt.datetime] = mapped_column(DateTime)  # truncated to hour (UTC)
    store: Mapped[str] = mapped_column(String(20))
    country: Mapped[str] = mapped_column(String(2))
    category_id: Mapped[str] = mapped_column(String(40))  # '0' overall
    chart: Mapped[str] = mapped_column(String(20))  # free|paid|grossing
    device: Mapped[str] = mapped_column(String(20), default="iphone")
    rank: Mapped[int] = mapped_column(Integer)
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id", ondelete="CASCADE"))
    price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    source_key: Mapped[str] = mapped_column(String(60), default="apple_itunes_rss")


class Review(Base):
    __tablename__ = "reviews"
    __table_args__ = (UniqueConstraint("app_id", "store_review_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id", ondelete="CASCADE"), index=True)
    store_review_id: Mapped[str] = mapped_column(String(80))
    country: Mapped[str] = mapped_column(String(2))
    rating: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(500), default="")
    body: Mapped[str] = mapped_column(Text, default="")
    author: Mapped[str] = mapped_column(String(200), default="")
    version: Mapped[str] = mapped_column(String(60), default="")
    posted_at: Mapped[Optional[dt.datetime]] = mapped_column(DateTime, nullable=True, index=True)
    sentiment: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    source_key: Mapped[str] = mapped_column(String(60), default="apple_reviews_rss")


# ---------------------------------------------------------------- estimates (contract; models in Milestone 3)
class ModelVersion(Base):
    __tablename__ = "model_versions"
    __table_args__ = (UniqueConstraint("model", "version"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    model: Mapped[str] = mapped_column(String(60))
    version: Mapped[str] = mapped_column(String(40))
    trained_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)  # MAE/RMSE/MAPE/bias/calibration
    status: Mapped[str] = mapped_column(String(20), default="experimental")


class Estimate(Base):
    __tablename__ = "estimates"
    __table_args__ = (UniqueConstraint("app_id", "metric", "country", "period_start", "granularity", "model_version_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id", ondelete="CASCADE"), index=True)
    metric: Mapped[str] = mapped_column(String(40))  # downloads|revenue|ad_revenue|dau
    country: Mapped[str] = mapped_column(String(2))
    granularity: Mapped[str] = mapped_column(String(10), default="day")
    period_start: Mapped[dt.date] = mapped_column(Date)
    value: Mapped[float] = mapped_column(Float)
    lower: Mapped[float] = mapped_column(Float)
    upper: Mapped[float] = mapped_column(Float)
    confidence: Mapped[float] = mapped_column(Float)  # 0..1
    model_version_id: Mapped[int] = mapped_column(ForeignKey("model_versions.id"))
    input_sources: Mapped[list] = mapped_column(JSON, default=list)
    computed_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)
    validation_status: Mapped[str] = mapped_column(String(20), default="unvalidated")


# ---------------------------------------------------------------- workspace
class Watchlist(Base):
    __tablename__ = "watchlists"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)
    items: Mapped[List["WatchlistItem"]] = relationship(cascade="all, delete-orphan")


class WatchlistItem(Base):
    __tablename__ = "watchlist_items"
    watchlist_id: Mapped[int] = mapped_column(ForeignKey("watchlists.id", ondelete="CASCADE"), primary_key=True)
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id", ondelete="CASCADE"), primary_key=True)
    added_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)
    app: Mapped[App] = relationship()


class SavedSearch(Base):
    __tablename__ = "saved_searches"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(200))
    route: Mapped[str] = mapped_column(String(200))
    query: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)


class PlayListing(Base):
    """Latest observed Play install bracket; global, never a country download estimate."""
    __tablename__ = "play_listings"
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id", ondelete="CASCADE"), primary_key=True)
    installs: Mapped[str] = mapped_column(String(80), default="")
    min_installs: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    max_installs: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    observed_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)
    app: Mapped[App] = relationship(back_populates="play_listing")


class TrackedApp(Base):
    __tablename__ = "tracked_apps"
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True)
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id", ondelete="CASCADE"), primary_key=True)
    kind: Mapped[str] = mapped_column(String(20), default="own")
    added_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    added_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)
    app: Mapped[App] = relationship()


class OwnedDailyDownload(Base):
    """User-imported owned-app daily downloads; private to the organization."""
    __tablename__ = "owned_daily_downloads"
    __table_args__ = (UniqueConstraint("org_id", "app_id", "day", "country"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id", ondelete="CASCADE"), index=True)
    day: Mapped[dt.date] = mapped_column(Date)
    country: Mapped[str] = mapped_column(String(2))
    downloads: Mapped[int] = mapped_column(BigInteger)
    revenue: Mapped[Optional[float]] = mapped_column(Float, nullable=True)   # optional, from the user's own console export
    currency: Mapped[str] = mapped_column(String(3), default="")
    source: Mapped[str] = mapped_column(String(100))
    imported_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)


class KeywordRank(Base):
    __tablename__ = "keyword_ranks"
    __table_args__ = (UniqueConstraint("term", "store", "country", "app_id", "captured_hour"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    term: Mapped[str] = mapped_column(String(200), index=True)
    store: Mapped[str] = mapped_column(String(20))
    country: Mapped[str] = mapped_column(String(2))
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    captured_hour: Mapped[dt.datetime] = mapped_column(DateTime, index=True)


# ---------------------------------------------------------------- ASO tracking
class TrackedKeyword(Base):
    __tablename__ = "tracked_keywords"
    __table_args__ = (UniqueConstraint("org_id", "term", "store", "country"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    term: Mapped[str] = mapped_column(String(200))
    store: Mapped[str] = mapped_column(String(20))
    country: Mapped[str] = mapped_column(String(2))
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)
    last_checked_at: Mapped[Optional[dt.datetime]] = mapped_column(DateTime, nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="")


# ---------------------------------------------------------------- alerts
class AlertRule(Base):
    __tablename__ = "alert_rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(200))
    metric: Mapped[str] = mapped_column(String(40))  # rank_move|rating_below|new_version|installs_bracket_up|ratings_growth|keyword_move
    threshold: Mapped[float] = mapped_column(Float, default=0)
    app_id: Mapped[Optional[int]] = mapped_column(ForeignKey("apps.id", ondelete="CASCADE"), nullable=True)  # null = all tracked
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)
    last_evaluated_at: Mapped[Optional[dt.datetime]] = mapped_column(DateTime, nullable=True)


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (UniqueConstraint("org_id", "dedupe_key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    rule_id: Mapped[Optional[int]] = mapped_column(ForeignKey("alert_rules.id", ondelete="SET NULL"), nullable=True)
    app_id: Mapped[Optional[int]] = mapped_column(ForeignKey("apps.id", ondelete="CASCADE"), nullable=True)
    kind: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(300))
    body: Mapped[str] = mapped_column(Text, default="")
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)
    dedupe_key: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow, index=True)
    read_at: Mapped[Optional[dt.datetime]] = mapped_column(DateTime, nullable=True)
    delivered: Mapped[dict] = mapped_column(JSON, default=dict)


class OrgSettings(Base):
    __tablename__ = "org_settings"
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True)
    slack_webhook_url: Mapped[str] = mapped_column(String(500), default="")


# ---------------------------------------------------------------- Game IQ (rule-based, transparent)
class AppTag(Base):
    __tablename__ = "app_tags"
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id", ondelete="CASCADE"), primary_key=True)
    tag: Mapped[str] = mapped_column(String(60), primary_key=True)
    scheme: Mapped[str] = mapped_column(String(30))  # mechanic|theme|art_style|monetization|mode|camera
    matched_terms: Mapped[list] = mapped_column(JSON, default=list)
    method: Mapped[str] = mapped_column(String(40), default="rules-v1")
    tagged_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)


# ---------------------------------------------------------------- Steam (free official endpoints)
class SteamGame(Base):
    __tablename__ = "steam_games"
    id: Mapped[int] = mapped_column(primary_key=True)
    appid: Mapped[int] = mapped_column(Integer, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(300), index=True)
    app_type: Mapped[str] = mapped_column(String(20), default="")  # game | dlc | demo | music ... (from Steam)
    developers: Mapped[list] = mapped_column(JSON, default=list)
    publishers: Mapped[list] = mapped_column(JSON, default=list)
    genres: Mapped[list] = mapped_column(JSON, default=list)
    categories: Mapped[list] = mapped_column(JSON, default=list)
    release_date: Mapped[str] = mapped_column(String(40), default="")
    coming_soon: Mapped[bool] = mapped_column(Boolean, default=False)
    is_free: Mapped[bool] = mapped_column(Boolean, default=False)
    price_final: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    currency: Mapped[str] = mapped_column(String(3), default="")
    discount_pct: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    header_image: Mapped[str] = mapped_column(String(500), default="")
    short_description: Mapped[str] = mapped_column(Text, default="")
    review_total: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    review_positive: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    review_score_desc: Mapped[str] = mapped_column(String(60), default="")
    current_players: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    enriched_at: Mapped[Optional[dt.datetime]] = mapped_column(DateTime, nullable=True)
    first_seen: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)


class SteamSnapshot(Base):
    __tablename__ = "steam_snapshots"
    __table_args__ = (UniqueConstraint("game_id", "captured_on"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("steam_games.id", ondelete="CASCADE"), index=True)
    captured_on: Mapped[dt.date] = mapped_column(Date)
    current_players: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    review_total: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    review_positive: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    price_final: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    discount_pct: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)


class TrackedSteamGame(Base):
    __tablename__ = "tracked_steam_games"
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("steam_games.id", ondelete="CASCADE"), primary_key=True)
    kind: Mapped[str] = mapped_column(String(20), default="competitor")
    added_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)
    game: Mapped[SteamGame] = relationship()


# ---------------------------------------------------------------- licensed estimates (Appfigures etc.)
class LicensedEstimate(Base):
    """Third-party licensed model estimates. Kept separate from observed data, Eshvyn estimates and imports."""
    __tablename__ = "licensed_estimates"
    __table_args__ = (UniqueConstraint("app_id", "provider", "day", "country"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(40))
    day: Mapped[Optional[dt.date]] = mapped_column(Date, nullable=True)   # null for period aggregates (by country)
    period: Mapped[str] = mapped_column(String(20), default="day")         # day | last_30d
    country: Mapped[str] = mapped_column(String(3), default="ww")
    downloads: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    revenue: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    fetched_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow, index=True)


class ProviderProductId(Base):
    __tablename__ = "provider_product_ids"
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id", ondelete="CASCADE"), primary_key=True)
    provider: Mapped[str] = mapped_column(String(40), primary_key=True)
    external_id: Mapped[str] = mapped_column(String(80))


class AppgazersEstimate(Base):
    """Cached 30-day revenue & download bands from AppGazers public app reports."""
    __tablename__ = "appgazers_estimates"
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id", ondelete="CASCADE"), primary_key=True)
    status: Mapped[str] = mapped_column(String(24), default="estimated")  # estimated | below_floor | not_estimated | not_found | unavailable
    period_label: Mapped[str] = mapped_column(String(80), default="")
    revenue_low: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    revenue_high: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    revenue_mid: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    revenue_display: Mapped[str] = mapped_column(String(64), default="")
    downloads_low: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    downloads_high: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    downloads_mid: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    downloads_display: Mapped[str] = mapped_column(String(64), default="")
    currency: Mapped[str] = mapped_column(String(8), default="USD")
    updated_on: Mapped[str] = mapped_column(String(20), default="")
    source_url: Mapped[str] = mapped_column(String(255), default="")
    fetched_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow, index=True)


# ---------------------------------------------------------------- custom dashboards
class CustomDashboard(Base):
    __tablename__ = "custom_dashboards"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(200))
    widgets: Mapped[list] = mapped_column(JSON, default=list)   # [{id, type, title, width, config}]
    shared: Mapped[bool] = mapped_column(Boolean, default=True)  # visible (read-only) to the whole organization
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)


# ---------------------------------------------------------------- app-ads.txt scans (SDK intelligence)
class AppAdsScan(Base):
    """Latest app-ads.txt summary for a developer website (IAB spec): which ad networks hold a DIRECT account."""
    __tablename__ = "app_ads_scans"
    publisher_id: Mapped[int] = mapped_column(ForeignKey("publishers.id", ondelete="CASCADE"), primary_key=True)
    website: Mapped[str] = mapped_column(String(500), default="")
    state: Mapped[str] = mapped_column(String(24), default="")
    summary: Mapped[dict] = mapped_column(JSON, default=dict)
    fetched_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow, index=True)


# ---------------------------------------------------------------- store intelligence
class FeaturedPlacement(Base):
    """An app shown on a store's editorial surface on a day (App Store Today, Google Play Games/Apps home)."""
    __tablename__ = "featured_placements"
    id: Mapped[int] = mapped_column(primary_key=True)
    store: Mapped[str] = mapped_column(String(20), index=True)
    country: Mapped[str] = mapped_column(String(2), index=True)
    surface: Mapped[str] = mapped_column(String(20))          # today | games | apps
    captured_on: Mapped[dt.date] = mapped_column(Date, index=True)
    section: Mapped[str] = mapped_column(String(200), default="")   # story / cluster title
    label: Mapped[str] = mapped_column(String(120), default="")     # heading ("GAMES WE LOVE") or cluster subtitle
    kind: Mapped[str] = mapped_column(String(40), default="")       # appEvent | list | brandedSingleApp | cluster ...
    section_position: Mapped[int] = mapped_column(Integer, default=0)
    position: Mapped[int] = mapped_column(Integer, default=0)       # app position inside the section
    external_id: Mapped[str] = mapped_column(String(300), index=True)
    name: Mapped[str] = mapped_column(String(300), default="")
    app_id: Mapped[Optional[int]] = mapped_column(ForeignKey("apps.id", ondelete="SET NULL"), nullable=True, index=True)
    url: Mapped[str] = mapped_column(String(500), default="")


class MarketSnapshot(Base):
    """Daily size of a market slice (store × chart country × genre) from the apps in its top charts."""
    __tablename__ = "market_snapshots"
    id: Mapped[int] = mapped_column(primary_key=True)
    day: Mapped[dt.date] = mapped_column(Date, index=True)
    store: Mapped[str] = mapped_column(String(20))
    country: Mapped[str] = mapped_column(String(2))
    genre: Mapped[str] = mapped_column(String(100))
    apps: Mapped[int] = mapped_column(Integer, default=0)
    apps_estimated: Mapped[int] = mapped_column(Integer, default=0)
    est_revenue: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    est_downloads: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    installs_counter: Mapped[Optional[float]] = mapped_column(Float, nullable=True)   # Play: Σ public install counters
    ratings_total: Mapped[Optional[float]] = mapped_column(Float, nullable=True)      # Σ store rating counts


class AppgazersHistory(Base):
    """One row per app per day an AppGazers band was observed (appgazers_estimates keeps only the latest)."""
    __tablename__ = "appgazers_history"
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id", ondelete="CASCADE"), primary_key=True)
    day: Mapped[dt.date] = mapped_column(Date, primary_key=True)
    status: Mapped[str] = mapped_column(String(24), default="")
    period_label: Mapped[str] = mapped_column(String(64), default="")
    revenue_mid: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    downloads_mid: Mapped[Optional[float]] = mapped_column(Float, nullable=True)


class MarketSegment(Base):
    """An organization's saved market definition (filters over collected apps)."""
    __tablename__ = "market_segments"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    filters: Mapped[dict] = mapped_column(JSON, default=dict)
    created_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)


class OwnedAcquisition(Base):
    """First-party: installs of the organization's own app by acquisition source, from console exports."""
    __tablename__ = "owned_acquisitions"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id", ondelete="CASCADE"), index=True)
    day: Mapped[dt.date] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(80))
    downloads: Mapped[int] = mapped_column(BigInteger)
    visitors: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    import_source: Mapped[str] = mapped_column(String(100), default="")
    imported_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)


class PublisherAdActivity(Base):
    """Google Ads Transparency Center match for a publisher: verified advertiser, ad counts (worldwide and per region)."""
    __tablename__ = "publisher_ad_activity"
    publisher_id: Mapped[int] = mapped_column(ForeignKey("publishers.id", ondelete="CASCADE"), primary_key=True)
    status: Mapped[str] = mapped_column(String(20), default="")      # matched | no_match | error
    query: Mapped[str] = mapped_column(String(300), default="")
    advertiser_name: Mapped[str] = mapped_column(String(300), default="")
    advertiser_id: Mapped[str] = mapped_column(String(40), default="")
    advertiser_country: Mapped[str] = mapped_column(String(2), default="")
    ads_low: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    ads_high: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    regions: Mapped[dict] = mapped_column(JSON, default=dict)        # {"us": [low, high], "pk": [low, high]}
    formats: Mapped[dict] = mapped_column(JSON, default=dict)        # {"video": n, "image": n, "text": n} in the sample
    last_shown: Mapped[Optional[dt.date]] = mapped_column(Date, nullable=True)
    sample: Mapped[list] = mapped_column(JSON, default=list)         # a few recent creatives (id, format, first, last)
    candidates: Mapped[list] = mapped_column(JSON, default=list)     # other advertisers that matched the query
    fetched_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow, index=True)


class OwnedSearchTerm(Base):
    """First-party per-keyword results for the organization's own app: Play Console search terms (organic) or
    Apple Search Ads / Google Ads search-term reports (paid)."""
    __tablename__ = "owned_search_terms"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(10))            # organic | paid
    source: Mapped[str] = mapped_column(String(60))          # play_console | apple_search_ads | google_ads | other
    day: Mapped[Optional[dt.date]] = mapped_column(Date, nullable=True)   # None when the report is one total per term
    term: Mapped[str] = mapped_column(String(200), index=True)
    impressions: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)   # visitors (Play) or impressions (ads)
    taps: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    installs: Mapped[int] = mapped_column(BigInteger, default=0)
    spend: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    currency: Mapped[str] = mapped_column(String(3), default="")
    imported_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)


class AdResearchCreative(Base):
    __tablename__ = "ad_research_creatives"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    payload: Mapped[dict] = mapped_column(JSON)
    bookmarked: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)


class AdDailyReport(Base):
    __tablename__ = "ad_daily_reports"
    __table_args__ = (UniqueConstraint("org_id", "record_key", name="uq_ad_report_key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    creative_id: Mapped[int] = mapped_column(ForeignKey("ad_research_creatives.id", ondelete="CASCADE"), index=True)
    record_key: Mapped[str] = mapped_column(String(64))
    day: Mapped[dt.date] = mapped_column(Date, index=True)
    payload: Mapped[dict] = mapped_column(JSON)
    imported_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)


# ---------------------------------------------------------------- Usage Intelligence (first-party)
class OwnedUsageDaily(Base):
    """Daily usage of the organization's own app, imported from its analytics (GameAnalytics, Firebase, Play Console).

    One row per app, day, country ('ww' = worldwide total) and optional city. Blank metrics are unknown, never zero.
    WAU/MAU are stored only when the analytics tool reports them: unique users cannot be summed from DAU."""
    __tablename__ = "owned_usage_daily"
    __table_args__ = (UniqueConstraint("org_id", "app_id", "day", "country", "city", name="uq_owned_usage_day"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id", ondelete="CASCADE"), index=True)
    day: Mapped[dt.date] = mapped_column(Date, index=True)
    country: Mapped[str] = mapped_column(String(2), default="ww")
    city: Mapped[str] = mapped_column(String(120), default="")
    dau: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    wau: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    mau: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    new_users: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    sessions: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    playtime_seconds: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)   # total time spent by all users
    ret_d1: Mapped[Optional[float]] = mapped_column(Float, nullable=True)                # % of that day's new users returning
    ret_d7: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    ret_d14: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    ret_d30: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    source: Mapped[str] = mapped_column(String(100), default="")
    imported_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)


class UsageTarget(Base):
    """Organization's own engagement targets used by Engagement Benchmarking (no invented industry figures)."""
    __tablename__ = "usage_targets"
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True)
    targets: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)


class AdLibraryCredential(Base):
    """A user's own key for an official ad library (Meta Ad Library API, TikTok Commercial Content API).
    `secret` is Fernet-encrypted JSON; only `hint` (last characters) is ever shown back."""
    __tablename__ = "ad_library_credentials"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    network: Mapped[str] = mapped_column(String(20), primary_key=True)          # meta | tiktok
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    secret: Mapped[str] = mapped_column(Text)
    hint: Mapped[str] = mapped_column(String(20), default="")
    status: Mapped[str] = mapped_column(String(20), default="unchecked")        # ok | auth | rate_limited | error | unchecked
    message: Mapped[str] = mapped_column(String(300), default="")
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)
    checked_at: Mapped[Optional[dt.datetime]] = mapped_column(DateTime, nullable=True)


class AdLibraryLookup(Base):
    """One user's last lookup of a studio in an ad library, made with that user's own key.
    `sample` holds the ads whose advertiser name matched; they go into that user's organization library only."""
    __tablename__ = "ad_library_lookups"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    publisher_id: Mapped[int] = mapped_column(ForeignKey("publishers.id", ondelete="CASCADE"), primary_key=True)
    network: Mapped[str] = mapped_column(String(20), primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="")                 # matched | no_match
    advertisers: Mapped[list] = mapped_column(JSON, default=list)
    candidates: Mapped[int] = mapped_column(Integer, default=0)
    sample: Mapped[list] = mapped_column(JSON, default=list)
    fetched_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow, index=True)


class GameReview(Base):
    """An analyst's label for a game on a dimension listing text cannot reveal (core loop, meta, camera, art style,
    progression, product model). Per organization; `source` says whether a person chose it or confirmed an AI suggestion."""
    __tablename__ = "game_reviews"
    __table_args__ = (UniqueConstraint("org_id", "app_id", "dimension", name="uq_game_review"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id", ondelete="CASCADE"), index=True)
    dimension: Mapped[str] = mapped_column(String(30), index=True)
    values: Mapped[list] = mapped_column(JSON, default=list)
    source: Mapped[str] = mapped_column(String(30), default="analyst")          # analyst | ai_confirmed
    note: Mapped[str] = mapped_column(String(500), default="")
    reviewer_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)


class OwnedRevenueDaily(Base):
    """First-party revenue of the organization's own app, imported from its own reports (AdMob / ad-network reports,
    Play Console earnings, App Store Connect sales, web-shop exports). One row per app, day, country ('ww' = worldwide),
    stream, ad network and ad format. Blank values are unknown, never zero."""
    __tablename__ = "owned_revenue_daily"
    __table_args__ = (UniqueConstraint("org_id", "app_id", "day", "country", "stream", "network", "ad_format", name="uq_owned_revenue_day"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id", ondelete="CASCADE"), index=True)
    day: Mapped[dt.date] = mapped_column(Date, index=True)
    country: Mapped[str] = mapped_column(String(2), default="ww")
    stream: Mapped[str] = mapped_column(String(20))                     # iap | subscription | paid | ads | web
    network: Mapped[str] = mapped_column(String(60), default="")        # ad network (ads stream only)
    ad_format: Mapped[str] = mapped_column(String(30), default="")      # banner | interstitial | rewarded | native | app_open
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    gross: Mapped[Optional[float]] = mapped_column(Float, nullable=True)      # what players paid / what advertisers paid
    proceeds: Mapped[Optional[float]] = mapped_column(Float, nullable=True)   # what reached you after store or network fees
    impressions: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    transactions: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    payers: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)   # unique paying users that day
    source: Mapped[str] = mapped_column(String(100), default="")
    imported_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)


class AppMonetization(Base):
    """Public monetization facts from a store listing: contains ads, in-app purchases (and Play's per-item price range),
    App Store top in-app purchases with prices, price. Observed; refreshed by the daily collection."""
    __tablename__ = "app_monetization"
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id", ondelete="CASCADE"), primary_key=True)
    store: Mapped[str] = mapped_column(String(20), index=True)
    contains_ads: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)   # Apple does not publish this
    has_iap: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    iap_range: Mapped[str] = mapped_column(String(120), default="")               # Play: "$0.99 – $99.99 per item"
    top_iaps: Mapped[list] = mapped_column(JSON, default=list)                     # App Store: [{name, price, subscription}]
    has_subscription: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    price_text: Mapped[str] = mapped_column(String(40), default="")
    country: Mapped[str] = mapped_column(String(2), default="us")
    status: Mapped[str] = mapped_column(String(20), default="ok")                  # ok | unavailable
    fetched_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow, index=True)


class LiveOpsEvent(Base):
    """A live-ops event a store shows on a game's listing: App Store In-App Events (special event, major update,
    challenge, competition, live event, new season, premiere) and Google Play 'Events & offers' cards.
    Observed; the start/end dates are the developer's own. Kept after the event ends, so history builds up daily."""
    __tablename__ = "liveops_events"
    __table_args__ = (UniqueConstraint("store", "external_id", name="uq_liveops_event"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    store: Mapped[str] = mapped_column(String(20), index=True)
    external_id: Mapped[str] = mapped_column(String(40))
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(30), index=True)          # special_event | major_update | offer | challenge ...
    kind_label: Mapped[str] = mapped_column(String(40), default="")
    title: Mapped[str] = mapped_column(String(300), default="")
    subtitle: Mapped[str] = mapped_column(String(500), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    start_at: Mapped[Optional[dt.datetime]] = mapped_column(DateTime, nullable=True, index=True)
    end_at: Mapped[Optional[dt.datetime]] = mapped_column(DateTime, nullable=True, index=True)
    promo_start_at: Mapped[Optional[dt.datetime]] = mapped_column(DateTime, nullable=True)
    url: Mapped[str] = mapped_column(String(500), default="")
    image_url: Mapped[str] = mapped_column(String(500), default="")
    countries: Mapped[list] = mapped_column(JSON, default=list)            # storefronts it was seen in
    mechanics: Mapped[list] = mapped_column(JSON, default=list)            # rule tags from the event text
    season: Mapped[str] = mapped_column(String(30), default="")            # halloween | winter_holidays | ramadan_eid ...
    first_seen: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)
    last_seen: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow, index=True)


class LiveOpsScan(Base):
    """When a game's listing was last checked for events in a storefront (coverage, and 'no events' vs 'not checked')."""
    __tablename__ = "liveops_scans"
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id", ondelete="CASCADE"), primary_key=True)
    country: Mapped[str] = mapped_column(String(2), primary_key=True)
    status: Mapped[str] = mapped_column(String(20), default="ok")          # ok | unavailable | error
    events_seen: Mapped[int] = mapped_column(Integer, default=0)
    fetched_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow, index=True)


class GameDeconstruction(Base):
    """An analyst's structured write-up of a game (core loop, progression, monetization, live ops, takeaways)."""
    __tablename__ = "game_deconstructions"
    __table_args__ = (UniqueConstraint("org_id", "app_id", name="uq_game_deconstruction"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    app_id: Mapped[int] = mapped_column(ForeignKey("apps.id", ondelete="CASCADE"), index=True)
    sections: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)


# ---------------------------------------------------------------- PC & Console
class PlatformChartEntry(Base):
    """One row of a public store chart on one day: Steam most played / top sellers, Xbox most popular / most
    wishlisted, PlayStation best selling / most downloaded. Ranks are observed; the store decides the ordering."""
    __tablename__ = "platform_chart_entries"
    __table_args__ = (UniqueConstraint("store", "chart", "captured_on", "product_id", name="uq_platform_chart_entry"),
                      Index("ix_platform_chart_day", "store", "chart", "captured_on"))
    id: Mapped[int] = mapped_column(primary_key=True)
    store: Mapped[str] = mapped_column(String(20))          # steam | xbox | playstation
    chart: Mapped[str] = mapped_column(String(30))
    captured_on: Mapped[dt.date] = mapped_column(Date)
    rank: Mapped[int] = mapped_column(Integer)
    product_id: Mapped[str] = mapped_column(String(60))     # Steam appid, Xbox product id, PlayStation concept id
    name: Mapped[str] = mapped_column(String(300), default="")
    extra: Mapped[dict] = mapped_column(JSON, default=dict)  # e.g. peak_in_game, last_week_rank


class ConsoleProduct(Base):
    """A game seen in the public Xbox or PlayStation store listings."""
    __tablename__ = "console_products"
    __table_args__ = (UniqueConstraint("store", "product_id", name="uq_console_product"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    store: Mapped[str] = mapped_column(String(20))
    product_id: Mapped[str] = mapped_column(String(60))
    name: Mapped[str] = mapped_column(String(300), index=True)
    developer: Mapped[str] = mapped_column(String(200), default="")
    publisher: Mapped[str] = mapped_column(String(200), default="")
    genres: Mapped[list] = mapped_column(JSON, default=list)
    platforms: Mapped[list] = mapped_column(JSON, default=list)
    release_date: Mapped[str] = mapped_column(String(40), default="")
    rating: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    rating_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    list_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    currency: Mapped[str] = mapped_column(String(3), default="")
    content_rating: Mapped[str] = mapped_column(String(40), default="")
    image_url: Mapped[str] = mapped_column(String(500), default="")
    url: Mapped[str] = mapped_column(String(500), default="")
    first_seen: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)
    last_seen: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)


class SteamworksDaily(Base):
    """A team's own Steamworks numbers for one of its Steam games (imported CSV): wishlists, sales, followers, playtime."""
    __tablename__ = "steamworks_daily"
    __table_args__ = (UniqueConstraint("org_id", "game_id", "day", name="uq_steamworks_daily"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("steam_games.id", ondelete="CASCADE"), index=True)
    day: Mapped[dt.date] = mapped_column(Date)
    wishlist_adds: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    wishlist_deletes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    wishlist_purchases: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    wishlist_gifts: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    wishlist_balance: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    units_sold: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    gross_usd: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    net_usd: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    followers: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    avg_playtime_min: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    median_playtime_min: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    source: Mapped[str] = mapped_column(String(40), default="steamworks_csv")
    imported_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)


# ---------------------------------------------------------------- Trend Finder
class RobloxGame(Base):
    """A Roblox experience seen in Roblox's public discovery lists (Top Trending, Up-and-Coming, ...)."""
    __tablename__ = "roblox_games"
    universe_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    root_place_id: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    name: Mapped[str] = mapped_column(String(300), default="")
    creator: Mapped[str] = mapped_column(String(200), default="")
    genre: Mapped[str] = mapped_column(String(60), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    created: Mapped[Optional[dt.datetime]] = mapped_column(DateTime, nullable=True)
    icon_url: Mapped[str] = mapped_column(String(500), default="")
    first_seen: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)
    last_seen: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)


class RobloxSnapshot(Base):
    __tablename__ = "roblox_snapshots"
    __table_args__ = (UniqueConstraint("universe_id", "captured_on", name="uq_roblox_snapshot"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    universe_id: Mapped[int] = mapped_column(ForeignKey("roblox_games.universe_id", ondelete="CASCADE"), index=True)
    captured_on: Mapped[dt.date] = mapped_column(Date, index=True)
    sorts: Mapped[dict] = mapped_column(JSON, default=dict)        # {"up-and-coming": 3, "top-trending": 12}
    playing: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    visits: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    up_votes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    down_votes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    favorites: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)


class TrendCompetitionCheck(Base):
    """Cached Google Play search for a trend candidate: how many similar games already exist and how big they are."""
    __tablename__ = "trend_competition_checks"
    __table_args__ = (UniqueConstraint("keyword", "country", name="uq_trend_competition"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    keyword: Mapped[str] = mapped_column(String(120))
    country: Mapped[str] = mapped_column(String(2), default="us")
    results: Mapped[dict] = mapped_column(JSON, default=dict)
    checked_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)


class TrendShortlist(Base):
    __tablename__ = "trend_shortlist"
    __table_args__ = (UniqueConstraint("org_id", "source", "item_key", name="uq_trend_shortlist"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    source: Mapped[str] = mapped_column(String(20))
    item_key: Mapped[str] = mapped_column(String(60))
    name: Mapped[str] = mapped_column(String(300), default="")
    note: Mapped[str] = mapped_column(Text, default="")
    snapshot: Mapped[dict] = mapped_column(JSON, default=dict)     # score and signals when it was added
    added_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    added_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)


# ---------------------------------------------------------------- Web / Audience / Retail first-party datasets
class IntelRecord(Base):
    """One imported row of a first-party dataset (web analytics, audience breakdowns, retail media reports).

    dataset in ('web', 'audience', 'retail'). record_key = hash of the row's date + dimension values, so a
    re-import replaces that exact slice. Blank metrics are unknown, never zero.
    """
    __tablename__ = "intel_records"
    __table_args__ = (UniqueConstraint("org_id", "dataset", "record_key", name="uq_intel_record"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    dataset: Mapped[str] = mapped_column(String(20), index=True)
    record_key: Mapped[str] = mapped_column(String(64))
    day: Mapped[dt.date] = mapped_column(Date, index=True)
    payload: Mapped[dict] = mapped_column(JSON)
    source: Mapped[str] = mapped_column(String(200), default="")
    imported_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)


class TrackedWebsite(Base):
    """A website the organization follows; public Tranco list ranks are cached in `ranks` ({date: rank})."""
    __tablename__ = "tracked_websites"
    __table_args__ = (UniqueConstraint("org_id", "domain", name="uq_tracked_website"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    domain: Mapped[str] = mapped_column(String(253))
    kind: Mapped[str] = mapped_column(String(20), default="competitor")
    ranks: Mapped[dict] = mapped_column(JSON, default=dict)
    rank_error: Mapped[str] = mapped_column(String(300), default="")
    fetched_at: Mapped[Optional[dt.datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)


# ---------------------------------------------------------------- Generative AI prompt panel + AI assistant
class AiPrompt(Base):
    __tablename__ = "ai_prompts"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    prompt: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(100), default="General")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)


class AiPromptRun(Base):
    """One local-model answer to a panel prompt; `mentions` = {brand: character position of first mention or null}."""
    __tablename__ = "ai_prompt_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    prompt_id: Mapped[int] = mapped_column(ForeignKey("ai_prompts.id", ondelete="CASCADE"), index=True)
    model: Mapped[str] = mapped_column(String(100))
    answer: Mapped[str] = mapped_column(Text)
    mentions: Mapped[dict] = mapped_column(JSON, default=dict)
    ran_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow, index=True)


class AiBrand(Base):
    __tablename__ = "ai_brands"
    __table_args__ = (UniqueConstraint("org_id", "name", name="uq_ai_brand"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(20), default="competitor")
    aliases: Mapped[list] = mapped_column(JSON, default=list)


class AiReport(Base):
    """Saved AI Assistant output (answer, market report, opportunities, roadmap) with the evidence it was given."""
    __tablename__ = "ai_reports"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(30), index=True)
    title: Mapped[str] = mapped_column(String(300))
    model: Mapped[str] = mapped_column(String(100))
    text: Mapped[str] = mapped_column(Text)
    context: Mapped[dict] = mapped_column(JSON, default=dict)
    created_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)


# ---------------------------------------------------------------- SDK Intelligence (user-supplied APK/IPA scans)
class SdkScan(Base):
    """Result of scanning one APK/XAPK/IPA file the user uploaded. The file itself is not stored."""
    __tablename__ = "sdk_scans"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    app_id: Mapped[Optional[int]] = mapped_column(ForeignKey("apps.id", ondelete="SET NULL"), nullable=True, index=True)
    label: Mapped[str] = mapped_column(String(200))
    version: Mapped[str] = mapped_column(String(60), default="")
    platform: Mapped[str] = mapped_column(String(10), default="android")
    file_name: Mapped[str] = mapped_column(String(300), default="")
    file_sha256: Mapped[str] = mapped_column(String(64))
    size: Mapped[int] = mapped_column(BigInteger, default=0)
    engine: Mapped[str] = mapped_column(String(60), default="")
    engine_version: Mapped[str] = mapped_column(String(40), default="")
    sdks: Mapped[list] = mapped_column(JSON, default=list)
    scanned_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow, index=True)


# ---------------------------------------------------------------- Pakistani studios: team verification of developer country
class PublisherCountryReview(Base):
    """An organization's reviewed answer to 'where is this studio based?', overriding the store-derived country for that org."""
    __tablename__ = "publisher_country_reviews"
    __table_args__ = (UniqueConstraint("org_id", "publisher_id", name="uq_publisher_country_review"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    publisher_id: Mapped[int] = mapped_column(ForeignKey("publishers.id", ondelete="CASCADE"), index=True)
    country: Mapped[str] = mapped_column(String(2))
    note: Mapped[str] = mapped_column(String(500), default="")
    evidence_url: Mapped[str] = mapped_column(String(500), default="")
    reviewed_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)
