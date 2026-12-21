
import hashlib
import unittest
from copy import deepcopy

from beacon.auditing.integrity import (
    canonical_json,
    calculate_sha256,
    calculate_record_hash,
    verify_record_hash,
)


class CanonicalJsonTests(unittest.TestCase):

    def test_canonical_json_returns_bytes(self):
        event = {
            "audit_id": "event-001",
            "event_type": "api.request",
        }

        result = canonical_json(event)

        self.assertIsInstance(result, bytes)

    def test_canonical_json_is_deterministic(self):
        event_a = {
            "audit_id": "event-001",
            "event_type": "api.request",
        }

        event_b = {
            "event_type": "api.request",
            "audit_id": "event-001",
        }

        self.assertEqual(
            canonical_json(event_a),
            canonical_json(event_b),
        )

    def test_canonical_json_preserves_different_values(self):
        event_a = {
            "audit_id": "event-001",
            "status": "success",
        }

        event_b = {
            "audit_id": "event-001",
            "status": "failure",
        }

        self.assertNotEqual(
            canonical_json(event_a),
            canonical_json(event_b),
        )

    def test_canonical_json_handles_nested_data(self):
        event = {
            "audit_id": "event-001",
            "details": {
                "method": "GET",
                "resource": "/beacon",
            },
        }

        result = canonical_json(event)

        self.assertIsInstance(result, bytes)
        self.assertIn(b'"method"', result)
        self.assertIn(b'"resource"', result)


class Sha256Tests(unittest.TestCase):

    def test_sha256_matches_standard_implementation(self):
        data = b"test audit record"

        expected = hashlib.sha256(data).hexdigest()

        result = calculate_sha256(data)

        self.assertEqual(result, expected)

    def test_sha256_is_deterministic(self):
        data = b"same audit record"

        self.assertEqual(
            calculate_sha256(data),
            calculate_sha256(data),
        )

    def test_different_content_produces_different_hash(self):
        hash_a = calculate_sha256(b"audit record A")
        hash_b = calculate_sha256(b"audit record B")

        self.assertNotEqual(hash_a, hash_b)

    def test_empty_content_has_valid_sha256(self):
        expected = hashlib.sha256(b"").hexdigest()

        self.assertEqual(
            calculate_sha256(b""),
            expected,
        )


class RecordHashTests(unittest.TestCase):

    def make_event(self):
        return {
            "audit_id": "event-001",
            "event_type": "api.request",
            "timestamp": "2026-01-01T10:00:00Z",
            "integrity": {
                "previous_record_hash": None,
                "record_hash": None,
            },
        }

    def test_calculate_record_hash_returns_hash(self):
        event = self.make_event()

        result = calculate_record_hash(event)

        self.assertIsInstance(result, str)
        self.assertTrue(result.startswith("sha256:"))
        self.assertEqual(len(result.removeprefix("sha256:")), 64)

    def test_record_hash_is_deterministic(self):
        event = self.make_event()

        hash_a = calculate_record_hash(event)
        hash_b = calculate_record_hash(event)

        self.assertEqual(hash_a, hash_b)

    def test_record_hash_changes_when_event_changes(self):
        event_a = self.make_event()
        event_b = deepcopy(event_a)

        event_b["event_type"] = "file.modified"

        hash_a = calculate_record_hash(event_a)
        hash_b = calculate_record_hash(event_b)

        self.assertNotEqual(hash_a, hash_b)

    def test_record_hash_changes_when_previous_hash_changes(self):
        event_a = self.make_event()
        event_b = deepcopy(event_a)

        event_b["integrity"]["previous_record_hash"] = "previous-hash"

        hash_a = calculate_record_hash(event_a)
        hash_b = calculate_record_hash(event_b)

        self.assertNotEqual(hash_a, hash_b)

    def test_record_hash_ignores_existing_record_hash(self):
        event = self.make_event()

        hash_before = calculate_record_hash(event)

        event["integrity"]["record_hash"] = "old-hash"

        hash_after = calculate_record_hash(event)

        self.assertEqual(hash_before, hash_after)


class RecordVerificationTests(unittest.TestCase):

    def make_valid_event(self):
        event = {
            "audit_id": "event-001",
            "event_type": "api.request",
            "timestamp": "2026-01-01T10:00:00Z",
            "integrity": {
                "previous_record_hash": None,
                "record_hash": None,
            },
        }

        event["integrity"]["record_hash"] = (
            calculate_record_hash(event)
        )

        return event

    def test_valid_record_passes_verification(self):
        event = self.make_valid_event()

        self.assertTrue(
            verify_record_hash(event)
        )

    def test_modified_event_fails_verification(self):
        event = self.make_valid_event()

        event["event_type"] = "file.deleted"

        self.assertFalse(
            verify_record_hash(event)
        )

    def test_modified_previous_hash_fails_verification(self):
        event = self.make_valid_event()

        event["integrity"]["previous_record_hash"] = (
            "tampered-previous-hash"
        )

        self.assertFalse(
            verify_record_hash(event)
        )

    def test_modified_record_hash_fails_verification(self):
        event = self.make_valid_event()

        event["integrity"]["record_hash"] = (
            "tampered-record-hash"
        )

        self.assertFalse(
            verify_record_hash(event)
        )

    def test_missing_record_hash_fails_verification(self):
        event = self.make_valid_event()

        event["integrity"]["record_hash"] = None

        self.assertFalse(
            verify_record_hash(event)
        )

    def test_missing_integrity_fails_verification(self):
        event = self.make_valid_event()

        del event["integrity"]

        self.assertFalse(
            verify_record_hash(event)
        )

    def test_empty_event_fails_verification(self):
        self.assertFalse(
            verify_record_hash({})
        )


if __name__ == "__main__":
    unittest.main()
