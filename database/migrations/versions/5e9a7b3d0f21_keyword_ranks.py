"""Observed public keyword result positions."""
from alembic import op
import sqlalchemy as sa
revision = '5e9a7b3d0f21'
down_revision = '4d8f6a2c9e10'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('keyword_ranks', sa.Column('id', sa.Integer(), primary_key=True),
                    sa.Column('term', sa.String(200), nullable=False), sa.Column('store', sa.String(20), nullable=False),
                    sa.Column('country', sa.String(2), nullable=False),
                    sa.Column('app_id', sa.Integer(), sa.ForeignKey('apps.id', ondelete='CASCADE'), nullable=False),
                    sa.Column('position', sa.Integer(), nullable=False), sa.Column('captured_hour', sa.DateTime(), nullable=False),
                    sa.UniqueConstraint('term','store','country','app_id','captured_hour'))
    for field in ('term','app_id','captured_hour'):
        op.create_index('ix_keyword_ranks_'+field, 'keyword_ranks', [field])


def downgrade():
    op.drop_table('keyword_ranks')
