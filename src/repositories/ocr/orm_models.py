"""Tables of the job registry. Private to this package: nothing outside `repositories/ocr` imports them."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s",
    "pk": "pk_%(table_name)s",
}
STATES = ("queued", "running", "rejected", "failed", "completed")


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class OcrJobRow(Base):
    __tablename__ = "ocr_jobs"
    __table_args__ = (
        CheckConstraint(f"state IN {STATES}", name="state"),
        UniqueConstraint("owner", "idempotency_key"),
        Index(None, "state", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(postgresql.UUID(as_uuid=True), primary_key=True)
    owner: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(String(16))
    is_fine_detail: Mapped[bool]
    input_hash_sha256: Mapped[str] = mapped_column(String(64))
    output_hash_sha256: Mapped[str | None] = mapped_column(String(64))
    page_count: Mapped[int | None] = mapped_column(Integer)
    pages_without_image: Mapped[list[int]] = mapped_column(ARRAY(Integer), default=list)
    language: Mapped[str] = mapped_column(String(16))
    engine: Mapped[str | None] = mapped_column(Text)
    idempotency_key: Mapped[str | None] = mapped_column(Text)
    has_result: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    reasons: Mapped[list["OcrJobReasonRow"]] = relationship(
        back_populates="job", cascade="all, delete-orphan", order_by="OcrJobReasonRow.position", lazy="raise"
    )


class OcrJobReasonRow(Base):
    __tablename__ = "ocr_job_reasons"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    ocr_job_id: Mapped[UUID] = mapped_column(ForeignKey("ocr_jobs.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    code: Mapped[str] = mapped_column(String(32))
    pages: Mapped[list[int]] = mapped_column(ARRAY(Integer), default=list)

    job: Mapped[OcrJobRow] = relationship(back_populates="reasons")
