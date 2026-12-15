
import asyncio
import json
import os
from copy import deepcopy
from datetime import datetime, timezone

import aio_pika
from botocore.exceptions import ClientError

from beacon.connections.mongo.client import get_client
from beacon.auditing.archive import get_archive_client
from beacon.auditing.integrity import (
    canonical_json,
    calculate_sha256,
    calculate_record_hash,
    verify_record_hash,
)


RABBITMQ_URL = os.getenv(
    "RABBITMQ_URL",
    "amqp://audit_user:audit_password@rabbitmq:5672/",
)

ARCHIVE_BUCKET = os.getenv(
    "AUDIT_STORAGE_BUCKET",
    "beacon-audit-locked",
)

MONGO_DATABASE = "beacon"
MONGO_COLLECTION = "events"

INTERNAL_FIELDS = {
    "_id",
    "_chain_sequence",
    "_chain_status",
    "archive_id",
    "archive_key",
    "archive_version_id",
    "archive_sha256",
    "archived_at",
    "archive_status",
}


def is_not_found(exc):
    status = exc.response.get(
        "ResponseMetadata", {}
    ).get("HTTPStatusCode")

    code = exc.response.get(
        "Error", {}
    ).get("Code")

    return status == 404 or code in (
        "404",
        "NoSuchKey",
        "NotFound",
    )


def extract_audit_event(document):
    """Remove MongoDB-only metadata before hashing or archiving."""
    return {
        key: value
        for key, value in document.items()
        if key not in INTERNAL_FIELDS
    }



def diagnose_api_hash(event):
    """Verify the API-generated hash before chain preparation."""
    audit_id = event.get("audit_id")
    integrity = event.get("integrity", {})

    expected_hash = integrity.get("record_hash")
    calculated_hash = calculate_record_hash(event)
    verified = verify_record_hash(event)

    print(
        f"CONSUMER HASH DIAGNOSTIC "
        f"audit_id={audit_id} "
        f"expected_hash={expected_hash} "
        f"calculated_hash={calculated_hash} "
        f"verified={verified}",
        flush=True,
    )

    if not expected_hash:
        raise ValueError(
            f"Missing API record hash: {audit_id}"
        )

    if not verified or expected_hash != calculated_hash:
        raise ValueError(
            f"Invalid API audit record hash: {audit_id}"
        )

    return True



def get_previous_chain_record(collection):
    """Retrieve the latest record assigned to the hash chain."""
    return collection.find_one(
        {
            "_chain_sequence": {
                "$exists": True
            }
        },
        sort=[
            ("_chain_sequence", -1)
        ],
    )


def prepare_chained_record(event, collection):
    """
    Verify the API event, assign its previous hash,
    calculate the authoritative chained hash and persist it.

    Existing prepared records are reused on RabbitMQ redelivery.
    """

    audit_id = event["audit_id"]

    # Check whether this event has already been prepared.
    existing = collection.find_one(
        {"audit_id": audit_id}
    )

    if existing is not None:

        if "_chain_sequence" not in existing:
            raise ValueError(
                f"Existing audit record {audit_id} has no "
                "chain sequence. Manual recovery is required."
            )

        prepared_event = extract_audit_event(existing)

        if not verify_record_hash(prepared_event):
            raise ValueError(
                f"Stored chained record hash is invalid: {audit_id}"
            )

        print(
            f"Reusing prepared chain record: {audit_id}",
            flush=True,
        )

        print(
            f"Chain sequence: {existing['_chain_sequence']}",
            flush=True,
        )

        return (
            prepared_event,
            existing["_chain_sequence"],
        )

    # Validate the API-generated event.
    # Diagnostics execute before the validation can fail.
    diagnose_api_hash(event)

    # Retrieve current chain head.
    previous_record = get_previous_chain_record(
        collection
    )

    if previous_record is None:
        previous_hash = None
        next_sequence = 1

    else:
        previous_event = extract_audit_event(
            previous_record
        )

        previous_hash = previous_event.get(
            "integrity", {}
        ).get("record_hash")

        if not previous_hash:
            raise ValueError(
                "Previous chain record has no record hash"
            )

        if not verify_record_hash(previous_event):
            raise ValueError(
                "Previous chain record failed hash verification"
            )

        next_sequence = (
            previous_record["_chain_sequence"] + 1
        )

    # Prepare the new chained event.
    chained_event = deepcopy(event)

    chained_event.setdefault(
        "integrity",
        {},
    )

    chained_event["integrity"][
        "previous_record_hash"
    ] = previous_hash

    chained_event["integrity"]["record_hash"] = None

    record_hash = calculate_record_hash(
        chained_event
    )

    chained_event["integrity"][
        "record_hash"
    ] = record_hash

    # Verify the newly calculated chained record.
    if not verify_record_hash(chained_event):
        raise ValueError(
            f"New chained record failed verification: {audit_id}"
        )

    # Persist the chain assignment before archival.
    mongo_document = {
        **chained_event,
        "_chain_sequence": next_sequence,
        "_chain_status": "prepared",
        "archive_status": "pending",
    }

    collection.insert_one(
        mongo_document
    )

    print(
        f"Prepared chain record: {audit_id}",
        flush=True,
    )

    print(
        f"Chain sequence: {next_sequence}",
        flush=True,
    )

    print(
        f"Previous hash: {previous_hash}",
        flush=True,
    )

    print(
        f"Record hash: {record_hash}",
        flush=True,
    )

    return chained_event, next_sequence


