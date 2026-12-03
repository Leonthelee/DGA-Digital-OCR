"""Create the job registry: ocr_jobs and ocr_job_reasons.

Revision ID: 202612030000
Revises:
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "202612030000"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ocr_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("owner", sa.Text(), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("is_fine_detail", sa.Boolean(), nullable=False),
        sa.Column("input_hash_sha256", sa.String(64), nullable=False),
        sa.Column("output_hash_sha256", sa.String(64), nullable=True),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("pages_without_image", postgresql.ARRAY(sa.Integer()), nullable=False, server_default="{}"),
        sa.Column("language", sa.String(16), nullable=False),
        sa.Column("engine", sa.Text(), nullable=True),
        sa.Column("idempotency_key", sa.Text(), nullable=True),
        sa.Column("has_result", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_ocr_jobs"),
        sa.UniqueConstraint("owner", "idempotency_key", name="uq_ocr_jobs_owner_idempotency_key"),
        sa.CheckConstraint(
            "state IN ('queued', 'running', 'rejected', 'failed', 'completed')", name="ck_ocr_jobs_state"
        ),
    )
    op.create_index("ix_ocr_jobs_state_created_at", "ocr_jobs", ["state", "created_at"])
    op.create_index("ix_ocr_jobs_has_result_completed_at", "ocr_jobs", ["has_result", "completed_at"])
    op.create_table(
        "ocr_job_reasons",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("ocr_job_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(32), nullable=False),
        sa.Column("pages", postgresql.ARRAY(sa.Integer()), nullable=False, server_default="{}"),
        sa.PrimaryKeyConstraint("id", name="pk_ocr_job_reasons"),
        sa.ForeignKeyConstraint(
            ["ocr_job_id"], ["ocr_jobs.id"], name="fk_ocr_job_reasons_ocr_job_id", ondelete="CASCADE"
        ),
    )
    op.create_index("ix_ocr_job_reasons_ocr_job_id", "ocr_job_reasons", ["ocr_job_id"])


def downgrade() -> None:
    op.drop_index("ix_ocr_job_reasons_ocr_job_id", table_name="ocr_job_reasons")
    op.drop_table("ocr_job_reasons")
    op.drop_index("ix_ocr_jobs_has_result_completed_at", table_name="ocr_jobs")
    op.drop_index("ix_ocr_jobs_state_created_at", table_name="ocr_jobs")
    op.drop_table("ocr_jobs")
