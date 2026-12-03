"""Create the contract registry and its bootstrap flow (REQ-FLOW-013).

Revision ID: 202612030100
Revises: 202612030000
"""

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "202612030100"
down_revision = "202612030000"
branch_labels = None
depends_on = None

BOOTSTRAP_AT = datetime(2026, 12, 3, 0, 0, tzinfo=UTC)
AUTHOR = "migration"
DECIDER = "reviewer"
NODE_COMMENT = "Bootstrap contract: the values OCR jobs used before flows existed."
DECISION_COMMENT = "Reviewed with the pull request that adds this migration."
VERSION = "1.0.0"
TIMEOUT_SECONDS = 1800

# kind (camelCase, as hashed) -> (stored kind, failure policy, params)
BOOTSTRAP_NODES: dict[str, tuple[str, str, dict[str, Any]]] = {
    "pdfInspect": ("pdf_inspect", "fail", {}),
    "modeRouter": (
        "mode_router",
        "fail",
        {"oldHandwritingPageShare": 0.3, "defaultMode": "normalized", "allowCallerMode": True},
    ),
    "captureCheck": (
        "capture_check",
        "reject",
        {
            "minDpi": 300,
            "fineDetailMinDpi": 600,
            "allowedColorModes": ["gray8", "rgb24"],
            "requirePortrait": True,
            "dpiTolerancePercent": 1,
        },
    ),
    "ocr": ("ocr", "fail", {"language": "spa", "pdfaLevel": "2b"}),
    "imageFingerprint": ("image_fingerprint", "fail", {}),
    "pdfaValidate": ("pdfa_validate", "fail", {}),
    "antivirusScan": ("antivirus_scan", "fail", {}),
}
FLOW_ID = "ocrStandard"
FLOW_SECTIONS = {
    "head": ["pdfInspect", "modeRouter"],
    "branch_normalized": ["captureCheck", "ocr"],
    "branch_old_handwriting": ["captureCheck", "ocr"],
    "tail": ["imageFingerprint", "pdfaValidate", "antivirusScan"],
}


def _canonical_sha256(value: Any) -> str:  # noqa: ANN401
    # Frozen copy of src.domains.flows.canonical: a migration never imports src and never changes after release.
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def bootstrap_rows() -> dict[str, Any]:
    """The rows this migration inserts, without touching a database (a unit test recomputes the hashes)."""
    nodes = []
    for node_id, (stored_kind, on_failure, params) in BOOTSTRAP_NODES.items():
        determinism = {"seed": 0, "device": "cpu", "deterministic": True, "rasterDpi": None}
        content = {
            "nodeId": node_id,
            "kind": node_id,
            "version": VERSION,
            "params": params,
            "model": None,
            "determinism": determinism,
            "timeoutSeconds": TIMEOUT_SECONDS,
            "onFailure": on_failure,
        }
        nodes.append(
            {
                "node_id": node_id,
                "kind": stored_kind,
                "on_failure": on_failure,
                "params": params,
                "content_sha256": _canonical_sha256(content),
            }
        )

    def refs(ids: list[str]) -> list[dict[str, str]]:
        return [{"nodeId": node_id, "version": VERSION} for node_id in ids]

    flow_content = {
        "flowId": FLOW_ID,
        "version": VERSION,
        "head": refs(FLOW_SECTIONS["head"]),
        "branches": {
            "normalized": refs(FLOW_SECTIONS["branch_normalized"]),
            "oldHandwriting": refs(FLOW_SECTIONS["branch_old_handwriting"]),
        },
        "tail": refs(FLOW_SECTIONS["tail"]),
    }
    flow = {
        "flow_id": FLOW_ID,
        "version": VERSION,
        "sections": FLOW_SECTIONS,
        "content_sha256": _canonical_sha256(flow_content),
    }
    return {"nodes": nodes, "flow": flow}


