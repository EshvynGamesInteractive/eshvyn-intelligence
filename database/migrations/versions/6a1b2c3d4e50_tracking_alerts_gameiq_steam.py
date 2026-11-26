"""Install-bracket history, tracked keywords, alerts/notifications, Game IQ tags, Steam."""
from alembic import op
import sqlalchemy as sa

revision = '6a1b2c3d4e50'
down_revision = '5e9a7b3d0f21'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('app_snapshots') as b:
        b.add_column(sa.Column('min_installs', sa.BigInteger(), nullable=True))
        b.add_column(sa.Column('installs', sa.String(80), nullable=False, server_default=''))
    op.create_table('tracked_keywords',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('org_id', sa.Integer(), sa.ForeignKey('organizations.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('term', sa.String(200), nullable=False), sa.Column('store', sa.String(20), nullable=False),
        sa.Column('country', sa.String(2), nullable=False),
        sa.Column('created_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False), sa.Column('last_checked_at', sa.DateTime()),
        sa.Column('last_error', sa.Text(), nullable=False, server_default=''),
        sa.UniqueConstraint('org_id', 'term', 'store', 'country'))
    op.create_table('alert_rules',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('org_id', sa.Integer(), sa.ForeignKey('organizations.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('created_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('name', sa.String(200), nullable=False), sa.Column('metric', sa.String(40), nullable=False),
        sa.Column('threshold', sa.Float(), nullable=False, server_default='0'),
        sa.Column('app_id', sa.Integer(), sa.ForeignKey('apps.id', ondelete='CASCADE')),
        sa.Column('active', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('created_at', sa.DateTime(), nullable=False), sa.Column('last_evaluated_at', sa.DateTime()))
    op.create_table('notifications',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('org_id', sa.Integer(), sa.ForeignKey('organizations.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('rule_id', sa.Integer(), sa.ForeignKey('alert_rules.id', ondelete='SET NULL')),
        sa.Column('app_id', sa.Integer(), sa.ForeignKey('apps.id', ondelete='CASCADE')),
        sa.Column('kind', sa.String(40), nullable=False), sa.Column('title', sa.String(300), nullable=False),
        sa.Column('body', sa.Text(), nullable=False, server_default=''), sa.Column('evidence', sa.JSON(), nullable=False),
        sa.Column('dedupe_key', sa.String(200), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False, index=True), sa.Column('read_at', sa.DateTime()),
        sa.Column('delivered', sa.JSON(), nullable=False), sa.UniqueConstraint('org_id', 'dedupe_key'))
    op.create_table('org_settings',
        sa.Column('org_id', sa.Integer(), sa.ForeignKey('organizations.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('slack_webhook_url', sa.String(500), nullable=False, server_default=''))
    op.create_table('app_tags',
        sa.Column('app_id', sa.Integer(), sa.ForeignKey('apps.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('tag', sa.String(60), primary_key=True), sa.Column('scheme', sa.String(30), nullable=False),
        sa.Column('matched_terms', sa.JSON(), nullable=False), sa.Column('method', sa.String(40), nullable=False),
        sa.Column('tagged_at', sa.DateTime(), nullable=False))
    op.create_table('steam_games',
        sa.Column('id', sa.Integer(), primary_key=True), sa.Column('appid', sa.Integer(), nullable=False, unique=True, index=True),
        sa.Column('name', sa.String(300), nullable=False, index=True),
        sa.Column('app_type', sa.String(20), nullable=False, server_default=''),
        sa.Column('developers', sa.JSON(), nullable=False),
        sa.Column('publishers', sa.JSON(), nullable=False), sa.Column('genres', sa.JSON(), nullable=False), sa.Column('categories', sa.JSON(), nullable=False),
        sa.Column('release_date', sa.String(40), nullable=False, server_default=''),
        sa.Column('coming_soon', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('is_free', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('price_final', sa.Float()), sa.Column('currency', sa.String(3), nullable=False, server_default=''),
        sa.Column('discount_pct', sa.Integer()), sa.Column('header_image', sa.String(500), nullable=False, server_default=''),
        sa.Column('short_description', sa.Text(), nullable=False, server_default=''),
        sa.Column('review_total', sa.Integer()), sa.Column('review_positive', sa.Integer()),
        sa.Column('review_score_desc', sa.String(60), nullable=False, server_default=''),
        sa.Column('current_players', sa.Integer()), sa.Column('enriched_at', sa.DateTime()),
        sa.Column('first_seen', sa.DateTime(), nullable=False))
    op.create_table('steam_snapshots',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('game_id', sa.Integer(), sa.ForeignKey('steam_games.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('captured_on', sa.Date(), nullable=False), sa.Column('current_players', sa.Integer()),
        sa.Column('review_total', sa.Integer()), sa.Column('review_positive', sa.Integer()),
        sa.Column('price_final', sa.Float()), sa.Column('discount_pct', sa.Integer()),
        sa.UniqueConstraint('game_id', 'captured_on'))
    op.create_table('tracked_steam_games',
        sa.Column('org_id', sa.Integer(), sa.ForeignKey('organizations.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('game_id', sa.Integer(), sa.ForeignKey('steam_games.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('kind', sa.String(20), nullable=False, server_default='competitor'),
        sa.Column('added_at', sa.DateTime(), nullable=False))


def downgrade():
    for t in ('tracked_steam_games', 'steam_snapshots', 'steam_games', 'app_tags', 'org_settings',
              'notifications', 'alert_rules', 'tracked_keywords'):
        op.drop_table(t)
    with op.batch_alter_table('app_snapshots') as b:
        b.drop_column('installs')
        b.drop_column('min_installs')
