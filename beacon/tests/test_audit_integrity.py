import hashlib
import unittest
from copy import deepcopy

# Import the actual audit integrity functions being tested.
from beacon.auditing.integrity import (
    canonical_json,
    calculate_sha256,
    calculate_record_hash,
    verify_record_hash,
)


class CanonicalJsonTests(unittest.TestCase):
    """
    Tests for canonical JSON serialization.

    These tests verify that audit events are consistently converted
    into bytes before their contents are hashed.

    Consistent serialization is essential because the same event
    must always produce the same byte representation, regardless
    of the order of its dictionary keys.
    """

    def test_canonical_json_returns_bytes(self):
        """
        Checks that converting an audit event into canonical JSON
        produces a bytes object rather than a regular string.

        This ensures that the serialized event can be passed
        directly to the hashing functions.
        """
        event = {
            "audit_id": "event-001",
            "event_type": "api.request",
        }

        result = canonical_json(event)

        self.assertIsInstance(result, bytes)

    def test_canonical_json_is_deterministic(self):
        """
        Checks that canonical JSON serialization produces identical
        bytes when the same event contains its dictionary keys
        in a different order.

        This is important because dictionary key order must not
        affect the resulting audit record hash.
        """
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
        """
        Checks that changing an event value produces different
        canonical JSON output.

        This ensures that changes to the event contents are
        reflected in the serialized representation.
        """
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
        """
        Checks that canonical JSON serialization correctly handles
        nested dictionaries and preserves their contents.

        This is important because audit events can contain
        structured information within nested objects.
        """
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
    """
    Tests for the SHA256 hashing function.

    These tests verify that event data is hashed correctly,
    consistently and deterministically.

    SHA256 is used to calculate a fixed-length digest from
    the serialized contents of an audit event.
    """

    def test_sha256_matches_standard_implementation(self):
        """
        Compares the project's SHA256 implementation against
        Python's standard hashlib implementation.

        This verifies that calculate_sha256 produces the expected
        SHA256 hexadecimal digest for the supplied data.
        """
        data = b"test audit record"

        expected = hashlib.sha256(data).hexdigest()

        result = calculate_sha256(data)

        self.assertEqual(result, expected)

    def test_sha256_is_deterministic(self):
        """
        Checks that hashing identical input data multiple times
        always produces the same SHA256 result.

        Deterministic hashing is essential for audit verification.
        """
        data = b"same audit record"

        self.assertEqual(
            calculate_sha256(data),
            calculate_sha256(data),
        )

    def test_different_content_produces_different_hash(self):
        """
        Checks that different input contents produce different
        SHA256 digests for the supplied test records.

        This verifies that changes to the input data are reflected
        in the resulting hash.
        """
        hash_a = calculate_sha256(b"audit record A")
        hash_b = calculate_sha256(b"audit record B")

        self.assertNotEqual(hash_a, hash_b)

    def test_empty_content_has_valid_sha256(self):
        """
        Checks that the SHA256 function correctly handles empty
        input data and returns the standard SHA256 digest.

        This also verifies that empty input does not cause
        an unexpected exception.
        """
        expected = hashlib.sha256(b"").hexdigest()

        self.assertEqual(
            calculate_sha256(b""),
            expected,
        )


