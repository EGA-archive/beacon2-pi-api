
import hashlib
import json
from copy import deepcopy
from typing import Any


def canonical_json(record: dict) -> bytes:
    """
    Produce deterministic JSON bytes.

    The same record must always produce the same bytes.
    """
    return json.dumps(
        record,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def calculate_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def calculate_record_hash(record: dict) -> str:
    """
    Calculate the audit record hash.

    The record_hash field itself is excluded from the calculation
    by replacing its value with None.
    """
    record_copy = deepcopy(record)

    integrity = record_copy.setdefault("integrity", {})

    integrity["record_hash"] = None

    return calculate_sha256(canonical_json(record_copy))


def verify_record_hash(record: dict) -> bool:
    """
    Recalculate the record hash and compare it with the stored hash.
    """
    integrity = record.get("integrity", {})

    expected_hash = integrity.get("record_hash")

    if not expected_hash:
        return False

    actual_hash = calculate_record_hash(record)

    return actual_hash == expected_hash
