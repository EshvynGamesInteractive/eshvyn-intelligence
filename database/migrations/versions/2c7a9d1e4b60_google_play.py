"""Google Play public install brackets."""
from alembic import op
import sqlalchemy as sa

revision = '2c7a9d1e4b60'
down_revision = '0afd0dc4bac4'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('play_listings',
                    sa.Column('app_id', sa.Integer(), sa.ForeignKey('apps.id', ondelete='CASCADE'), primary_key=True),
                    sa.Column('installs', sa.String(80), nullable=False),
                    sa.Column('min_installs', sa.BigInteger(), nullable=True),
                    sa.Column('observed_at', sa.DateTime(), nullable=False))


def downgrade():
    op.drop_table('play_listings')
