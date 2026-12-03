"""Principal: the authenticated actor. Pure dataclass; it is built in infrastructure/security."""

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class Principal:
    subject: str
    party_id: str | None = None
    rut: str | None = None
    roles: tuple[str, ...] = ()
    region: str | None = None
    scopes: frozenset[str] = field(default_factory=frozenset)
