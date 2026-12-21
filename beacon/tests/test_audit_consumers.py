
import asyncio
import unittest
from unittest.mock import patch
from copy import deepcopy

from botocore.exceptions import ClientError

# Replace with your actual module path.
import beacon.auditing.consumer as consumer


class FakeCollection:
    def __init__(self, documents=None):
        self.documents = deepcopy(documents or [])

    def find_one(self, query, sort=None):
        matches = []

        for document in self.documents:
            if "audit_id" in query:
                if document.get("audit_id") == query["audit_id"]:
                    matches.append(document)

            elif "_chain_sequence" in query:
                if "_chain_sequence" in document:
                    matches.append(document)

        if sort:
            field, direction = sort[0]
            matches.sort(
                key=lambda doc: doc.get(field, 0),
                reverse=direction == -1,
            )

        return deepcopy(matches[0]) if matches else None

    def insert_one(self, document):
        self.documents.append(deepcopy(document))

    def update_one(self, query, update):
        for document in self.documents:
            if all(
                document.get(key) == value
                for key, value in query.items()
            ):
                document.update(update.get("$set", {}))
                return


def make_event(audit_id="event-001"):
    return {
        "audit_id": audit_id,
        "event_type": "api.request",
        "timestamp": "2026-01-01T10:00:00Z",
        "integrity": {
            "record_hash": "valid-hash",
        },
    }


class AuditConsumerTests(unittest.TestCase):

    def setUp(self):
        self.collection = FakeCollection()

    def configure_hashing(self):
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

        self.addCleanup(self.hash_patcher.stop)
        self.addCleanup(self.verify_patcher.stop)

    def test_extract_audit_event_removes_internal_fields(self):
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
        self.configure_hashing()

        result = consumer.diagnose_api_hash(make_event())

        self.assertTrue(result)

    def test_diagnose_api_hash_rejects_missing_hash(self):
        self.configure_hashing()

        event = make_event()
        event["integrity"].pop("record_hash")

        with self.assertRaisesRegex(
            ValueError,
            "Missing API record hash",
        ):
            consumer.diagnose_api_hash(event)

    def test_diagnose_api_hash_rejects_invalid_hash(self):
        self.configure_hashing()

        event = make_event()
        event["integrity"]["record_hash"] = "tampered-hash"

        with self.assertRaisesRegex(
            ValueError,
            "Invalid API audit record hash",
        ):
            consumer.diagnose_api_hash(event)


    def test_prepare_first_record(self):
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

        self.assertEqual(stored["_chain_sequence"], 1)
        self.assertEqual(stored["_chain_status"], "prepared")
        self.assertEqual(stored["archive_status"], "pending")

    def test_prepare_next_record_uses_previous_hash(self):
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
    def __init__(self, head_response=None, head_error=None):
        self.head_response = head_response
        self.head_error = head_error
        self.put_calls = []

    def head_object(self, **kwargs):
        if self.head_error:
            raise self.head_error

        return self.head_response

    def put_object(self, **kwargs):
        self.put_calls.append(kwargs)
        return {"VersionId": "version-001"}


def not_found_error():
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

    def test_archive_uploads_missing_object(self):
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
    unittest.main()
