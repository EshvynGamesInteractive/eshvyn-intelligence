"""Per-user ad library keys (encrypted) and per-user lookups; replaces the shared ad_library_scans table."""
from alembic import op
import sqlalchemy as sa
revision = "f4af1a2b3c49"
down_revision = "e39e0f1a2b38"
branch_labels = depends_on = None


def upgrade():
    op.drop_table("ad_library_scans")
    op.create_table("ad_library_credentials",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("network", sa.String(20), primary_key=True),
        sa.Column("org_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("secret", sa.Text(), nullable=False),
        sa.Column("hint", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("message", sa.String(300), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("checked_at", sa.DateTime(), nullable=True))
    op.create_index("ix_ad_library_credentials_org_id", "ad_library_credentials", ["org_id"])
    op.create_table("ad_library_lookups",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("publisher_id", sa.Integer(), sa.ForeignKey("publishers.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("network", sa.String(20), primary_key=True),
        sa.Column("org_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("advertisers", sa.JSON(), nullable=False),
        sa.Column("candidates", sa.Integer(), nullable=False),
        sa.Column("sample", sa.JSON(), nullable=False),
        sa.Column("fetched_at", sa.DateTime(), nullable=False))
    op.create_index("ix_ad_library_lookups_org_id", "ad_library_lookups", ["org_id"])
    op.create_index("ix_ad_library_lookups_fetched_at", "ad_library_lookups", ["fetched_at"])


def downgrade():
    op.drop_table("ad_library_lookups")
    op.drop_table("ad_library_credentials")
