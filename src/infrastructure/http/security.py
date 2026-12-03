"""Security dependency: requires a valid Bearer token and the scopes each operation declares."""

from typing import Annotated, Any

import jwt
from fastapi import Depends, Request, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer, SecurityScopes

from src.core.errors import ForbiddenError, UnauthorizedError
from src.core.security import Principal
from src.infrastructure.http.errors import error_prefix
from src.infrastructure.security.principal import decode_principal, decode_subject

# Named and described like the security scheme of the contract (`bearerAuth`), so the published OpenAPI matches it.
_bearer = HTTPBearer(
    scheme_name="bearerAuth",
    bearerFormat="JWT",
    description="Token de Keycloak. Lo valida KrakenD; el BFF valida el scope; el servicio solo lee el `sub`.",
    auto_error=False,
)


async def require_scopes(
    request: Request,
    security_scopes: SecurityScopes,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> Principal:
    prefix = error_prefix(request)  # the prefix of the domain that is handling this request
    if credentials is None:
        raise UnauthorizedError(code=f"{prefix}-401-001", title="Missing token")
    try:
        principal = decode_principal(credentials.credentials)
    except jwt.InvalidTokenError as exc:
        raise UnauthorizedError(code=f"{prefix}-401-002", title="Invalid or expired token") from exc

    if set(security_scopes.scopes) - principal.scopes:
        raise ForbiddenError(code=f"{prefix}-403-001", title="Insufficient permissions")

    request.state.subject = principal.subject  # read by the access log middleware
    return principal


def scopes(*required: str) -> Any:  # noqa: ANN401  # fastapi.Security returns an untyped params object
    """Shortcut to declare a route's security: `dependencies=[scopes("x.y:read")]`."""
    return Security(require_scopes, scopes=list(required))


def _subject_of(request: Request, token: str | None) -> str:
    code = f"{error_prefix(request)}-401-001"
    if not token:
        raise UnauthorizedError(code=code, title="Missing or unreadable token")
    try:
        subject = decode_subject(token)
    except jwt.InvalidTokenError as exc:
        raise UnauthorizedError(code=code, title="Missing or unreadable token") from exc
    request.state.subject = subject  # read by the access log middleware
    return subject


def subject_from_header(request: Request) -> str:
    """The caller identity read straight from the `Authorization` header.

    For a route that must authenticate before it reads the body (REQ-DOC-032): FastAPI resolves the dependency below
    only after parsing the body, so a body that cannot be parsed would be answered 400 before the 401.
    """
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    return _subject_of(request, token.strip() if scheme.lower() == "bearer" else None)


async def require_subject(
    request: Request,
    security_scopes: SecurityScopes,  # noqa: ARG001  # only declares the scope in OpenAPI; the BFF validates it
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> str:
    """The caller identity (`sub`). It never checks scopes and never answers 403: the BFF does that."""
    return _subject_of(request, credentials.credentials if credentials else None)


def identity(*documented_scopes: str) -> Any:  # noqa: ANN401  # fastapi.Security returns an untyped params object
    """Shortcut for a route that needs the caller identity: `subject: Annotated[str, identity("x.y:write")]`."""
    return Security(require_subject, scopes=list(documented_scopes))
