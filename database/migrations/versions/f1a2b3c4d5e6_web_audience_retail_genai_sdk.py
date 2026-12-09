"""Web/Audience/Retail datasets, tracked websites, Generative AI panel, AI assistant reports, SDK scans."""
from alembic import op
import sqlalchemy as sa
revision = "f1a2b3c4d5e6"
down_revision = "e9f4a5b6c7d8"
branch_labels = depends_on = None


def _org():
    return sa.Column("org_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)


def upgrade():
    op.create_table("intel_records", sa.Column("id", sa.Integer(), primary_key=True), _org(),
        sa.Column("dataset", sa.String(20), nullable=False), sa.Column("record_key", sa.String(64), nullable=False),
        sa.Column("day", sa.Date(), nullable=False), sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("source", sa.String(200), nullable=False), sa.Column("imported_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("org_id", "dataset", "record_key", name="uq_intel_record"))
    for c in ("org_id", "dataset", "day"):
        op.create_index(f"ix_intel_records_{c}", "intel_records", [c])
    op.create_table("tracked_websites", sa.Column("id", sa.Integer(), primary_key=True), _org(),
        sa.Column("domain", sa.String(253), nullable=False), sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("ranks", sa.JSON(), nullable=False), sa.Column("rank_error", sa.String(300), nullable=False),
        sa.Column("fetched_at", sa.DateTime(), nullable=True), sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("org_id", "domain", name="uq_tracked_website"))
    op.create_index("ix_tracked_websites_org_id", "tracked_websites", ["org_id"])
    op.create_table("ai_prompts", sa.Column("id", sa.Integer(), primary_key=True), _org(),
        sa.Column("prompt", sa.Text(), nullable=False), sa.Column("category", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False))
    op.create_index("ix_ai_prompts_org_id", "ai_prompts", ["org_id"])
    op.create_table("ai_prompt_runs", sa.Column("id", sa.Integer(), primary_key=True), _org(),
        sa.Column("prompt_id", sa.Integer(), sa.ForeignKey("ai_prompts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("model", sa.String(100), nullable=False), sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("mentions", sa.JSON(), nullable=False), sa.Column("ran_at", sa.DateTime(), nullable=False))
    for c in ("org_id", "prompt_id", "ran_at"):
        op.create_index(f"ix_ai_prompt_runs_{c}", "ai_prompt_runs", [c])
    op.create_table("ai_brands", sa.Column("id", sa.Integer(), primary_key=True), _org(),
        sa.Column("name", sa.String(120), nullable=False), sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("aliases", sa.JSON(), nullable=False), sa.UniqueConstraint("org_id", "name", name="uq_ai_brand"))
    op.create_index("ix_ai_brands_org_id", "ai_brands", ["org_id"])
    op.create_table("ai_reports", sa.Column("id", sa.Integer(), primary_key=True), _org(),
        sa.Column("kind", sa.String(30), nullable=False), sa.Column("title", sa.String(300), nullable=False),
        sa.Column("model", sa.String(100), nullable=False), sa.Column("text", sa.Text(), nullable=False),
        sa.Column("context", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False))
    op.create_index("ix_ai_reports_org_id", "ai_reports", ["org_id"])
    op.create_index("ix_ai_reports_kind", "ai_reports", ["kind"])
    op.create_table("sdk_scans", sa.Column("id", sa.Integer(), primary_key=True), _org(),
        sa.Column("app_id", sa.Integer(), sa.ForeignKey("apps.id", ondelete="SET NULL"), nullable=True),
        sa.Column("label", sa.String(200), nullable=False), sa.Column("version", sa.String(60), nullable=False),
        sa.Column("platform", sa.String(10), nullable=False), sa.Column("file_name", sa.String(300), nullable=False),
        sa.Column("file_sha256", sa.String(64), nullable=False), sa.Column("size", sa.BigInteger(), nullable=False),
        sa.Column("engine", sa.String(60), nullable=False), sa.Column("engine_version", sa.String(40), nullable=False),
        sa.Column("sdks", sa.JSON(), nullable=False), sa.Column("scanned_at", sa.DateTime(), nullable=False))
    for c in ("org_id", "app_id", "scanned_at"):
        op.create_index(f"ix_sdk_scans_{c}", "sdk_scans", [c])


def downgrade():
    for t in ("sdk_scans", "ai_reports", "ai_brands", "ai_prompt_runs", "ai_prompts", "tracked_websites", "intel_records"):
        op.drop_table(t)
