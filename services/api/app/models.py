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