async def archive_event(s3, event):
    """Upload the exact chained audit event to SeaweedFS."""

    audit_id = event["audit_id"]
    archive_id = str(audit_id)

    archive_body = canonical_json(event)

    archive_sha256 = calculate_sha256(
        archive_body
    )

    archive_key = (
        f"audit/{archive_id[:2]}/"
        f"{archive_id}.json"
    )

    version_id = None
    already_archived = False

    # Check for an existing archive.
    try:
        existing = await asyncio.to_thread(
            s3.head_object,
            Bucket=ARCHIVE_BUCKET,
            Key=archive_key,
        )

        existing_hash = existing.get(
            "Metadata", {}
        ).get("sha256")

        if existing_hash != archive_sha256:
            raise ValueError(
                f"Existing archive hash mismatch: {audit_id}"
            )

        version_id = existing.get("VersionId")
        already_archived = True

    except ClientError as exc:

        if not is_not_found(exc):
            raise

    # Upload only when the exact object does not exist.
    if not already_archived:

        upload_result = await asyncio.to_thread(
            s3.put_object,
            Bucket=ARCHIVE_BUCKET,
            Key=archive_key,
            Body=archive_body,
            ContentType="application/json",
            Metadata={
                "sha256": archive_sha256,
                "archive-id": archive_id,
                "audit-id": audit_id,
            },
        )

        version_id = upload_result.get("VersionId")

        print(
            f"Archived event: {archive_key}",
            flush=True,
        )

    else:
        print(
            f"Archive already exists: {archive_key}",
            flush=True,
        )

    return {
        "archive_id": archive_id,
        "archive_key": archive_key,
        "archive_version_id": version_id,
        "archive_sha256": archive_sha256,
        "archived_at": datetime.now(timezone.utc),
        "archive_status": "archived",
    }


async def main():

    client = get_client()

    db = client[MONGO_DATABASE]
    collection = db[MONGO_COLLECTION]

    # MongoDB connectivity.
    await asyncio.to_thread(
        client.admin.command,
        "ping",
    )

    await asyncio.to_thread(
        collection.create_index,
        "audit_id",
        unique=True,
    )

    await asyncio.to_thread(
        collection.create_index,
        [("_chain_sequence", 1)],
        unique=True,
        partialFilterExpression={
            "_chain_sequence": {
                "$exists": True
            }
        },
    )

    print(
        "MongoDB connected",
        flush=True,
    )

    # SeaweedFS connectivity.
    s3 = get_archive_client()

    await asyncio.to_thread(
        s3.head_bucket,
        Bucket=ARCHIVE_BUCKET,
    )

    print(
        "SeaweedFS connected",
        flush=True,
    )

    # RabbitMQ connection.
    rabbit = await aio_pika.connect_robust(
        RABBITMQ_URL
    )

    channel = await rabbit.channel()

    # Single sequential consumer.
    await channel.set_qos(
        prefetch_count=1
    )

    exchange = await channel.declare_exchange(
        "audit_logs",
        aio_pika.ExchangeType.TOPIC,
        durable=True,
    )

    queue = await channel.declare_queue(
        "audit_queue",
        durable=True,
    )

    await queue.bind(
        exchange=exchange,
        routing_key="api.*",
    )

    await queue.bind(
        exchange=exchange,
        routing_key="file.*",
    )
    print(
        "Audit consumer started",
        flush=True,
    )

    try:

        async with queue.iterator() as messages:

            async for message in messages:

                try:

                    envelope = json.loads(
                        message.body
                    )

                    event = envelope.get(
                        "payload",
                        envelope,
                    )

                    audit_id = event["audit_id"]

                    print(
                        f"Processing audit event: {audit_id}",
                        flush=True,
                    )

                    # 1. Prepare and sequence the record.
                    chained_event, chain_sequence = (
                        await asyncio.to_thread(
                            prepare_chained_record,
                            event,
                            collection,
                        )
                    )

                    # 2. Archive the exact chained record.
                    archive_metadata = await archive_event(
                        s3,
                        chained_event,
                    )

                    # 3. Update MongoDB archive metadata.
                    await asyncio.to_thread(
                        collection.update_one,
                        {
                            "audit_id": audit_id,
                            "_chain_sequence": chain_sequence,
                        },
                        {
                            "$set": {
                                **archive_metadata,
                                "_chain_status": "archived",
                            }
                        },
                    )

                    print(
                        f"MongoDB archive metadata updated: {audit_id}",
                        flush=True,
                    )

                    print(
                        f"Chain sequence: {chain_sequence}",
                        flush=True,
                    )

                    # 4. Acknowledge only after successful archival.
                    await message.ack()

                except Exception as exc:

                    print(
                        f"Failed processing message: {exc!r}",
                        flush=True,
                    )

                    await message.nack(
                        requeue=True
                    )

                    await asyncio.sleep(5)

    finally:

        await rabbit.close()
        client.close()


if __name__ == "__main__":
    asyncio.run(main())
