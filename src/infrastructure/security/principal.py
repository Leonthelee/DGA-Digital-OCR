"""Extraction of the Principal from the token claims.

KrakenD has already validated signature, issuer, audience and route scopes: the signature is NOT verified here,
only the validity (`exp`). The service must be reachable only through the gateway.
"""

from typing import Any

import jwt

from src.core.security import Principal


def decode_principal(token: str) -> Principal:
    """Raises `jwt.InvalidTokenError` if the token is malformed or expired."""
    claims: dict[str, Any] = jwt.decode(token, options={"verify_signature": False, "verify_exp": True})

    raw_scopes = claims.get("scope", claims.get("scopes", ()))
    scopes = frozenset(raw_scopes.split() if isinstance(raw_scopes, str) else raw_scopes)

    subject = claims.get("sub")
    if not subject:
        raise jwt.InvalidTokenError("sub missing")

    return Principal(
        subject=str(subject),
        party_id=claims.get("partyId"),
        rut=claims.get("rut"),
        roles=tuple(claims.get("dgaRoles", ())),
        region=claims.get("dgaRegion"),
        scopes=scopes,
    )


def decode_subject(token: str) -> str:
    """The `sub` claim of the token, read without checking signature or expiry.

    The gateway already validated the token. Raises `jwt.InvalidTokenError` if it is unreadable or has no `sub`.
    """
    claims: dict[str, Any] = jwt.decode(token, options={"verify_signature": False, "verify_exp": False})
    subject = claims.get("sub")
    if not subject:
        raise jwt.InvalidTokenError("sub missing")
    return str(subject)
