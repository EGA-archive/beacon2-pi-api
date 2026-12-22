
import asyncio
import json
import unittest

from unittest.mock import AsyncMock, Mock, patch

from botocore.exceptions import ClientError

from beacon.auditing import consumer


class FakeMessage:
    # Create a fake class to generate the attributes for a message acknowledged or not to rabbitMQ
    def __init__(self, body):
        self.body = body
        self.ack = AsyncMock()
        self.nack = AsyncMock()


class FakeCollection:
    # Create a fake class for a mongoDB fake update
    def __init__(self, fail_update=False):
        self.fail_update = fail_update
        self.update_calls = []

    def update_one(self, query, update):

        self.update_calls.append((query, update))

        if self.fail_update:
            raise RuntimeError("MongoDB update failed")


class FakeS3:
    # Create a fake class for a simple service storage update
    def __init__(self, fail_upload=False):
        self.fail_upload = fail_upload
        self.put_calls = []

    def head_object(self, **kwargs):
        # Generate the s3 object in case of an object not found
        raise ClientError(
            {
                "Error": {
                    "Code": "NoSuchKey",
                    "Message": "Not found",
                },
                "ResponseMetadata": {
                    "HTTPStatusCode": 404,
                },
            },
            "HeadObject",
        )

    def put_object(self, **kwargs):
        # Create the put method for uploading a new s3 object
        self.put_calls.append(kwargs)
        # Generate the s3 object in case of an access denied
        if self.fail_upload:
            raise ClientError(
                {
                    "Error": {
                        "Code": "AccessDenied",
                        "Message": "Access denied",
                    },
                    "ResponseMetadata": {
                        "HTTPStatusCode": 403,
                    },
                },
                "PutObject",
            )
        # Generate a successful fake object
        return {
            "VersionId": "version-001"
        }


def make_event():
    # Create a fake event for the auditing object
    return {
        "audit_id": "event-001",
        "event_type": "api.request",
        "timestamp": "2026-01-01T10:00:00Z",
        "integrity": {
            "record_hash": "valid-hash",
        },
    }


def make_message(event=None):
    # Create the envelope to be sent to rabbitMQ
    if event is None:
        event = make_event()

    envelope = {
        "payload": event
    }

    return FakeMessage(
        json.dumps(envelope).encode("utf-8")
    )


class AuditConsumerProcessingTests(
    unittest.IsolatedAsyncioTestCase
):
    # Creation of the class for the unit test of th udit consumer
    def setUp(self):
        # Initialize mongoDB and s3 objects and the event to send to rabbitMQ
        self.collection = FakeCollection()
        self.s3 = FakeS3()
        self.event = make_event()
        # Initialize the chain hash for the event
        self.chained_event = {
            **self.event,
            "integrity": {
                "record_hash": "chained-hash",
                "previous_record_hash": None,
            },
        }
        # Generate the metadata for the auditing object to be sent to be stored
        self.archive_metadata = {
            "archive_id": "event-001",
            "archive_key": "audit/ev/event-001.json",
            "archive_version_id": "version-001",
            "archive_sha256": "sha256-value",
            "archive_status": "archived",
        }

        # Generate a fake consumer object to prepare the record sending
        self.prepare_patcher = patch.object(
            consumer,
            "prepare_chained_record",
            return_value=(self.chained_event, 1),
        )

        # Add the archive metadata to the object
        self.archive_patcher = patch.object(
            consumer,
            "archive_event",
            new=AsyncMock(
                return_value=self.archive_metadata
            ),
        )

        # Generate a sleep fake object for the consumer to send
        self.sleep_patcher = patch.object(
            consumer.asyncio,
            "sleep",
            new=AsyncMock(),
        )

        # Initialize attributes for the objects creted
        self.prepare_mock = self.prepare_patcher.start()
        self.archive_mock = self.archive_patcher.start()
        self.sleep_mock = self.sleep_patcher.start()

        # Restart the three attributes
        self.addCleanup(self.prepare_patcher.stop)
        self.addCleanup(self.archive_patcher.stop)
        self.addCleanup(self.sleep_patcher.stop)

    async def test_successful_processing_acknowledges_message(self):
        # Generate a fakse message with the event created previously
        message = make_message(self.event)
        # Start processing the message by the consumer
        await consumer.process_message(
            message,
            self.collection,
            self.s3,
        )
        # Generete messages in case rabbitMQ acknowledged them or not
        message.ack.assert_awaited_once()
        message.nack.assert_not_awaited()
        # Generate mock attributes for the objects to only be called once
        self.prepare_mock.assert_called_once()
        self.archive_mock.assert_awaited_once()
        # Make clear that the object was only inserted once in mongoDB
        self.assertEqual(
            len(self.collection.update_calls),
            1,
        )

    async def test_invalid_json_rejects_message(self):
        # Create the test to make sure that a check and message is generated after the audit JSON object is invalid

        message = FakeMessage(b"{invalid-json")

        await consumer.process_message(
            message,
            self.collection,
            self.s3,
        )

        message.ack.assert_not_awaited()

        message.nack.assert_awaited_once_with(
            requeue=True
        )

        self.prepare_mock.assert_not_called()
        self.archive_mock.assert_not_awaited()

    async def test_missing_audit_id_rejects_message(self):
        # Create the test to make sure the auditing object is not missing the audit id

        message = make_message({
            "event_type": "api.request"
        })

        await consumer.process_message(
            message,
            self.collection,
            self.s3,
        )

        message.ack.assert_not_awaited()

        message.nack.assert_awaited_once_with(
            requeue=True
        )

        self.prepare_mock.assert_not_called()

    async def test_invalid_api_hash_rejects_message(self):
        # Create the test to make sure the API checks that a hash hasn't been generated properly
        self.prepare_mock.side_effect = ValueError(
            "Invalid API audit record hash"
        )

        message = make_message(self.event)

        await consumer.process_message(
            message,
            self.collection,
            self.s3,
        )

        message.ack.assert_not_awaited()

        message.nack.assert_awaited_once_with(
            requeue=True
        )

        self.archive_mock.assert_not_awaited()

    async def test_archive_failure_rejects_message(self):
        # Create the test to make sure the s3 archive informs correctly after processing of object fails
        self.archive_mock.side_effect = RuntimeError(
            "SeaweedFS unavailable"
        )

        message = make_message(self.event)

        await consumer.process_message(
            message,
            self.collection,
            self.s3,
        )

        message.ack.assert_not_awaited()

        message.nack.assert_awaited_once_with(
            requeue=True
        )

        self.assertEqual(
            len(self.collection.update_calls),
            0,
        )

    async def test_mongodb_update_failure_rejects_message(self):
        # Create the test to make sure the mongoDB informs correctly after processing of event record fails
        self.collection.fail_update = True

        message = make_message(self.event)

        await consumer.process_message(
            message,
            self.collection,
            self.s3,
        )

        message.ack.assert_not_awaited()

        message.nack.assert_awaited_once_with(
            requeue=True
        )

        self.archive_mock.assert_awaited_once()

    async def test_mongodb_receives_archive_metadata(self):
        # Create the test to make sure the mongoDB events can be updated with the archive metadata once the object is archived in s3
        message = make_message(self.event)

        await consumer.process_message(
            message,
            self.collection,
            self.s3,
        )

        query, update = self.collection.update_calls[0]

        self.assertEqual(
            query,
            {
                "audit_id": "event-001",
                "_chain_sequence": 1,
            },
        )

        self.assertEqual(
            update["$set"]["archive_status"],
            "archived",
        )

        self.assertEqual(
            update["$set"]["_chain_status"],
            "archived",
        )

    async def test_failure_waits_before_next_message(self):

        self.archive_mock.side_effect = RuntimeError(
            "Storage unavailable"
        )

        message = make_message(self.event)

        await consumer.process_message(
            message,
            self.collection,
            self.s3,
        )

        self.sleep_mock.assert_awaited_once_with(5)


