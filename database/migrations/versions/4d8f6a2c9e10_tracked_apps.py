"""Organization app tracking and imported first-party daily downloads."""
from alembic import op
import sqlalchemy as sa
revision = '4d8f6a2c9e10'
down_revision = '2c7a9d1e4b60'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('tracked_apps',
        sa.Column('org_id', sa.Integer(), sa.ForeignKey('organizations.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('app_id', sa.Integer(), sa.ForeignKey('apps.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('kind', sa.String(20), nullable=False),
        sa.Column('added_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('added_at', sa.DateTime(), nullable=False))
    op.create_table('owned_daily_downloads',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('org_id', sa.Integer(), sa.ForeignKey('organizations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('app_id', sa.Integer(), sa.ForeignKey('apps.id', ondelete='CASCADE'), nullable=False),
        sa.Column('day', sa.Date(), nullable=False), sa.Column('country', sa.String(2), nullable=False),
        sa.Column('downloads', sa.BigInteger(), nullable=False), sa.Column('source', sa.String(100), nullable=False),
        sa.Column('imported_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('org_id', 'app_id', 'day', 'country'))
    op.create_index('ix_owned_daily_downloads_org_id', 'owned_daily_downloads', ['org_id'])
    op.create_index('ix_owned_daily_downloads_app_id', 'owned_daily_downloads', ['app_id'])


def downgrade():
    op.drop_table('owned_daily_downloads')
    op.drop_table('tracked_apps')
