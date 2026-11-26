"""Play install counter history; optional revenue on owned imports."""
from alembic import op
import sqlalchemy as sa

revision = '7c2d3e4f5a61'
down_revision = '6a1b2c3d4e50'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('app_snapshots') as b:
        b.add_column(sa.Column('max_installs', sa.BigInteger(), nullable=True))
    with op.batch_alter_table('play_listings') as b:
        b.add_column(sa.Column('max_installs', sa.BigInteger(), nullable=True))
    with op.batch_alter_table('owned_daily_downloads') as b:
        b.add_column(sa.Column('revenue', sa.Float(), nullable=True))
        b.add_column(sa.Column('currency', sa.String(3), nullable=False, server_default=''))


def downgrade():
    with op.batch_alter_table('owned_daily_downloads') as b:
        b.drop_column('currency')
        b.drop_column('revenue')
    with op.batch_alter_table('play_listings') as b:
        b.drop_column('max_installs')
    with op.batch_alter_table('app_snapshots') as b:
        b.drop_column('max_installs')