class RecoverableS3:
    # Generate a class to make sure that the inserted documents in a s3 archive can be updated
    def __init__(self):
        self.object_metadata = None
        self.put_calls = []

    def head_object(self, **kwargs):

        if self.object_metadata is None:
            raise ClientError(
                {
                    "Error": {
                        "Code": "NoSuchKey",
                        "Message": "Not found",
                    },
                    "ResponseMetadata": {
                        "HTTPStatusCode": 404,
                    },
                },
                "HeadObject",
            )

        return self.object_metadata

    def put_object(self, **kwargs):

        self.put_calls.append(kwargs)

        self.object_metadata = {
            "Metadata": kwargs["Metadata"],
            "VersionId": "version-001",
        }

        return {
            "VersionId": "version-001"
        }


class RecoverableCollection:
    # Generate a class to make sure that the inserted documents in a mongoDB collection can be updated
    def __init__(self):
        self.update_attempts = 0
        self.documents = []

    def update_one(self, query, update):

        self.update_attempts += 1

        if self.update_attempts == 1:
            raise RuntimeError(
                "Temporary MongoDB failure"
            )

        self.documents.append({
            **query,
            **update["$set"],
        })


class AuditRecoveryTests(
    unittest.IsolatedAsyncioTestCase
):

    async def test_redelivery_reuses_archive_after_mongodb_failure(self):

        event = make_event()

        chained_event = {
            **event,
            "integrity": {
                "record_hash": "chained-hash",
                "previous_record_hash": None,
            },
        }

        collection = RecoverableCollection()
        s3 = RecoverableS3()

        # Use the real archive_event implementation.
        message_first = make_message(event)
        message_second = make_message(event)

        with (
            patch.object(
                consumer,
                "prepare_chained_record",
                return_value=(chained_event, 1),
            ),
            patch.object(
                consumer.asyncio,
                "sleep",
                new=AsyncMock(),
            ),
        ):

            # First delivery: upload succeeds, MongoDB fails.
            await consumer.process_message(
                message_first,
                collection,
                s3,
            )

            message_first.ack.assert_not_awaited()
            message_first.nack.assert_awaited_once_with(
                requeue=True
            )

            self.assertEqual(len(s3.put_calls), 1)

            # Second delivery: existing archive is reused.
            await consumer.process_message(
                message_second,
                collection,
                s3,
            )

            message_second.ack.assert_awaited_once()
            message_second.nack.assert_not_awaited()

        # No second upload was necessary.
        self.assertEqual(len(s3.put_calls), 1)

        # MongoDB succeeded on the second attempt.
        self.assertEqual(collection.update_attempts, 2)

        self.assertEqual(
            collection.documents[0]["archive_status"],
            "archived",
        )

        self.assertEqual(
            collection.documents[0]["_chain_status"],
            "archived",
        )



if __name__ == "__main__":
    unittest.main()
