"""create initial tables

Revision ID: 0001
Revises: 
Create Date: 2026-12-24 13:57:55.006697
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0001'
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('data_sources',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('code', sa.String(length=50), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('base_url', sa.String(length=255), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_data_sources')),
    sa.UniqueConstraint('code', name=op.f('uq_data_sources_code'))
    )
    op.create_table('leagues',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('code', sa.String(length=50), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('country', sa.String(length=100), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_leagues')),
    sa.UniqueConstraint('code', name=op.f('uq_leagues_code'))
    )
    op.create_table('model_versions',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=50), nullable=False),
    sa.Column('version', sa.String(length=50), nullable=False),
    sa.Column('configuration', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('training_info', postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_model_versions')),
    sa.UniqueConstraint('name', 'version', name=op.f('uq_model_versions_name_version'))
    )
    op.create_table('teams',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('country', sa.String(length=100), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_teams')),
    sa.UniqueConstraint('name', 'country', name=op.f('uq_teams_name_country'))
    )
    op.create_table('seasons',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('league_id', sa.Integer(), nullable=False),
    sa.Column('label', sa.String(length=20), nullable=False),
    sa.Column('start_date', sa.Date(), nullable=False),
    sa.Column('end_date', sa.Date(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('end_date > start_date', name=op.f('ck_seasons_dates_in_order')),
    sa.ForeignKeyConstraint(['league_id'], ['leagues.id'], name=op.f('fk_seasons_league_id_leagues')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_seasons')),
    sa.UniqueConstraint('league_id', 'label', name=op.f('uq_seasons_league_id_label'))
    )
    op.create_table('team_external_mappings',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('team_id', sa.Integer(), nullable=False),
    sa.Column('data_source_id', sa.Integer(), nullable=False),
    sa.Column('external_id', sa.String(length=100), nullable=False),
    sa.Column('external_name', sa.String(length=100), nullable=False),
    sa.Column('mapping_metadata', postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['data_source_id'], ['data_sources.id'], name=op.f('fk_team_external_mappings_data_source_id_data_sources')),
    sa.ForeignKeyConstraint(['team_id'], ['teams.id'], name=op.f('fk_team_external_mappings_team_id_teams')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_team_external_mappings')),
    sa.UniqueConstraint('data_source_id', 'external_id', name=op.f('uq_team_external_mappings_data_source_id_external_id'))
    )
    op.create_index(op.f('ix_team_external_mappings_team_id'), 'team_external_mappings', ['team_id'], unique=False)
    op.create_table('evaluation_results',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('model_version_id', sa.Integer(), nullable=False),
    sa.Column('league_id', sa.Integer(), nullable=True),
    sa.Column('season_id', sa.Integer(), nullable=True),
    sa.Column('dataset_split', sa.Enum('validation', 'holdout', name='dataset_split', native_enum=False, create_constraint=True, length=20), nullable=False),
    sa.Column('market', sa.String(length=50), nullable=False),
    sa.Column('period_start', sa.Date(), nullable=False),
    sa.Column('period_end', sa.Date(), nullable=False),
    sa.Column('sample_size', sa.Integer(), nullable=False),
    sa.Column('metrics', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('configuration', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('limitations', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('period_end >= period_start', name=op.f('ck_evaluation_results_period_in_order')),
    sa.CheckConstraint('sample_size > 0', name=op.f('ck_evaluation_results_sample_not_empty')),
    sa.ForeignKeyConstraint(['league_id'], ['leagues.id'], name=op.f('fk_evaluation_results_league_id_leagues')),
    sa.ForeignKeyConstraint(['model_version_id'], ['model_versions.id'], name=op.f('fk_evaluation_results_model_version_id_model_versions')),
    sa.ForeignKeyConstraint(['season_id'], ['seasons.id'], name=op.f('fk_evaluation_results_season_id_seasons')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_evaluation_results'))
    )
    op.create_index(op.f('ix_evaluation_results_model_version_id'), 'evaluation_results', ['model_version_id'], unique=False)
    op.create_table('matches',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('season_id', sa.Integer(), nullable=False),
    sa.Column('home_team_id', sa.Integer(), nullable=False),
    sa.Column('away_team_id', sa.Integer(), nullable=False),
    sa.Column('kickoff_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('matchday', sa.SmallInteger(), nullable=True),
    sa.Column('status', sa.Enum('scheduled', 'finished', 'postponed', 'cancelled', name='status', native_enum=False, create_constraint=True, length=20), nullable=False),
    sa.Column('home_goals', sa.SmallInteger(), nullable=True),
    sa.Column('away_goals', sa.SmallInteger(), nullable=True),
    sa.Column('data_source_id', sa.Integer(), nullable=False),
    sa.Column('external_id', sa.String(length=150), nullable=True),
    sa.Column('source_payload', postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True),
    sa.Column('imported_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('validation_status', sa.Enum('pending', 'verified', 'conflict', 'rejected', name='validation_status', native_enum=False, create_constraint=True, length=20), server_default='pending', nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status <> 'finished' OR home_goals IS NOT NULL", name=op.f('ck_matches_finished_has_score')),
    sa.CheckConstraint('(home_goals IS NULL) = (away_goals IS NULL)', name=op.f('ck_matches_goals_both_or_none')),
    sa.CheckConstraint('home_goals >= 0 AND away_goals >= 0', name=op.f('ck_matches_goals_not_negative')),
    sa.CheckConstraint('home_team_id <> away_team_id', name=op.f('ck_matches_different_teams')),
    sa.ForeignKeyConstraint(['away_team_id'], ['teams.id'], name=op.f('fk_matches_away_team_id_teams')),
    sa.ForeignKeyConstraint(['data_source_id'], ['data_sources.id'], name=op.f('fk_matches_data_source_id_data_sources')),
    sa.ForeignKeyConstraint(['home_team_id'], ['teams.id'], name=op.f('fk_matches_home_team_id_teams')),
    sa.ForeignKeyConstraint(['season_id'], ['seasons.id'], name=op.f('fk_matches_season_id_seasons')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_matches')),
    sa.UniqueConstraint('data_source_id', 'external_id', name=op.f('uq_matches_data_source_id_external_id')),
    sa.UniqueConstraint('season_id', 'home_team_id', 'away_team_id', name=op.f('uq_matches_season_id_home_team_id_away_team_id'))
    )
    op.create_index(op.f('ix_matches_away_team_id'), 'matches', ['away_team_id'], unique=False)
    op.create_index(op.f('ix_matches_home_team_id'), 'matches', ['home_team_id'], unique=False)
    op.create_index(op.f('ix_matches_kickoff_at'), 'matches', ['kickoff_at'], unique=False)
    op.create_table('predictions',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('match_id', sa.Integer(), nullable=False),
    sa.Column('model_version_id', sa.Integer(), nullable=False),
    sa.Column('generated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('data_cutoff_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('prob_home', sa.Double(), nullable=False),
    sa.Column('prob_draw', sa.Double(), nullable=False),
    sa.Column('prob_away', sa.Double(), nullable=False),
    sa.Column('expected_home_goals', sa.Double(), nullable=True),
    sa.Column('expected_away_goals', sa.Double(), nullable=True),
    sa.Column('markets', postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True),
    sa.Column('diagnostics', postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True),
    sa.Column('warnings', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
    sa.CheckConstraint('abs(prob_home + prob_draw + prob_away - 1) <= 1e-6', name=op.f('ck_predictions_probabilities_sum_to_one')),
    sa.CheckConstraint('data_cutoff_at <= generated_at', name=op.f('ck_predictions_cutoff_not_after_generation')),
    sa.CheckConstraint('prob_home BETWEEN 0 AND 1 AND prob_draw BETWEEN 0 AND 1 AND prob_away BETWEEN 0 AND 1', name=op.f('ck_predictions_probabilities_in_range')),
    sa.ForeignKeyConstraint(['match_id'], ['matches.id'], name=op.f('fk_predictions_match_id_matches')),
    sa.ForeignKeyConstraint(['model_version_id'], ['model_versions.id'], name=op.f('fk_predictions_model_version_id_model_versions')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_predictions')),
    sa.UniqueConstraint('match_id', 'model_version_id', 'data_cutoff_at', name=op.f('uq_predictions_match_id_model_version_id_data_cutoff_at'))
    )
    op.create_index(op.f('ix_predictions_model_version_id'), 'predictions', ['model_version_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_predictions_model_version_id'), table_name='predictions')
    op.drop_table('predictions')
    op.drop_index(op.f('ix_matches_kickoff_at'), table_name='matches')
    op.drop_index(op.f('ix_matches_home_team_id'), table_name='matches')
    op.drop_index(op.f('ix_matches_away_team_id'), table_name='matches')
    op.drop_table('matches')
    op.drop_index(op.f('ix_evaluation_results_model_version_id'), table_name='evaluation_results')
    op.drop_table('evaluation_results')
    op.drop_index(op.f('ix_team_external_mappings_team_id'), table_name='team_external_mappings')
    op.drop_table('team_external_mappings')
    op.drop_table('seasons')
    op.drop_table('teams')
    op.drop_table('model_versions')
    op.drop_table('leagues')
    op.drop_table('data_sources')
