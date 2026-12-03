"""Create the run manifests: flow_runs and flow_run_steps.

Revision ID: 202612030200
Revises: 202612030100
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "202612030200"
down_revision = "202612030100"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "flow_runs",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("job_id", postgresql.UUID(as_uuid=True), nullable=False),  # no foreign key to ocr_jobs on purpose
        sa.Column("owner", sa.Text(), nullable=False),
        sa.Column("flow_id", sa.String(40), nullable=False),
        sa.Column("flow_version", sa.String(32), nullable=False),
        sa.Column("flow_content_sha256", sa.String(64), nullable=False),
        sa.Column("requested_mode", sa.String(16), nullable=False),
        sa.Column("mode", sa.String(16), nullable=True),
        sa.Column("mode_decided_by", sa.String(16), nullable=True),
        sa.Column("old_handwriting_page_share", sa.Numeric(5, 4), nullable=True),
        sa.Column("input_sha256", sa.String(64), nullable=False),
        sa.Column("output_sha256", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_flow_runs"),
        sa.UniqueConstraint("job_id", name="uq_flow_runs_job_id"),
    )
    op.create_table(
        "flow_run_steps",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("flow_run_id", sa.BigInteger(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("node_id", sa.String(40), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("node_version", sa.String(32), nullable=False),
        sa.Column("node_content_sha256", sa.String(64), nullable=False),
        sa.Column("section", sa.String(8), nullable=False),
        sa.Column("outcome", sa.String(16), nullable=False),
        sa.Column("input_sha256", sa.String(64), nullable=True),
        sa.Column("output_sha256", sa.String(64), nullable=True),
        sa.Column("result_sha256", sa.String(64), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_flow_run_steps"),
        sa.ForeignKeyConstraint(
            ["flow_run_id"], ["flow_runs.id"], name="fk_flow_run_steps_flow_run_id", ondelete="CASCADE"
        ),
        sa.UniqueConstraint("flow_run_id", "position", name="uq_flow_run_steps_flow_run_id_position"),
    )


def downgrade() -> None:
    op.drop_table("flow_run_steps")
    op.drop_table("flow_runs")