def _create_tables() -> None:
    op.create_table(
        "node_contract_versions",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("node_id", sa.String(40), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("version", sa.String(32), nullable=False),
        sa.Column("version_major", sa.Integer(), nullable=False),
        sa.Column("version_minor", sa.Integer(), nullable=False),
        sa.Column("version_patch", sa.Integer(), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("params", postgresql.JSONB(), nullable=False),
        sa.Column("model_name", sa.Text(), nullable=True),
        sa.Column("model_weights_sha256", sa.String(64), nullable=True),
        sa.Column("model_license", sa.Text(), nullable=True),
        sa.Column("seed", sa.BigInteger(), nullable=False),
        sa.Column("device", sa.String(8), nullable=False),
        sa.Column("is_deterministic", sa.Boolean(), nullable=False),
        sa.Column("raster_dpi", sa.Integer(), nullable=True),
        sa.Column("timeout_seconds", sa.Integer(), nullable=False),
        sa.Column("on_failure", sa.String(8), nullable=False),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("author", sa.Text(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("idempotency_key", sa.Text(), nullable=True),
        sa.Column("request_sha256", sa.String(64), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_node_contract_versions"),
        sa.UniqueConstraint("node_id", "version", name="uq_node_contract_versions_node_id_version"),
        sa.UniqueConstraint("author", "idempotency_key", name="uq_node_contract_versions_author_idempotency_key"),
        sa.CheckConstraint(
            "state IN ('draft', 'approved', 'rejected', 'retired')", name="ck_node_contract_versions_state"
        ),
        sa.CheckConstraint(
            "kind IN ('pdf_inspect', 'vision_layout', 'mode_router', 'capture_check', 'ocr', 'htr', "
            "'ai_analysis', 'image_fingerprint', 'pdfa_validate', 'antivirus_scan')",
            name="ck_node_contract_versions_kind",
        ),
    )
    op.create_index("ix_node_contract_versions_node_id", "node_contract_versions", ["node_id"])
    op.create_table(
        "flow_versions",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("flow_id", sa.String(40), nullable=False),
        sa.Column("version", sa.String(32), nullable=False),
        sa.Column("version_major", sa.Integer(), nullable=False),
        sa.Column("version_minor", sa.Integer(), nullable=False),
        sa.Column("version_patch", sa.Integer(), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("author", sa.Text(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("idempotency_key", sa.Text(), nullable=True),
        sa.Column("request_sha256", sa.String(64), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_flow_versions"),
        sa.UniqueConstraint("flow_id", "version", name="uq_flow_versions_flow_id_version"),
        sa.UniqueConstraint("author", "idempotency_key", name="uq_flow_versions_author_idempotency_key"),
        sa.CheckConstraint("state IN ('draft', 'active', 'superseded', 'rejected')", name="ck_flow_versions_state"),
    )
    op.create_index(
        "uq_flow_versions_flow_id_active",
        "flow_versions",
        ["flow_id"],
        unique=True,
        postgresql_where=sa.text("state = 'active'"),
    )
    op.create_table(
        "flow_version_nodes",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("flow_version_id", sa.BigInteger(), nullable=False),
        sa.Column("section", sa.String(32), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("node_id", sa.String(40), nullable=False),
        sa.Column("node_version", sa.String(32), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_flow_version_nodes"),
        sa.ForeignKeyConstraint(
            ["flow_version_id"], ["flow_versions.id"], name="fk_flow_version_nodes_flow_version_id"
        ),
        sa.UniqueConstraint(
            "flow_version_id", "section", "position", name="uq_flow_version_nodes_flow_version_id_section_position"
        ),
    )
    op.create_table(
        "contract_decisions",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("node_contract_version_id", sa.BigInteger(), nullable=True),
        sa.Column("flow_version_id", sa.BigInteger(), nullable=True),
        sa.Column("decision", sa.String(16), nullable=False),
        sa.Column("decided_by", sa.Text(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("idempotency_key", sa.Text(), nullable=True),
        sa.Column("request_sha256", sa.String(64), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_contract_decisions"),
        sa.ForeignKeyConstraint(
            ["node_contract_version_id"],
            ["node_contract_versions.id"],
            name="fk_contract_decisions_node_contract_version_id",
        ),
        sa.ForeignKeyConstraint(
            ["flow_version_id"], ["flow_versions.id"], name="fk_contract_decisions_flow_version_id"
        ),
        sa.UniqueConstraint("decided_by", "idempotency_key", name="uq_contract_decisions_decided_by_idempotency_key"),
        sa.CheckConstraint(
            "(node_contract_version_id IS NULL) <> (flow_version_id IS NULL)", name="ck_contract_decisions_one_target"
        ),
    )


def _insert_bootstrap() -> None:
    rows = bootstrap_rows()
    connection = op.get_bind()
    for node in rows["nodes"]:
        node_pk = connection.execute(
            sa.text(
                "INSERT INTO node_contract_versions (node_id, kind, version, version_major, version_minor, "
                "version_patch, state, params, seed, device, is_deterministic, timeout_seconds, on_failure, "
                "content_sha256, author, comment, created_at) VALUES (:node_id, :kind, :version, 1, 0, 0, "
                "'approved', CAST(:params AS jsonb), 0, 'cpu', true, :timeout, :on_failure, :content_sha256, "
                ":author, :comment, :at) ON CONFLICT DO NOTHING RETURNING id"
            ),
            {
                **node,
                "params": json.dumps(node["params"]),
                "version": VERSION,
                "timeout": TIMEOUT_SECONDS,
                "author": AUTHOR,
                "comment": NODE_COMMENT,
                "at": BOOTSTRAP_AT,
            },
        ).scalar()
        if node_pk is not None:
            _insert_decision("node_contract_version_id", node_pk)
    flow = rows["flow"]
    flow_pk = connection.execute(
        sa.text(
            "INSERT INTO flow_versions (flow_id, version, version_major, version_minor, version_patch, state, "
            "content_sha256, author, comment, created_at) VALUES (:flow_id, :version, 1, 0, 0, 'active', "
            ":content_sha256, :author, :comment, :at) ON CONFLICT DO NOTHING RETURNING id"
        ),
        {
            "flow_id": flow["flow_id"],
            "version": VERSION,
            "content_sha256": flow["content_sha256"],
            "author": AUTHOR,
            "comment": "Bootstrap flow: the OCR job as it ran before flows existed.",
            "at": BOOTSTRAP_AT,
        },
    ).scalar()
    if flow_pk is None:
        return
    for section, node_ids in flow["sections"].items():
        for position, node_id in enumerate(node_ids):
            connection.execute(
                sa.text(
                    "INSERT INTO flow_version_nodes (flow_version_id, section, position, node_id, node_version) "
                    "VALUES (:pk, :section, :position, :node_id, :version) ON CONFLICT DO NOTHING"
                ),
                {"pk": flow_pk, "section": section, "position": position, "node_id": node_id, "version": VERSION},
            )
    _insert_decision("flow_version_id", flow_pk)


def _insert_decision(column: str, target: int) -> None:
    op.get_bind().execute(
        sa.text(
            f"INSERT INTO contract_decisions ({column}, decision, decided_by, comment, decided_at) "  # noqa: S608  # column is one of two constants
            "VALUES (:target, 'approved', :decider, :comment, :at)"
        ),
        {"target": target, "decider": DECIDER, "comment": DECISION_COMMENT, "at": BOOTSTRAP_AT},
    )


def upgrade() -> None:
    _create_tables()
    _insert_bootstrap()


def downgrade() -> None:
    op.drop_table("contract_decisions")
    op.drop_table("flow_version_nodes")
    op.drop_index("uq_flow_versions_flow_id_active", table_name="flow_versions")
    op.drop_table("flow_versions")
    op.drop_index("ix_node_contract_versions_node_id", table_name="node_contract_versions")
    op.drop_table("node_contract_versions")
