"""Contract registry on Postgres. Driver failures become `RegistryUnavailableError` (FLOW-503-001).

Rows are never updated except their `state`, and never deleted (REQ-FLOW-017, REQ-FLOW-020).
"""

from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from typing import Any

from sqlalchemy import Select, func, select, tuple_, update
from sqlalchemy.exc import DBAPIError, IntegrityError, InterfaceError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.domains.flows.contracts import parse_version
from src.domains.flows.errors import (
    IdempotencyConflictError,
    RegistryUnavailableError,
    VersionNotNewerError,
    WrongStateError,
)
from src.domains.flows.models import (
    ContractState,
    Decision,
    DecisionKind,
    FlowFilter,
    FlowState,
    FlowVersion,
    NodeContractVersion,
    NodeFilter,
    NodeRef,
    Page,
    PageRequest,
)
from src.domains.flows.ports import Replay, TargetKind
from src.repositories.flows.mapping import flow_node_rows, flow_rows_to_model, node_row_to_model, to_snake
from src.repositories.flows.orm_models import (
    ContractDecisionRow,
    FlowVersionNodeRow,
    FlowVersionRow,
    NodeContractVersionRow,
)

_UNAVAILABLE = (OperationalError, InterfaceError, DBAPIError, OSError, TimeoutError)
_NODE_ORDER = (
    NodeContractVersionRow.node_id,
    NodeContractVersionRow.version_major.desc(),
    NodeContractVersionRow.version_minor.desc(),
    NodeContractVersionRow.version_patch.desc(),
    NodeContractVersionRow.id,
)
_FLOW_ORDER = (
    FlowVersionRow.flow_id,
    FlowVersionRow.version_major.desc(),
    FlowVersionRow.version_minor.desc(),
    FlowVersionRow.version_patch.desc(),
    FlowVersionRow.id,
)
_NEEDED_NODE_STATE = {
    DecisionKind.APPROVED: ContractState.DRAFT,
    DecisionKind.REJECTED: ContractState.DRAFT,
    DecisionKind.RETIRED: ContractState.APPROVED,
}


