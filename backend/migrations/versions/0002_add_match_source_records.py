"""add match source records

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-24 17:03:37.475307
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0002'
down_revision: str | Sequence[str] | None = '0001'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('match_source_records',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('data_source_id', sa.Integer(), nullable=False),
    sa.Column('season_id', sa.Integer(), nullable=False),
    sa.Column('external_id', sa.String(length=250), nullable=False),
    sa.Column('match_id', sa.Integer(), nullable=True),
    sa.Column('is_current', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('kickoff_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('kickoff_confirmed', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('status', sa.Enum('scheduled', 'finished', 'postponed', 'cancelled', name='status', native_enum=False, create_constraint=True, length=20), nullable=True),
    sa.Column('home_goals', sa.SmallInteger(), nullable=True),
    sa.Column('away_goals', sa.SmallInteger(), nullable=True),
    sa.Column('issues', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
    sa.Column('first_seen_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('last_seen_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("status <> 'finished' OR home_goals IS NOT NULL", name=op.f('ck_match_source_records_finished_has_score')),
    sa.CheckConstraint('(home_goals IS NULL) = (away_goals IS NULL)', name=op.f('ck_match_source_records_goals_both_or_none')),
    sa.CheckConstraint('home_goals >= 0 AND away_goals >= 0', name=op.f('ck_match_source_records_goals_not_negative')),
    sa.ForeignKeyConstraint(['data_source_id'], ['data_sources.id'], name=op.f('fk_match_source_records_data_source_id_data_sources')),
    sa.ForeignKeyConstraint(['match_id'], ['matches.id'], name=op.f('fk_match_source_records_match_id_matches')),
    sa.ForeignKeyConstraint(['season_id'], ['seasons.id'], name=op.f('fk_match_source_records_season_id_seasons')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_match_source_records'))
    )
    op.create_index(op.f('ix_match_source_records_match_id'), 'match_source_records', ['match_id'], unique=False)
    op.create_index(op.f('ix_match_source_records_season_id'), 'match_source_records', ['season_id'], unique=False)
    op.create_index('uq_match_source_records_current', 'match_source_records', ['data_source_id', 'external_id'], unique=True, postgresql_where=sa.text('is_current'))
    op.add_column('matches', sa.Column('kickoff_confirmed', sa.Boolean(), server_default=sa.text('true'), nullable=False))
    op.add_column('matches', sa.Column('resolution', postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True))


def downgrade() -> None:
    op.drop_column('matches', 'resolution')
    op.drop_column('matches', 'kickoff_confirmed')
    op.drop_index('uq_match_source_records_current', table_name='match_source_records', postgresql_where=sa.text('is_current'))
    op.drop_index(op.f('ix_match_source_records_season_id'), table_name='match_source_records')
    op.drop_index(op.f('ix_match_source_records_match_id'), table_name='match_source_records')
    op.drop_table('match_source_records')
