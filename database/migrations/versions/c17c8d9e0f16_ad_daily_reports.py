"""Daily advertising reports, scoped to a workspace."""
from alembic import op
import sqlalchemy as sa
revision = "c17c8d9e0f16"
down_revision = "b06b7c8d9e05"
branch_labels = depends_on = None


def upgrade():
    op.create_table("ad_daily_reports",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("org_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("creative_id", sa.Integer(), sa.ForeignKey("ad_research_creatives.id", ondelete="CASCADE"), nullable=False),
        sa.Column("record_key", sa.String(64), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("imported_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("org_id", "record_key", name="uq_ad_report_key"))
    for col in ("org_id", "creative_id", "day"):
        op.create_index("ix_ad_daily_reports_" + col, "ad_daily_reports", [col])


def downgrade():
    op.drop_table("ad_daily_reports")
