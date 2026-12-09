"""Live Ops Intelligence: store events (App Store In-App Events, Google Play Events & offers), scans, deconstructions."""
from alembic import op
import sqlalchemy as sa
revision = "c7d2e3f4a5b6"
down_revision = "b6c1d2e3f4a5"
branch_labels = depends_on = None


def upgrade():
    op.create_table("liveops_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("store", sa.String(20), nullable=False),
        sa.Column("external_id", sa.String(40), nullable=False),
        sa.Column("app_id", sa.Integer(), sa.ForeignKey("apps.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("kind_label", sa.String(40), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("subtitle", sa.String(500), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("start_at", sa.DateTime(), nullable=True),
        sa.Column("end_at", sa.DateTime(), nullable=True),
        sa.Column("promo_start_at", sa.DateTime(), nullable=True),
        sa.Column("url", sa.String(500), nullable=False),
        sa.Column("image_url", sa.String(500), nullable=False),
        sa.Column("countries", sa.JSON(), nullable=False),
        sa.Column("mechanics", sa.JSON(), nullable=False),
        sa.Column("season", sa.String(30), nullable=False),
        sa.Column("first_seen", sa.DateTime(), nullable=False),
        sa.Column("last_seen", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("store", "external_id", name="uq_liveops_event"))
    for c in ("store", "app_id", "kind", "start_at", "end_at", "last_seen"):
        op.create_index("ix_liveops_events_" + c, "liveops_events", [c])
    op.create_table("liveops_scans",
        sa.Column("app_id", sa.Integer(), sa.ForeignKey("apps.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("country", sa.String(2), primary_key=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("events_seen", sa.Integer(), nullable=False),
        sa.Column("fetched_at", sa.DateTime(), nullable=False))
    op.create_index("ix_liveops_scans_fetched_at", "liveops_scans", ["fetched_at"])
    op.create_table("game_deconstructions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("org_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("app_id", sa.Integer(), sa.ForeignKey("apps.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sections", sa.JSON(), nullable=False),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("org_id", "app_id", name="uq_game_deconstruction"))
    op.create_index("ix_game_deconstructions_org_id", "game_deconstructions", ["org_id"])
    op.create_index("ix_game_deconstructions_app_id", "game_deconstructions", ["app_id"])


def downgrade():
    op.drop_table("game_deconstructions")
    op.drop_table("liveops_scans")
    op.drop_table("liveops_events")
