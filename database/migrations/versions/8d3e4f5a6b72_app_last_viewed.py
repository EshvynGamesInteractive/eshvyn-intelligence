"""Apps opened by users are added to daily install-counter collection."""
from alembic import op
import sqlalchemy as sa

revision = '8d3e4f5a6b72'
down_revision = '7c2d3e4f5a61'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('apps') as b:
        b.add_column(sa.Column('last_viewed_at', sa.DateTime(), nullable=True))
        b.create_index('ix_apps_last_viewed_at', ['last_viewed_at'])


def downgrade():
    with op.batch_alter_table('apps') as b:
        b.drop_index('ix_apps_last_viewed_at')
        b.drop_column('last_viewed_at')
