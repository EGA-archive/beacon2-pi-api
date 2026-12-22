
import hashlib
import json
from copy import deepcopy


def canonical_json(record: dict) -> bytes:
    """
    Produce deterministic JSON bytes.
    """
    return json.dumps(
        record,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def calculate_sha256(data: bytes) -> str:
    """
    Return the raw hexadecimal SHA-256 digest.
    Used for archive byte verification.
    """
    return hashlib.sha256(data).hexdigest()


def calculate_record_hash(record: dict) -> str:
    """
    Calculate the audit record hash.

    Excludes:
      - record_hash
      - persistence_status

    This matches AuditContext.calculate_record_hash().
    """
    record_copy = deepcopy(record)

    integrity = record_copy.setdefault("integrity", {})

    integrity.pop("record_hash", None)
    integrity.pop("persistence_status", None)

    digest = calculate_sha256(canonical_json(record_copy))

    return f"sha256:{digest}"


def verify_record_hash(record: dict) -> bool:
    """
    Verify the stored audit record hash.
    """
    integrity = record.get("integrity", {})

    expected_hash = integrity.get("record_hash")

    if not expected_hash:
        return False

    actual_hash = calculate_record_hash(record)

    return actual_hash == expected_hash
