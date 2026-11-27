"""Custom dashboards (widget layouts per organization)."""
from alembic import op
import sqlalchemy as sa

revision = 'af5a6b7c8d94'
down_revision = '9e4f5a6b7c83'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('custom_dashboards',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('org_id', sa.Integer(), sa.ForeignKey('organizations.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('owner_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('name', sa.String(200), nullable=False),
        sa.Column('widgets', sa.JSON(), nullable=False),
        sa.Column('shared', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False))


def downgrade():
    op.drop_table('custom_dashboards')