class RecordHashTests(unittest.TestCase):
    """
    Tests for calculating individual audit record hashes.

    These tests verify that each audit record receives a consistent
    hash that incorporates its event contents and previous chain hash.

    They also check that the record_hash field itself does not
    influence the calculation of its own hash.
    """

    def make_event(self):
        """
        Creates a representative audit event for hash calculation.

        The integrity section contains the previous record hash
        and the current record hash, both initially set to None.
        """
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
        """
        Checks that calculating an audit record hash returns
        a string using the expected SHA256 prefix.

        The hexadecimal SHA256 digest must contain 64 characters.
        """
        event = self.make_event()

        result = calculate_record_hash(event)

        self.assertIsInstance(result, str)
        self.assertTrue(result.startswith("sha256:"))
        self.assertEqual(len(result.removeprefix("sha256:")), 64)

    def test_record_hash_is_deterministic(self):
        """
        Checks that calculating the hash of an unchanged audit event
        multiple times produces exactly the same result.
        """
        event = self.make_event()

        hash_a = calculate_record_hash(event)
        hash_b = calculate_record_hash(event)

        self.assertEqual(hash_a, hash_b)

    def test_record_hash_changes_when_event_changes(self):
        """
        Checks that modifying an event field changes its record hash.

        This ensures that changes to the original audit event
        can be detected through hash verification.
        """
        event_a = self.make_event()
        event_b = deepcopy(event_a)

        event_b["event_type"] = "file.modified"

        hash_a = calculate_record_hash(event_a)
        hash_b = calculate_record_hash(event_b)

        self.assertNotEqual(hash_a, hash_b)

    def test_record_hash_changes_when_previous_hash_changes(self):
        """
        Checks that changing the previous record hash changes
        the current record hash.

        This verifies that the hash calculation incorporates
        the link to the previous record in the audit chain.
        """
        event_a = self.make_event()
        event_b = deepcopy(event_a)

        event_b["integrity"]["previous_record_hash"] = "previous-hash"

        hash_a = calculate_record_hash(event_a)
        hash_b = calculate_record_hash(event_b)

        self.assertNotEqual(hash_a, hash_b)

    def test_record_hash_ignores_existing_record_hash(self):
        """
        Checks that an existing record_hash value does not influence
        the calculation of the current record hash.

        This is necessary because the hash must be calculated from
        the event contents without including its own resulting hash.

        Otherwise, calculating the hash would depend on the previous
        value stored in the record_hash field.
        """
        event = self.make_event()

        hash_before = calculate_record_hash(event)

        event["integrity"]["record_hash"] = "old-hash"

        hash_after = calculate_record_hash(event)

        self.assertEqual(hash_before, hash_after)


class RecordVerificationTests(unittest.TestCase):
    """
    Tests for audit record integrity verification.

    These tests verify that valid records pass hash verification
    and that modifications to protected record contents are detected.

    They also check that incomplete or malformed audit records
    are not accepted as valid.
    """

    def make_valid_event(self):
        """
        Creates a valid audit event and calculates its record hash.

        The calculated hash is stored in the integrity section,
        allowing the resulting event to be used in verification tests.
        """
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
        """
        Checks that an audit record with an unchanged event
        and correctly calculated record hash passes verification.
        """
        event = self.make_valid_event()

        self.assertTrue(
            verify_record_hash(event)
        )

    def test_modified_event_fails_verification(self):
        """
        Checks that modifying the event contents after calculating
        its record hash causes verification to fail.

        This simulates an attempt to alter an existing audit record.
        """
        event = self.make_valid_event()

        event["event_type"] = "file.deleted"

        self.assertFalse(
            verify_record_hash(event)
        )

    def test_modified_previous_hash_fails_verification(self):
        """
        Checks that modifying the previous record hash causes
        verification of the current record to fail.

        This helps detect tampering with the links between
        consecutive records in the audit chain.
        """
        event = self.make_valid_event()

        event["integrity"]["previous_record_hash"] = (
            "tampered-previous-hash"
        )

        self.assertFalse(
            verify_record_hash(event)
        )

    def test_modified_record_hash_fails_verification(self):
        """
        Checks that replacing the stored record hash with an
        incorrect value causes integrity verification to fail.

        This simulates direct modification of the stored hash.
        """
        event = self.make_valid_event()

        event["integrity"]["record_hash"] = (
            "tampered-record-hash"
        )

        self.assertFalse(
            verify_record_hash(event)
        )

    def test_missing_record_hash_fails_verification(self):
        """
        Checks that an audit record without a stored record hash
        cannot pass integrity verification.
        """
        event = self.make_valid_event()

        event["integrity"]["record_hash"] = None

        self.assertFalse(
            verify_record_hash(event)
        )

    def test_missing_integrity_fails_verification(self):
        """
        Checks that an audit record without its integrity section
        is rejected during verification.

        The integrity section is required to validate the record hash
        and its relationship with the previous record.
        """
        event = self.make_valid_event()

        del event["integrity"]

        self.assertFalse(
            verify_record_hash(event)
        )

    def test_empty_event_fails_verification(self):
        """
        Checks that an empty dictionary is not accepted
        as a valid audit record.
        """
        self.assertFalse(
            verify_record_hash({})
        )


if __name__ == "__main__":
    # Execute all unit tests when this file is run directly.
    unittest.main()