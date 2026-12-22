import hashlib
import json


def normalize_query(value):
    # Recursively convert a query value into a structure that preserves its
    # shape and data types without retaining the original literal values.

    if isinstance(value, dict):
        # Sort dictionary entries by key to make the normalized result
        # independent of the original insertion order.
        return {
            key: normalize_query(item)
            for key, item in sorted(value.items())
        }

    if isinstance(value, list):
        # Preserve list order while normalizing each element recursively.
        return [
            normalize_query(item)
            for item in value
        ]

    if value is None:
        # Represent null explicitly so it remains distinguishable from the
        # type-name strings returned for other values.
        return "null"

    # Replace scalar values with their Python type name. This keeps broad
    # structural and type information while omitting the actual value.
    return type(value).__name__


def query_fingerprint(command):
    # Normalize the command before serialization so equivalent command
    # structures produce a stable representation.
    normalized = normalize_query(command)

    # Serialize deterministically: sorted keys and compact separators avoid
    # differences caused only by dictionary ordering or whitespace.
    serialized = json.dumps(
        normalized,
        sort_keys=True,
        separators=(",", ":")
    )

    # Return a SHA-256 digest with an algorithm prefix. The fingerprint can
    # be used to correlate query shapes without storing the raw command.
    return "sha256:" + hashlib.sha256(
        serialized.encode("utf-8")
    ).hexdigest()
