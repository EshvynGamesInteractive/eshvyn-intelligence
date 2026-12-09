"""Private advertising research library.

Revision ID: b06b7c8d9e05
Revises: af5a6b7c8d94
"""
from alembic import op
import sqlalchemy as sa
revision = "b06b7c8d9e05"
down_revision = "af5a6b7c8d94"
branch_labels = depends_on = None


def upgrade():
    op.create_table("ad_research_creatives",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("org_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("bookmarked", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False))
    op.create_index("ix_ad_research_creatives_org_id", "ad_research_creatives", ["org_id"])


def downgrade():
    op.drop_table("ad_research_creatives")
