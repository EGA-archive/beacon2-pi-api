import asyncio
import unittest
from unittest.mock import patch
from copy import deepcopy

from botocore.exceptions import ClientError

# Import the audit consumer module.
# Replace this path if your project uses a different module structure.
import beacon.auditing.consumer as consumer


class FakeCollection:
    """
    Simulates a MongoDB collection for unit testing.

    Stores documents in memory and implements the basic MongoDB
    operations required by the audit consumer tests.
    """

    def __init__(self, documents=None):
        # Create an independent copy of the initial documents.
        self.documents = deepcopy(documents or [])

    def find_one(self, query, sort=None):
        """
        Simulates MongoDB find_one().

        Supports searching by audit_id or chain sequence,
        with optional sorting.
        """
        matches = []

        for document in self.documents:
            if "audit_id" in query:
                if document.get("audit_id") == query["audit_id"]:
                    matches.append(document)

            elif "_chain_sequence" in query:
                if "_chain_sequence" in document:
                    matches.append(document)

        # Apply the requested sorting, if provided.
        if sort:
            field, direction = sort[0]
            matches.sort(
                key=lambda doc: doc.get(field, 0),
                reverse=direction == -1,
            )

        # Return a copy of the first matching document.
        return deepcopy(matches[0]) if matches else None

    def insert_one(self, document):
        """Simulates inserting a document into MongoDB."""
        self.documents.append(deepcopy(document))

    def update_one(self, query, update):
        """
        Simulates updating the first document matching the query.

        Applies the fields specified in the MongoDB $set operator.
        """
        for document in self.documents:
            if all(
                document.get(key) == value
                for key, value in query.items()
            ):
                document.update(update.get("$set", {}))
                return


def make_event(audit_id="event-001"):
    """
    Creates a representative audit event for testing.

    An optional audit_id allows tests to generate distinct events.
    """
    return {
        "audit_id": audit_id,
        "event_type": "api.request",
        "timestamp": "2026-01-01T10:00:00Z",
        "integrity": {
            "record_hash": "valid-hash",
        },
    }


class AuditConsumerTests(unittest.TestCase):
    """
    Unit tests for audit event extraction, hash validation
    and chained record preparation.
    """

    def setUp(self):
        # Create an isolated fake MongoDB collection for each test.
        self.collection = FakeCollection()

    def configure_hashing(self):
        """
        Replaces the real hash calculation and verification functions
        with predictable test implementations.

        This isolates the consumer tests from the actual hashing
        implementation, which is tested separately.
        """
        self.hash_patcher = patch.object(
            consumer,
            "calculate_record_hash",
            return_value="valid-hash",
        )
        self.verify_patcher = patch.object(
            consumer,
            "verify_record_hash",
            side_effect=lambda event: (
                event.get("integrity", {}).get("record_hash")
                == "valid-hash"
            ),
        )

        self.hash_patcher.start()
        self.verify_patcher.start()

        # Ensure the original functions are restored after each test.
        self.addCleanup(self.hash_patcher.stop)
        self.addCleanup(self.verify_patcher.stop)

    def test_extract_audit_event_removes_internal_fields(self):
        """Checks that MongoDB and internal chain fields are excluded."""
        document = {
            "audit_id": "event-001",
            "event_type": "api.request",
            "_id": "mongo-id",
            "_chain_sequence": 1,
            "_chain_status": "prepared",
            "archive_status": "pending",
        }

        result = consumer.extract_audit_event(document)

        self.assertEqual(
            result,
            {
                "audit_id": "event-001",
                "event_type": "api.request",
            },
        )

    def test_diagnose_api_hash_accepts_valid_hash(self):
        """Checks that a valid API audit record hash is accepted."""
        self.configure_hashing()

        result = consumer.diagnose_api_hash(make_event())

        self.assertTrue(result)

    def test_diagnose_api_hash_rejects_missing_hash(self):
        """Checks that an API event without a record hash is rejected."""
        self.configure_hashing()

        event = make_event()
        event["integrity"].pop("record_hash")

        with self.assertRaisesRegex(
            ValueError,
            "Missing API record hash",
        ):
            consumer.diagnose_api_hash(event)

    def test_diagnose_api_hash_rejects_invalid_hash(self):
        """Checks that an API event with a tampered hash is rejected."""
        self.configure_hashing()

        event = make_event()
        event["integrity"]["record_hash"] = "tampered-hash"

        with self.assertRaisesRegex(
            ValueError,
            "Invalid API audit record hash",
        ):
            consumer.diagnose_api_hash(event)


    def test_prepare_first_record(self):
        """
        Checks that the first audit record starts the chain
        with sequence 1 and no previous record hash.
        """
        self.configure_hashing()

        event = make_event()

        chained_event, sequence = (
            consumer.prepare_chained_record(
                event,
                self.collection,
            )
        )

        self.assertEqual(sequence, 1)
        self.assertIsNone(
            chained_event["integrity"]["previous_record_hash"]
        )

        self.assertEqual(len(self.collection.documents), 1)

        stored = self.collection.documents[0]

        # Verify the initial chain and archive statuses.
        self.assertEqual(stored["_chain_sequence"], 1)
        self.assertEqual(stored["_chain_status"], "prepared")
        self.assertEqual(stored["archive_status"], "pending")

    def test_prepare_next_record_uses_previous_hash(self):
        """
        Checks that a new audit record references the hash
        of the previous record in the chain.
        """
        self.configure_hashing()

        previous = make_event("event-previous")
        previous["_chain_sequence"] = 1

        self.collection.documents.append(previous)

        event = make_event("event-next")

        chained_event, sequence = (
            consumer.prepare_chained_record(
                event,
                self.collection,
            )
        )

        self.assertEqual(sequence, 2)
        self.assertEqual(
            chained_event["integrity"]["previous_record_hash"],
            "valid-hash",
        )

    def test_redelivery_reuses_existing_record(self):
        """
        Checks that redelivering an event reuses its existing
        chained MongoDB record instead of inserting a duplicate.
        """
        self.configure_hashing()

        existing = make_event()
        existing["_chain_sequence"] = 4
        existing["_chain_status"] = "prepared"

        self.collection.documents.append(existing)

        chained_event, sequence = (
            consumer.prepare_chained_record(
                make_event(),
                self.collection,
            )
        )

        self.assertEqual(sequence, 4)
        self.assertEqual(chained_event["audit_id"], "event-001")
        self.assertEqual(len(self.collection.documents), 1)

    def test_existing_record_without_sequence_is_rejected(self):
        """
        Checks that an existing audit record without a chain sequence
        is rejected instead of being silently reused.
        """
        self.configure_hashing()

        self.collection.documents.append(make_event())

        with self.assertRaisesRegex(
            ValueError,
            "has no chain sequence",
        ):
            consumer.prepare_chained_record(
                make_event(),
                self.collection,
            )


