"""Canonical JSON and its SHA-256: the one way every content and result hash of the domain is computed."""

import hashlib
import json

from src.domains.flows.models import JsonValue


def canonical_json(value: JsonValue) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def result_sha256(payload: JsonValue) -> str:
    return sha256_hex(canonical_json(payload))
