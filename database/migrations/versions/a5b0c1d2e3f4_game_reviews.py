"""Analyst game reviews for Game IQ dimensions that listing text cannot reveal."""
from alembic import op
import sqlalchemy as sa
revision = "a5b0c1d2e3f4"
down_revision = "f4af1a2b3c49"
branch_labels = depends_on = None


def upgrade():
    op.create_table("game_reviews",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("org_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("app_id", sa.Integer(), sa.ForeignKey("apps.id", ondelete="CASCADE"), nullable=False),
        sa.Column("dimension", sa.String(30), nullable=False),
        sa.Column("values", sa.JSON(), nullable=False),
        sa.Column("source", sa.String(30), nullable=False),
        sa.Column("note", sa.String(500), nullable=False),
        sa.Column("reviewer_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("org_id", "app_id", "dimension", name="uq_game_review"))
    for c in ("org_id", "app_id", "dimension"):
        op.create_index("ix_game_reviews_" + c, "game_reviews", [c])


def downgrade():
    op.drop_table("game_reviews")
