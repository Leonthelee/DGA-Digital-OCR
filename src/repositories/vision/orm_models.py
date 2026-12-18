"""Tables of the annotations. Private to this package."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    MetaData,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

# The same convention as the other packages (conventions.md rule 8); each package keeps its metadata private.
NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s",
    "pk": "pk_%(table_name)s",
}
STORED_STATES = ("completed", "failed")


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class VisionAnnotationRow(Base):
    __tablename__ = "vision_annotations"
    __table_args__ = (
        UniqueConstraint("job_id"),
        CheckConstraint(f"state IN {STORED_STATES}", name="state"),
        CheckConstraint("state <> 'failed' OR reason IS NOT NULL", name="failed_has_reason"),
        CheckConstraint("state <> 'completed' OR result_sha256 IS NOT NULL", name="completed_has_result_sha256"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    job_id: Mapped[UUID] = mapped_column(postgresql.UUID(as_uuid=True))  # no foreign key, as `flow_runs`
    owner: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str | None] = mapped_column(String(32))
    node_version: Mapped[str] = mapped_column(String(32))
    node_content_sha256: Mapped[str] = mapped_column(String(64))
    model_name: Mapped[str] = mapped_column(Text)
    weights_sha256: Mapped[str] = mapped_column(String(64))
    device: Mapped[str] = mapped_column(String(8))
    result_sha256: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    pages: Mapped[list["VisionPageRow"]] = relationship(order_by="VisionPageRow.page", lazy="raise", viewonly=True)
    regions: Mapped[list["VisionRegionRow"]] = relationship(
        order_by="(VisionRegionRow.page, VisionRegionRow.position)", lazy="raise", viewonly=True
    )


class VisionPageRow(Base):
    """One per page, so a page without regions still exists and keeps its flags."""

    __tablename__ = "vision_pages"
    __table_args__ = (UniqueConstraint("vision_annotation_id", "page"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    vision_annotation_id: Mapped[int] = mapped_column(ForeignKey("vision_annotations.id", ondelete="CASCADE"))
    page: Mapped[int] = mapped_column(Integer)
    flags: Mapped[list[str]] = mapped_column(postgresql.ARRAY(String(32)))


class VisionRegionRow(Base):
    __tablename__ = "vision_regions"
    __table_args__ = (UniqueConstraint("vision_annotation_id", "page", "position"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    vision_annotation_id: Mapped[int] = mapped_column(ForeignKey("vision_annotations.id", ondelete="CASCADE"))
    page: Mapped[int] = mapped_column(Integer)
    region_class: Mapped[str] = mapped_column(String(24))
    left: Mapped[Decimal] = mapped_column(Numeric(6, 4))
    top: Mapped[Decimal] = mapped_column(Numeric(6, 4))
    right: Mapped[Decimal] = mapped_column(Numeric(6, 4))
    bottom: Mapped[Decimal] = mapped_column(Numeric(6, 4))
    confidence: Mapped[Decimal] = mapped_column(Numeric(4, 3))
    position: Mapped[int] = mapped_column(Integer)  # order inside the page: the canonical order
