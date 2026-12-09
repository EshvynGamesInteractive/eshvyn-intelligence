"""Monetization Intelligence: first-party revenue imports and public store monetization facts."""
from alembic import op
import sqlalchemy as sa
revision = "b6c1d2e3f4a5"
down_revision = "a5b0c1d2e3f4"
branch_labels = depends_on = None


def upgrade():
    op.create_table("owned_revenue_daily",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("org_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("app_id", sa.Integer(), sa.ForeignKey("apps.id", ondelete="CASCADE"), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("country", sa.String(2), nullable=False),
        sa.Column("stream", sa.String(20), nullable=False),
        sa.Column("network", sa.String(60), nullable=False),
        sa.Column("ad_format", sa.String(30), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("gross", sa.Float(), nullable=True),
        sa.Column("proceeds", sa.Float(), nullable=True),
        sa.Column("impressions", sa.BigInteger(), nullable=True),
        sa.Column("transactions", sa.BigInteger(), nullable=True),
        sa.Column("payers", sa.BigInteger(), nullable=True),
        sa.Column("source", sa.String(100), nullable=False),
        sa.Column("imported_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("org_id", "app_id", "day", "country", "stream", "network", "ad_format", name="uq_owned_revenue_day"))
    for c in ("org_id", "app_id", "day"):
        op.create_index("ix_owned_revenue_daily_" + c, "owned_revenue_daily", [c])
    op.create_table("app_monetization",
        sa.Column("app_id", sa.Integer(), sa.ForeignKey("apps.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("store", sa.String(20), nullable=False),
        sa.Column("contains_ads", sa.Boolean(), nullable=True),
        sa.Column("has_iap", sa.Boolean(), nullable=True),
        sa.Column("iap_range", sa.String(120), nullable=False),
        sa.Column("top_iaps", sa.JSON(), nullable=False),
        sa.Column("has_subscription", sa.Boolean(), nullable=True),
        sa.Column("price_text", sa.String(40), nullable=False),
        sa.Column("country", sa.String(2), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("fetched_at", sa.DateTime(), nullable=False))
    op.create_index("ix_app_monetization_store", "app_monetization", ["store"])
    op.create_index("ix_app_monetization_fetched_at", "app_monetization", ["fetched_at"])


def downgrade():
    op.drop_table("app_monetization")
    op.drop_table("owned_revenue_daily")
