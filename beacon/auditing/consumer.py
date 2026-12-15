import asyncio
import json
import os
import hashlib
from datetime import datetime, timezone
from uuid import uuid4

import aio_pika

from beacon.connections.mongo.client import get_client
from beacon.auditing.archive import get_archive_client


RABBITMQ_URL = os.getenv(
    "RABBITMQ_URL",
    "amqp://audit_user:audit_password@rabbitmq:5672/",
)

ARCHIVE_BUCKET = os.getenv(
    "AUDIT_STORAGE_BUCKET",
    "beacon-audit",
)


async def main():
    client = get_client()

    db = client["beacon"]
    collection = db["events"]

    s3 = get_archive_client()

    await asyncio.to_thread(client.admin.command, "ping")
    print("MongoDB connected", flush=True)

    await asyncio.to_thread(s3.list_buckets)
    print("SeaweedFS connected", flush=True)

    rabbit = await aio_pika.connect_robust(RABBITMQ_URL)
    channel = await rabbit.channel()

    await channel.set_qos(prefetch_count=100)

    queue = await channel.declare_queue(
        "audit_queue",
        durable=True,
    )

    print("Audit consumer started", flush=True)

    async with queue.iterator() as messages:
        async for message in messages:

            try:
                event = json.loads(message.body)

                # Generate a stable archive identifier.
                archive_id = str(uuid4())

                # Serialize the complete message deterministically.
                archive_body = json.dumps(
                    event,
                    sort_keys=True,
                    separators=(",", ":"),
                    ensure_ascii=False,
                ).encode("utf-8")

                event_hash = hashlib.sha256(
                    archive_body
                ).hexdigest()

                timestamp = datetime.now(
                    timezone.utc
                )

                archive_key = (
                    f"audit/{timestamp:%Y/%m/%d}/"
                    f"{archive_id}.json"
                )

                # Store searchable record in MongoDB.
                mongo_document = {
                    **event,
                    "archive_id": archive_id,
                    "archive_key": archive_key,
                    "archive_sha256": event_hash,
                    "archived_at": timestamp,
                }

                await asyncio.to_thread(
                    collection.insert_one,
                    mongo_document,
                )

                print("MongoDB record inserted", flush=True)

                # Store original event in SeaweedFS.
                await asyncio.to_thread(
                    s3.put_object,
                    Bucket=ARCHIVE_BUCKET,
                    Key=archive_key,
                    Body=archive_body,
                    ContentType="application/json",
                    Metadata={
                        "sha256": event_hash,
                        "archive-id": archive_id,
                    },
                )

                print(
                    f"Archived event: {archive_key}",
                    flush=True,
                )

                # Acknowledge only after both writes succeed.
                await message.ack()

            except Exception as exc:
                print(
                    f"Failed processing message: {exc!r}",
                    flush=True,
                )

                await message.nack(requeue=True)


if __name__ == "__main__":
    asyncio.run(main())
