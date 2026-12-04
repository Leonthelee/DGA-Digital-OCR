"""Create the annotations of the visionLayout node: vision_annotations, vision_pages and vision_regions.

Revision ID: 202612030300
Revises: 202612030200
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "202612030300"
down_revision = "202612030200"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "vision_annotations",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("job_id", postgresql.UUID(as_uuid=True), nullable=False),  # no foreign key, as flow_runs
        sa.Column("owner", sa.Text(), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("reason", sa.String(32), nullable=True),
        sa.Column("node_version", sa.String(32), nullable=False),
        sa.Column("node_content_sha256", sa.String(64), nullable=False),
        sa.Column("model_name", sa.Text(), nullable=False),
        sa.Column("weights_sha256", sa.String(64), nullable=False),
        sa.Column("device", sa.String(8), nullable=False),
        sa.Column("result_sha256", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_vision_annotations"),
        sa.UniqueConstraint("job_id", name="uq_vision_annotations_job_id"),
        sa.CheckConstraint("state IN ('completed', 'failed')", name="ck_vision_annotations_state"),
        sa.CheckConstraint("state <> 'failed' OR reason IS NOT NULL", name="ck_vision_annotations_failed_has_reason"),
        sa.CheckConstraint(
            "state <> 'completed' OR result_sha256 IS NOT NULL",
            name="ck_vision_annotations_completed_has_result_sha256",
        ),
    )
    op.create_table(
        "vision_pages",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("vision_annotation_id", sa.BigInteger(), nullable=False),
        sa.Column("page", sa.Integer(), nullable=False),
        sa.Column("flags", postgresql.ARRAY(sa.String(32)), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_vision_pages"),
        sa.ForeignKeyConstraint(
            ["vision_annotation_id"],
            ["vision_annotations.id"],
            name="fk_vision_pages_vision_annotation_id",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("vision_annotation_id", "page", name="uq_vision_pages_vision_annotation_id_page"),
    )
    op.create_table(
        "vision_regions",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("vision_annotation_id", sa.BigInteger(), nullable=False),
        sa.Column("page", sa.Integer(), nullable=False),
        sa.Column("region_class", sa.String(24), nullable=False),
        sa.Column("left", sa.Numeric(6, 4), nullable=False),
        sa.Column("top", sa.Numeric(6, 4), nullable=False),
        sa.Column("right", sa.Numeric(6, 4), nullable=False),
        sa.Column("bottom", sa.Numeric(6, 4), nullable=False),
        sa.Column("confidence", sa.Numeric(4, 3), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_vision_regions"),
        sa.ForeignKeyConstraint(
            ["vision_annotation_id"],
            ["vision_annotations.id"],
            name="fk_vision_regions_vision_annotation_id",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "vision_annotation_id", "page", "position", name="uq_vision_regions_vision_annotation_id_page_position"
        ),
    )


def downgrade() -> None:
    op.drop_table("vision_regions")
    op.drop_table("vision_pages")
    op.drop_table("vision_annotations")