class PostgresContractRegistry:
    """Implements `ContractRegistry`. One session per operation, never shared between tasks."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession], retry_after_seconds: int) -> None:
        self._sessions = sessions
        self._retry_after = retry_after_seconds

    @asynccontextmanager
    async def _transaction(self) -> AsyncIterator[AsyncSession]:
        try:
            async with self._sessions() as session, session.begin():
                yield session
        except IntegrityError:
            raise  # a constraint, not an outage: the caller decides what it means
        except _UNAVAILABLE as exc:
            raise RegistryUnavailableError(self._retry_after) from exc

    # ---- reading helpers ------------------------------------------------------------------------------------------
    async def _nodes(self, session: AsyncSession, query: Select[NodeContractVersionRow]) -> list[NodeContractVersion]:
        rows = list((await session.scalars(query)).all())
        decisions = await self._decisions(session, ContractDecisionRow.node_contract_version_id, [r.id for r in rows])
        return [node_row_to_model(row, decisions.get(row.id, [])) for row in rows]

    async def _flows(self, session: AsyncSession, query: Select[FlowVersionRow]) -> list[FlowVersion]:
        rows = list((await session.scalars(query)).all())
        ids = [row.id for row in rows]
        nodes: dict[int, list[FlowVersionNodeRow]] = {}
        if ids:
            for node in await session.scalars(
                select(FlowVersionNodeRow).where(FlowVersionNodeRow.flow_version_id.in_(ids))
            ):
                nodes.setdefault(node.flow_version_id, []).append(node)
        decisions = await self._decisions(session, ContractDecisionRow.flow_version_id, ids)
        return [flow_rows_to_model(row, nodes.get(row.id, []), decisions.get(row.id, [])) for row in rows]

    @staticmethod
    async def _decisions(session: AsyncSession, column: Any, ids: list[int]) -> dict[int, list[ContractDecisionRow]]:  # noqa: ANN401
        if not ids:
            return {}
        found: dict[int, list[ContractDecisionRow]] = {}
        for row in await session.scalars(select(ContractDecisionRow).where(column.in_(ids))):
            target = row.node_contract_version_id or row.flow_version_id
            if target is not None:
                found.setdefault(target, []).append(row)
        return found

    # ---- nodes ----------------------------------------------------------------------------------------------------
    async def add_node_version(self, version: NodeContractVersion, idempotency_key: str, request_sha256: str) -> None:
        major, minor, patch = parse_version(version.version)
        determinism = version.determinism
        row = NodeContractVersionRow(
            node_id=version.node_id,
            kind=to_snake(version.kind.value),
            version=version.version,
            version_major=major,
            version_minor=minor,
            version_patch=patch,
            state=version.state.value,
            params=dict(version.params),
            model_name=version.model.name if version.model else None,
            model_weights_sha256=version.model.weights_sha256 if version.model else None,
            model_license=version.model.license if version.model else None,
            seed=determinism.seed if determinism else 0,
            device=determinism.device if determinism else "cpu",
            is_deterministic=determinism.deterministic if determinism else True,
            raster_dpi=determinism.raster_dpi if determinism else None,
            timeout_seconds=version.timeout_seconds,
            on_failure=version.on_failure.value,
            content_sha256=version.content_sha256,
            author=version.author,
            comment=version.comment,
            created_at=version.created_at,
            idempotency_key=idempotency_key,
            request_sha256=request_sha256,
        )
        try:
            async with self._transaction() as session:
                session.add(row)
        except IntegrityError as exc:
            await self._race(exc, await self.find_node_replay(version.author, idempotency_key), request_sha256)

    @staticmethod
    async def _race(exc: IntegrityError, replay: Replay | None, request_sha256: str) -> None:
        """A unique violation: a concurrent replay with the same key, or a version that already exists."""
        # Either constraint may fire first in a race, so the stored key decides: a replay of this very request is
        # answered as stored, the key with another body is a conflict, and no key means the version already exists.
        if replay is None:
            raise VersionNotNewerError() from exc
        if replay.request_sha256 != request_sha256:
            raise IdempotencyConflictError() from exc

    async def get_node_version(self, node_id: str, version: str) -> NodeContractVersion | None:
        query = select(NodeContractVersionRow).where(
            NodeContractVersionRow.node_id == node_id, NodeContractVersionRow.version == version
        )
        async with self._transaction() as session:
            found = await self._nodes(session, query)
        return found[0] if found else None

    async def get_node_versions(self, refs: Sequence[NodeRef]) -> dict[str, NodeContractVersion]:
        if not refs:
            return {}
        pairs = [(ref.node_id, ref.version) for ref in refs]
        query = select(NodeContractVersionRow).where(
            tuple_(NodeContractVersionRow.node_id, NodeContractVersionRow.version).in_(pairs)
        )
        async with self._transaction() as session:
            return {node.node_id: node for node in await self._nodes(session, query)}

    async def latest_node_version(self, node_id: str) -> NodeContractVersion | None:
        query = select(NodeContractVersionRow).where(NodeContractVersionRow.node_id == node_id)
        async with self._transaction() as session:
            found = await self._nodes(session, query.order_by(*_NODE_ORDER).limit(1))
        return found[0] if found else None

    async def list_node_versions(self, filter: NodeFilter, page: PageRequest) -> Page[NodeContractVersion]:
        conditions = []
        if filter.node is not None:
            conditions.append(NodeContractVersionRow.node_id == filter.node)
        if filter.kind is not None:
            conditions.append(NodeContractVersionRow.kind == to_snake(filter.kind.value))
        if filter.state is not None:
            conditions.append(NodeContractVersionRow.state == filter.state.value)
        query = select(NodeContractVersionRow).where(*conditions)
        async with self._transaction() as session:
            total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
            items = await self._nodes(
                session, query.order_by(*_NODE_ORDER).limit(page.size).offset((page.page - 1) * page.size)
            )
        return Page(items=tuple(items), page=page.page, size=page.size, total=total)

    async def decide_node_version(
        self,
        node_id: str,
        version: str,
        decision: Decision,
        new_state: ContractState,
        idempotency_key: str,
        request_sha256: str,
    ) -> None:
        async with self._transaction() as session:
            row = await session.scalar(
                select(NodeContractVersionRow)
                .where(NodeContractVersionRow.node_id == node_id, NodeContractVersionRow.version == version)
                .with_for_update()
            )
            if row is None or row.state != _NEEDED_NODE_STATE[decision.decision].value:
                raise WrongStateError()  # a concurrent decision got there first
            session.add(_decision_row(decision, idempotency_key, request_sha256, node_version_id=row.id))
            await session.execute(
                update(NodeContractVersionRow).where(NodeContractVersionRow.id == row.id).values(state=new_state.value)
            )

    async def find_node_replay(self, author: str, idempotency_key: str) -> Replay | None:
        query = select(NodeContractVersionRow).where(
            NodeContractVersionRow.author == author, NodeContractVersionRow.idempotency_key == idempotency_key
        )
        async with self._transaction() as session:
            row = await session.scalar(query)
            if row is None or row.request_sha256 is None:
                return None
            node = (await self._nodes(session, query))[0]
        return Replay(row.request_sha256, node)

    # ---- flows ----------------------------------------------------------------------------------------------------
    async def add_flow_version(self, version: FlowVersion, idempotency_key: str, request_sha256: str) -> None:
        major, minor, patch = parse_version(version.version)
        row = FlowVersionRow(
            flow_id=version.flow_id,
            version=version.version,
            version_major=major,
            version_minor=minor,
            version_patch=patch,
            state=version.state.value,
            content_sha256=version.content_sha256,
            author=version.author,
            comment=version.comment,
            created_at=version.created_at,
            idempotency_key=idempotency_key,
            request_sha256=request_sha256,
        )
        try:
            async with self._transaction() as session:
                session.add(row)
                await session.flush()
                for node in flow_node_rows(version):
                    node.flow_version_id = row.id
                    session.add(node)
        except IntegrityError as exc:
            await self._race(exc, await self.find_flow_replay(version.author, idempotency_key), request_sha256)

    async def get_flow_version(self, flow_id: str, version: str) -> FlowVersion | None:
        query = select(FlowVersionRow).where(FlowVersionRow.flow_id == flow_id, FlowVersionRow.version == version)
        async with self._transaction() as session:
            found = await self._flows(session, query)
        return found[0] if found else None

    async def latest_flow_version(self, flow_id: str) -> FlowVersion | None:
        query = select(FlowVersionRow).where(FlowVersionRow.flow_id == flow_id).order_by(*_FLOW_ORDER).limit(1)
        async with self._transaction() as session:
            found = await self._flows(session, query)
        return found[0] if found else None

    async def list_flow_versions(self, filter: FlowFilter, page: PageRequest) -> Page[FlowVersion]:
        conditions = []
        if filter.flow is not None:
            conditions.append(FlowVersionRow.flow_id == filter.flow)
        if filter.state is not None:
            conditions.append(FlowVersionRow.state == filter.state.value)
        query = select(FlowVersionRow).where(*conditions)
        async with self._transaction() as session:
            total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
            items = await self._flows(
                session, query.order_by(*_FLOW_ORDER).limit(page.size).offset((page.page - 1) * page.size)
            )
        return Page(items=tuple(items), page=page.page, size=page.size, total=total)

    async def active_flow(self, flow_id: str) -> FlowVersion | None:
        query = select(FlowVersionRow).where(
            FlowVersionRow.flow_id == flow_id, FlowVersionRow.state == FlowState.ACTIVE.value
        )
        async with self._transaction() as session:
            found = await self._flows(session, query)
        return found[0] if found else None

    async def find_flow_replay(self, author: str, idempotency_key: str) -> Replay | None:
        query = select(FlowVersionRow).where(
            FlowVersionRow.author == author, FlowVersionRow.idempotency_key == idempotency_key
        )
        async with self._transaction() as session:
            row = await session.scalar(query)
            if row is None or row.request_sha256 is None:
                return None
            flow = (await self._flows(session, query))[0]
        return Replay(row.request_sha256, flow)

    async def decide_flow_version(  # noqa: PLR0913  # the decision, its target and its idempotency facts
        self,
        flow_id: str,
        version: str,
        decision: Decision,
        new_state: FlowState,
        supersede: str | None,
        idempotency_key: str,
        request_sha256: str,
    ) -> None:
        async with self._transaction() as session:
            row = await session.scalar(
                select(FlowVersionRow)
                .where(FlowVersionRow.flow_id == flow_id, FlowVersionRow.version == version)
                .with_for_update()
            )
            if row is None or row.state != FlowState.DRAFT.value:
                raise WrongStateError()
            if supersede is not None:  # before the activation: one active version per flow (partial unique index)
                await session.execute(
                    update(FlowVersionRow)
                    .where(FlowVersionRow.flow_id == flow_id, FlowVersionRow.state == FlowState.ACTIVE.value)
                    .values(state=FlowState.SUPERSEDED.value)
                )
            session.add(_decision_row(decision, idempotency_key, request_sha256, flow_version_id=row.id))
            await session.execute(
                update(FlowVersionRow).where(FlowVersionRow.id == row.id).values(state=new_state.value)
            )

    async def find_decision_replay(
        self, target_kind: TargetKind, target: tuple[str, str], decider: str, idempotency_key: str
    ) -> Replay | None:
        decision = select(ContractDecisionRow).where(
            ContractDecisionRow.decided_by == decider, ContractDecisionRow.idempotency_key == idempotency_key
        )
        async with self._transaction() as session:
            row = await session.scalar(decision)
            if row is None or row.request_sha256 is None:
                return None
            resource: NodeContractVersion | FlowVersion
            if row.node_contract_version_id is not None:
                node_query = select(NodeContractVersionRow).where(
                    NodeContractVersionRow.id == row.node_contract_version_id
                )
                resource = (await self._nodes(session, node_query))[0]
                same_target = target_kind == TargetKind.NODE and (resource.node_id, resource.version) == target
            else:
                flow_query = select(FlowVersionRow).where(FlowVersionRow.id == row.flow_version_id)
                resource = (await self._flows(session, flow_query))[0]
                same_target = target_kind == TargetKind.FLOW and (resource.flow_id, resource.version) == target
        # The same key used for another target is never the same request: an empty hash makes it a conflict.
        return Replay(row.request_sha256 if same_target else "", resource)

    async def active_flows_referencing(self, node_id: str, version: str) -> bool:
        query = (
            select(func.count())
            .select_from(FlowVersionNodeRow)
            .join(FlowVersionRow, FlowVersionRow.id == FlowVersionNodeRow.flow_version_id)
            .where(
                FlowVersionRow.state == FlowState.ACTIVE.value,
                FlowVersionNodeRow.node_id == node_id,
                FlowVersionNodeRow.node_version == version,
            )
        )
        async with self._transaction() as session:
            return bool(await session.scalar(query))


def _decision_row(
    decision: Decision,
    idempotency_key: str,
    request_sha256: str,
    *,
    node_version_id: int | None = None,
    flow_version_id: int | None = None,
) -> ContractDecisionRow:
    return ContractDecisionRow(
        node_contract_version_id=node_version_id,
        flow_version_id=flow_version_id,
        decision=decision.decision.value,
        decided_by=decision.decided_by,
        comment=decision.comment,
        decided_at=decision.decided_at,
        idempotency_key=idempotency_key,
        request_sha256=request_sha256,
    )
