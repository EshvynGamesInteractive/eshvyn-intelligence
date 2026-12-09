"""PC & Console: public store chart snapshots (Steam, Xbox, PlayStation), console catalog, Steamworks imports."""
from alembic import op
import sqlalchemy as sa
revision = "d8e3f4a5b6c7"
down_revision = "c7d2e3f4a5b6"
branch_labels = depends_on = None


def upgrade():
    op.create_table("platform_chart_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("store", sa.String(20), nullable=False),
        sa.Column("chart", sa.String(30), nullable=False),
        sa.Column("captured_on", sa.Date(), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.String(60), nullable=False),
        sa.Column("name", sa.String(300), nullable=False),
        sa.Column("extra", sa.JSON(), nullable=False),
        sa.UniqueConstraint("store", "chart", "captured_on", "product_id", name="uq_platform_chart_entry"))
    op.create_index("ix_platform_chart_day", "platform_chart_entries", ["store", "chart", "captured_on"])
    op.create_table("console_products",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("store", sa.String(20), nullable=False),
        sa.Column("product_id", sa.String(60), nullable=False),
        sa.Column("name", sa.String(300), nullable=False),
        sa.Column("developer", sa.String(200), nullable=False),
        sa.Column("publisher", sa.String(200), nullable=False),
        sa.Column("genres", sa.JSON(), nullable=False),
        sa.Column("platforms", sa.JSON(), nullable=False),
        sa.Column("release_date", sa.String(40), nullable=False),
        sa.Column("rating", sa.Float(), nullable=True),
        sa.Column("rating_count", sa.Integer(), nullable=True),
        sa.Column("price", sa.Float(), nullable=True),
        sa.Column("list_price", sa.Float(), nullable=True),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("content_rating", sa.String(40), nullable=False),
        sa.Column("image_url", sa.String(500), nullable=False),
        sa.Column("url", sa.String(500), nullable=False),
        sa.Column("first_seen", sa.DateTime(), nullable=False),
        sa.Column("last_seen", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("store", "product_id", name="uq_console_product"))
    op.create_index("ix_console_products_name", "console_products", ["name"])
    op.create_table("steamworks_daily",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("org_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("game_id", sa.Integer(), sa.ForeignKey("steam_games.id", ondelete="CASCADE"), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        *[sa.Column(c, sa.Integer(), nullable=True) for c in ("wishlist_adds", "wishlist_deletes", "wishlist_purchases",
                                                             "wishlist_gifts", "wishlist_balance", "units_sold")],
        sa.Column("gross_usd", sa.Float(), nullable=True),
        sa.Column("net_usd", sa.Float(), nullable=True),
        sa.Column("followers", sa.Integer(), nullable=True),
        sa.Column("avg_playtime_min", sa.Float(), nullable=True),
        sa.Column("median_playtime_min", sa.Float(), nullable=True),
        sa.Column("source", sa.String(40), nullable=False),
        sa.Column("imported_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("org_id", "game_id", "day", name="uq_steamworks_daily"))
    op.create_index("ix_steamworks_daily_org_id", "steamworks_daily", ["org_id"])
    op.create_index("ix_steamworks_daily_game_id", "steamworks_daily", ["game_id"])


def downgrade():
    op.drop_table("steamworks_daily")
    op.drop_table("console_products")
    op.drop_table("platform_chart_entries")
