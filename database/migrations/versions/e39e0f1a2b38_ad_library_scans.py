"""Meta Ad Library and TikTok Commercial Content Library lookups per studio."""
from alembic import op
import sqlalchemy as sa
revision = "e39e0f1a2b38"
down_revision = "d28d9e0f1a27"
branch_labels = depends_on = None


def upgrade():
    op.create_table("ad_library_scans",
        sa.Column("publisher_id", sa.Integer(), sa.ForeignKey("publishers.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("network", sa.String(20), primary_key=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("advertisers", sa.JSON(), nullable=False),
        sa.Column("candidates", sa.Integer(), nullable=False),
        sa.Column("sample", sa.JSON(), nullable=False),
        sa.Column("message", sa.String(300), nullable=False),
        sa.Column("fetched_at", sa.DateTime(), nullable=False))
    op.create_index("ix_ad_library_scans_fetched_at", "ad_library_scans", ["fetched_at"])


def downgrade():
    op.drop_table("ad_library_scans")
