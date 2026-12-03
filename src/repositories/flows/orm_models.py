"""Tables of the contract registry and the run manifests. Private to this package."""

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# The same convention as the job registry (conventions.md rule 8); each package keeps its metadata private.
NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s",
    "pk": "pk_%(table_name)s",
}
NODE_STATES = ("draft", "approved", "rejected", "retired")
FLOW_STATES = ("draft", "active", "superseded", "rejected")
KINDS = (
    "pdf_inspect",
    "vision_layout",
    "mode_router",
    "capture_check",
    "ocr",
    "htr",
    "ai_analysis",
    "image_fingerprint",
    "pdfa_validate",
    "antivirus_scan",
)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class NodeContractVersionRow(Base):
    __tablename__ = "node_contract_versions"
    __table_args__ = (
        UniqueConstraint("node_id", "version"),
        UniqueConstraint("author", "idempotency_key"),
        CheckConstraint(f"state IN {NODE_STATES}", name="state"),
        CheckConstraint(f"kind IN {KINDS}", name="kind"),
        Index(None, "node_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    node_id: Mapped[str] = mapped_column(String(40))
    kind: Mapped[str] = mapped_column(String(32))
    version: Mapped[str] = mapped_column(String(32))
    version_major: Mapped[int] = mapped_column(Integer)
    version_minor: Mapped[int] = mapped_column(Integer)
    version_patch: Mapped[int] = mapped_column(Integer)
    state: Mapped[str] = mapped_column(String(16))
    params: Mapped[dict[str, Any]] = mapped_column(postgresql.JSONB)
    model_name: Mapped[str | None] = mapped_column(Text)
    model_weights_sha256: Mapped[str | None] = mapped_column(String(64))
    model_license: Mapped[str | None] = mapped_column(Text)
    seed: Mapped[int] = mapped_column(BigInteger)
    device: Mapped[str] = mapped_column(String(8))
    is_deterministic: Mapped[bool]
    raster_dpi: Mapped[int | None] = mapped_column(Integer)
    timeout_seconds: Mapped[int] = mapped_column(Integer)
    on_failure: Mapped[str] = mapped_column(String(8))
    content_sha256: Mapped[str] = mapped_column(String(64))
    author: Mapped[str] = mapped_column(Text)
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    idempotency_key: Mapped[str | None] = mapped_column(Text)
    request_sha256: Mapped[str | None] = mapped_column(String(64))


class FlowVersionRow(Base):
    __tablename__ = "flow_versions"
    __table_args__ = (
        UniqueConstraint("flow_id", "version"),
        UniqueConstraint("author", "idempotency_key"),
        CheckConstraint(f"state IN {FLOW_STATES}", name="state"),
        Index("uq_flow_versions_flow_id_active", "flow_id", unique=True, postgresql_where=text("state = 'active'")),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    flow_id: Mapped[str] = mapped_column(String(40))
    version: Mapped[str] = mapped_column(String(32))
    version_major: Mapped[int] = mapped_column(Integer)
    version_minor: Mapped[int] = mapped_column(Integer)
    version_patch: Mapped[int] = mapped_column(Integer)
    state: Mapped[str] = mapped_column(String(16))
    content_sha256: Mapped[str] = mapped_column(String(64))
    author: Mapped[str] = mapped_column(Text)
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    idempotency_key: Mapped[str | None] = mapped_column(Text)
    request_sha256: Mapped[str | None] = mapped_column(String(64))


class FlowVersionNodeRow(Base):
    __tablename__ = "flow_version_nodes"
    __table_args__ = (UniqueConstraint("flow_version_id", "section", "position"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    flow_version_id: Mapped[int] = mapped_column(ForeignKey("flow_versions.id"))
    section: Mapped[str] = mapped_column(String(32))
    position: Mapped[int] = mapped_column(Integer)
    node_id: Mapped[str] = mapped_column(String(40))
    node_version: Mapped[str] = mapped_column(String(32))


class ContractDecisionRow(Base):
    __tablename__ = "contract_decisions"
    __table_args__ = (
        UniqueConstraint("decided_by", "idempotency_key"),
        CheckConstraint("(node_contract_version_id IS NULL) <> (flow_version_id IS NULL)", name="one_target"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    node_contract_version_id: Mapped[int | None] = mapped_column(ForeignKey("node_contract_versions.id"))
    flow_version_id: Mapped[int | None] = mapped_column(ForeignKey("flow_versions.id"))
    decision: Mapped[str] = mapped_column(String(16))
    decided_by: Mapped[str] = mapped_column(Text)
    comment: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    idempotency_key: Mapped[str | None] = mapped_column(Text)
    request_sha256: Mapped[str | None] = mapped_column(String(64))


class FlowRunRow(Base):
    __tablename__ = "flow_runs"
    __table_args__ = (UniqueConstraint("job_id"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    job_id: Mapped[UUID] = mapped_column(postgresql.UUID(as_uuid=True))  # no foreign key: index decision 4
    owner: Mapped[str] = mapped_column(Text)
    flow_id: Mapped[str] = mapped_column(String(40))
    flow_version: Mapped[str] = mapped_column(String(32))
    flow_content_sha256: Mapped[str] = mapped_column(String(64))
    requested_mode: Mapped[str] = mapped_column(String(16))
    mode: Mapped[str | None] = mapped_column(String(16))
    mode_decided_by: Mapped[str | None] = mapped_column(String(16))
    old_handwriting_page_share: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    input_sha256: Mapped[str] = mapped_column(String(64))
    output_sha256: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class FlowRunStepRow(Base):
    __tablename__ = "flow_run_steps"
    __table_args__ = (UniqueConstraint("flow_run_id", "position"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    flow_run_id: Mapped[int] = mapped_column(ForeignKey("flow_runs.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)
    node_id: Mapped[str] = mapped_column(String(40))
    kind: Mapped[str] = mapped_column(String(32))
    node_version: Mapped[str] = mapped_column(String(32))
    node_content_sha256: Mapped[str] = mapped_column(String(64))
    section: Mapped[str] = mapped_column(String(8))
    outcome: Mapped[str] = mapped_column(String(16))
    input_sha256: Mapped[str | None] = mapped_column(String(64))
    output_sha256: Mapped[str | None] = mapped_column(String(64))
    result_sha256: Mapped[str | None] = mapped_column(String(64))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
