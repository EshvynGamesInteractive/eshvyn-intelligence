"""First-party usage (DAU/WAU/MAU, sessions, retention) and engagement targets."""
from alembic import op
import sqlalchemy as sa
revision = "d28d9e0f1a27"
down_revision = "c17c8d9e0f16"
branch_labels = depends_on = None


def upgrade():
    op.create_table("owned_usage_daily",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("org_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("app_id", sa.Integer(), sa.ForeignKey("apps.id", ondelete="CASCADE"), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("country", sa.String(2), nullable=False),
        sa.Column("city", sa.String(120), nullable=False),
        *[sa.Column(c, sa.BigInteger(), nullable=True) for c in ("dau", "wau", "mau", "new_users", "sessions", "playtime_seconds")],
        *[sa.Column(c, sa.Float(), nullable=True) for c in ("ret_d1", "ret_d7", "ret_d14", "ret_d30")],
        sa.Column("source", sa.String(100), nullable=False),
        sa.Column("imported_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("org_id", "app_id", "day", "country", "city", name="uq_owned_usage_day"))
    for col in ("org_id", "app_id", "day"):
        op.create_index("ix_owned_usage_daily_" + col, "owned_usage_daily", [col])
    op.create_table("usage_targets",
        sa.Column("org_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("targets", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False))


def downgrade():
    op.drop_table("usage_targets")
    op.drop_table("owned_usage_daily")
