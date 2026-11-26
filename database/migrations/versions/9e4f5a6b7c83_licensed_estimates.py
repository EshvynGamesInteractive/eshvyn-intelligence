"""Licensed (third-party) estimates and provider product id mapping."""
from alembic import op
import sqlalchemy as sa

revision = '9e4f5a6b7c83'
down_revision = '8d3e4f5a6b72'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('licensed_estimates',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('app_id', sa.Integer(), sa.ForeignKey('apps.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('provider', sa.String(40), nullable=False), sa.Column('day', sa.Date()),
        sa.Column('period', sa.String(20), nullable=False, server_default='day'),
        sa.Column('country', sa.String(3), nullable=False, server_default='ww'),
        sa.Column('downloads', sa.BigInteger()), sa.Column('revenue', sa.Float()),
        sa.Column('fetched_at', sa.DateTime(), nullable=False, index=True),
        sa.UniqueConstraint('app_id', 'provider', 'day', 'country'))
    op.create_table('provider_product_ids',
        sa.Column('app_id', sa.Integer(), sa.ForeignKey('apps.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('provider', sa.String(40), primary_key=True),
        sa.Column('external_id', sa.String(80), nullable=False))


def downgrade():
    op.drop_table('provider_product_ids')
    op.drop_table('licensed_estimates')
