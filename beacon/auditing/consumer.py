
import asyncio
import json
import os
from datetime import datetime, timezone

import aio_pika
from botocore.exceptions import ClientError

from beacon.connections.mongo.client import get_client
from beacon.auditing.archive import get_archive_client
from beacon.auditing.integrity import (
    canonical_json,
    calculate_sha256,
    verify_record_hash,
)

from beacon.auditing.integrity import calculate_record_hash


RABBITMQ_URL = os.getenv(
    "RABBITMQ_URL",
    "amqp://audit_user:audit_password@rabbitmq:5672/",
)

ARCHIVE_BUCKET = os.getenv(
    "AUDIT_STORAGE_BUCKET",
    "beacon-audit-locked",
)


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


async def main():

    client = get_client()

    db = client["beacon"]
    collection = db["events"]

    await asyncio.to_thread(
        client.admin.command,
        "ping",
    )

    await asyncio.to_thread(
        collection.create_index,
        "audit_id",
        unique=True,
    )

    print("MongoDB connected", flush=True)

    s3 = get_archive_client()

    await asyncio.to_thread(
        s3.head_bucket,
        Bucket=ARCHIVE_BUCKET,
    )

    print("SeaweedFS connected", flush=True)

    rabbit = await aio_pika.connect_robust(
        RABBITMQ_URL
    )

    channel = await rabbit.channel()

    await channel.set_qos(prefetch_count=10)

    queue = await channel.declare_queue(
        "audit_queue",
        durable=True,
    )

    print("Audit consumer started", flush=True)

    async with queue.iterator() as messages:

        async for message in messages:

            try:
                envelope = json.loads(message.body)

                event = envelope.get(
                    "payload",
                    envelope,
                )

                audit_id = event["audit_id"]

                expected_hash = event.get(
                    "integrity", {}
                ).get("record_hash")

                calculated_hash = calculate_record_hash(event)

                if expected_hash != calculated_hash:
                    raise ValueError(
                        f"Invalid audit record hash: {audit_id}"
                    )

                # Verify the original audit record hash.
                if not verify_record_hash(event):
                    raise ValueError(
                        f"Invalid audit record hash: {audit_id}"
                    )

                # Stable identity across redeliveries.
                archive_id = str(audit_id)

                # Serialize exactly the audit event.
                archive_body = canonical_json(event)

                # Hash the exact bytes being archived.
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

                # Upload only if the archive does not exist.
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

                    version_id = upload_result.get(
                        "VersionId"
                    )

                    print(
                        f"Archived event: {archive_key}",
                        flush=True,
                    )

                else:
                    print(
                        f"Archive already exists: {archive_key}",
                        flush=True,
                    )

                # Store searchable audit data and archive metadata.
                mongo_document = {
                    **event,
                    "archive_id": archive_id,
                    "archive_key": archive_key,
                    "archive_version_id": version_id,
                    "archive_sha256": archive_sha256,
                    "archived_at": datetime.now(timezone.utc),
                    "archive_status": "archived",
                }

                await asyncio.to_thread(
                    collection.update_one,
                    {"audit_id": audit_id},
                    {
                        "$setOnInsert": event,
                        "$set": {
                            "archive_id": archive_id,
                            "archive_key": archive_key,
                            "archive_version_id": version_id,
                            "archive_sha256": archive_sha256,
                            "archived_at": datetime.now(timezone.utc),
                            "archive_status": "archived",
                        },
                    },
                    upsert=True,
                )

                print(
                    f"MongoDB archive metadata updated: {audit_id}",
                    flush=True,
                )

                # Acknowledge only after both operations succeed.
                await message.ack()

            except Exception as exc:

                print(
                    f"Failed processing message: {exc!r}",
                    flush=True,
                )

                await message.nack(
                    requeue=True
                )


if __name__ == "__main__":
    asyncio.run(main())