class FakeS3:
    """
    Simulates the S3-compatible archive service.

    Records upload calls and allows tests to simulate existing objects
    or errors returned by the head_object operation.
    """

    def __init__(self, head_response=None, head_error=None):
        self.head_response = head_response
        self.head_error = head_error
        self.put_calls = []

    def head_object(self, **kwargs):
        """Simulates checking whether an archive object exists."""
        if self.head_error:
            raise self.head_error

        return self.head_response

    def put_object(self, **kwargs):
        """Simulates uploading an archive object."""
        self.put_calls.append(kwargs)
        return {"VersionId": "version-001"}


def not_found_error():
    """
    Creates a simulated S3 NoSuchKey error.

    This represents the situation where the requested archive
    object does not yet exist.
    """
    return ClientError(
        {
            "Error": {
                "Code": "NoSuchKey",
                "Message": "Object not found",
            },
            "ResponseMetadata": {
                "HTTPStatusCode": 404,
            },
        },
        "HeadObject",
    )


class ArchiveEventTests(unittest.TestCase):
    """
    Unit tests for audit event archiving.

    These tests verify upload behaviour, reuse of existing archives
    and rejection of archives with mismatching SHA256 metadata.
    """

    def test_archive_uploads_missing_object(self):
        """Checks that a missing archive object is uploaded."""
        event = make_event()
        s3 = FakeS3(head_error=not_found_error())

        result = asyncio.run(
            consumer.archive_event(s3, event)
        )

        self.assertEqual(len(s3.put_calls), 1)
        self.assertEqual(
            s3.put_calls[0]["Key"],
            "audit/ev/event-001.json",
        )
        self.assertEqual(
            result["archive_version_id"],
            "version-001",
        )
        self.assertEqual(result["archive_status"], "archived")

    def test_archive_reuses_matching_existing_object(self):
        """
        Checks that an existing archive with matching SHA256 metadata
        is reused without uploading another copy.
        """
        event = make_event()

        body = consumer.canonical_json(event)
        expected_hash = consumer.calculate_sha256(body)

        s3 = FakeS3(
            head_response={
                "Metadata": {"sha256": expected_hash},
                "VersionId": "existing-version",
            }
        )

        result = asyncio.run(
            consumer.archive_event(s3, event)
        )

        self.assertEqual(s3.put_calls, [])
        self.assertEqual(
            result["archive_version_id"],
            "existing-version",
        )

    def test_archive_rejects_existing_object_hash_mismatch(self):
        """
        Checks that an existing archive is rejected when its stored
        SHA256 metadata differs from the expected event hash.
        """
        event = make_event()

        s3 = FakeS3(
            head_response={
                "Metadata": {"sha256": "different-hash"},
            }
        )

        with self.assertRaisesRegex(
            ValueError,
            "Existing archive hash mismatch",
        ):
            asyncio.run(
                consumer.archive_event(s3, event)
            )

        self.assertEqual(s3.put_calls, [])


if __name__ == "__main__":
    # Run the unit tests when this file is executed directly.
    unittest.main()