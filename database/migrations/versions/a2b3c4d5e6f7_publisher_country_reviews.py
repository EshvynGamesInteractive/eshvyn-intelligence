"""Team-verified studio countries (Pakistani publishers/developers)."""
from alembic import op
import sqlalchemy as sa
revision = "a2b3c4d5e6f7"
down_revision = "f1a2b3c4d5e6"
branch_labels = depends_on = None


def upgrade():
    op.create_table("publisher_country_reviews", sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("org_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("publisher_id", sa.Integer(), sa.ForeignKey("publishers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("country", sa.String(2), nullable=False), sa.Column("note", sa.String(500), nullable=False),
        sa.Column("evidence_url", sa.String(500), nullable=False),
        sa.Column("reviewed_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("org_id", "publisher_id", name="uq_publisher_country_review"))
    op.create_index("ix_publisher_country_reviews_org_id", "publisher_country_reviews", ["org_id"])
    op.create_index("ix_publisher_country_reviews_publisher_id", "publisher_country_reviews", ["publisher_id"])


def downgrade():
    op.drop_table("publisher_country_reviews")
