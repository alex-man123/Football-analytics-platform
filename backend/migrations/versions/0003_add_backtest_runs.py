"""add backtest runs, and a unique constraint for evaluation results

Nothing is deleted. If evaluation_results had duplicates, the constraint would fail and the
whole migration would be undone, because PostgreSQL runs it in one transaction.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-28 14:08:45.353715
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0003'
down_revision: str | Sequence[str] | None = '0002'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('backtest_runs',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('status', sa.Enum('pending', 'running', 'completed', 'failed', name='status', native_enum=False, create_constraint=True, length=20), server_default='pending', nullable=False),
    sa.Column('request', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('results', postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True),
    sa.Column('error_type', sa.String(length=50), nullable=True),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("(status = 'completed') = (results IS NOT NULL)", name=op.f('ck_backtest_runs_completed_has_results')),
    sa.CheckConstraint("(status = 'failed') = (error_type IS NOT NULL)", name=op.f('ck_backtest_runs_failed_has_error')),
    sa.CheckConstraint("(status IN ('completed', 'failed')) = (finished_at IS NOT NULL)", name=op.f('ck_backtest_runs_finished_has_time')),
    sa.CheckConstraint("CASE status WHEN 'pending' THEN started_at IS NULL WHEN 'failed' THEN true ELSE started_at IS NOT NULL END", name=op.f('ck_backtest_runs_started_has_time')),
    sa.CheckConstraint('started_at >= created_at AND finished_at >= coalesce(started_at, created_at)', name=op.f('ck_backtest_runs_times_in_order')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_backtest_runs'))
    )
    op.create_index('uq_backtest_runs_active', 'backtest_runs', [sa.literal_column('(true)')], unique=True, postgresql_where=sa.text("status IN ('pending', 'running')"))
    op.create_unique_constraint('uq_evaluation_results_scope', 'evaluation_results', ['model_version_id', 'league_id', 'season_id', 'dataset_split', 'market'], postgresql_nulls_not_distinct=True)


def downgrade() -> None:
    op.drop_constraint('uq_evaluation_results_scope', 'evaluation_results', type_='unique')
    op.drop_index('uq_backtest_runs_active', table_name='backtest_runs', postgresql_where=sa.text("status IN ('pending', 'running')"))
    op.drop_table('backtest_runs')
