"""Trend Finder: Roblox discovery snapshots, Google Play competition checks, team shortlist."""
from alembic import op
import sqlalchemy as sa
revision = "e9f4a5b6c7d8"
down_revision = "d8e3f4a5b6c7"
branch_labels = depends_on = None


def upgrade():
    op.create_table("roblox_games",
        sa.Column("universe_id", sa.BigInteger(), primary_key=True),
        sa.Column("root_place_id", sa.BigInteger(), nullable=True),
        sa.Column("name", sa.String(300), nullable=False),
        sa.Column("creator", sa.String(200), nullable=False),
        sa.Column("genre", sa.String(60), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("created", sa.DateTime(), nullable=True),
        sa.Column("icon_url", sa.String(500), nullable=False),
        sa.Column("first_seen", sa.DateTime(), nullable=False),
        sa.Column("last_seen", sa.DateTime(), nullable=False))
    op.create_table("roblox_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("universe_id", sa.BigInteger(), sa.ForeignKey("roblox_games.universe_id", ondelete="CASCADE"), nullable=False),
        sa.Column("captured_on", sa.Date(), nullable=False),
        sa.Column("sorts", sa.JSON(), nullable=False),
        sa.Column("playing", sa.Integer(), nullable=True),
        sa.Column("visits", sa.BigInteger(), nullable=True),
        sa.Column("up_votes", sa.Integer(), nullable=True),
        sa.Column("down_votes", sa.Integer(), nullable=True),
        sa.Column("favorites", sa.Integer(), nullable=True),
        sa.UniqueConstraint("universe_id", "captured_on", name="uq_roblox_snapshot"))
    op.create_index("ix_roblox_snapshots_universe_id", "roblox_snapshots", ["universe_id"])
    op.create_index("ix_roblox_snapshots_captured_on", "roblox_snapshots", ["captured_on"])
    op.create_table("trend_competition_checks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("keyword", sa.String(120), nullable=False),
        sa.Column("country", sa.String(2), nullable=False),
        sa.Column("results", sa.JSON(), nullable=False),
        sa.Column("checked_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("keyword", "country", name="uq_trend_competition"))
    op.create_table("trend_shortlist",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("org_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("item_key", sa.String(60), nullable=False),
        sa.Column("name", sa.String(300), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column("added_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("added_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("org_id", "source", "item_key", name="uq_trend_shortlist"))
    op.create_index("ix_trend_shortlist_org_id", "trend_shortlist", ["org_id"])


def downgrade():
    for t in ("trend_shortlist", "trend_competition_checks", "roblox_snapshots", "roblox_games"):
        op.drop_table(t)
