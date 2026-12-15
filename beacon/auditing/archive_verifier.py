
import json
import asyncio
import sys

from beacon.connections.mongo.client import get_client
from beacon.auditing.archive import get_archive_client
from beacon.auditing.integrity import (
    calculate_sha256,
    verify_record_hash,
)

import os


ARCHIVE_BUCKET = os.getenv(
    "AUDIT_STORAGE_BUCKET",
    "beacon-audit-locked",
)


async def verify_one(document, s3):

    audit_id = document["audit_id"]
    archive_key = document["archive_key"]
    expected_archive_hash = document["archive_sha256"]
    version_id = document.get("archive_version_id")

    try:
        request = {
            "Bucket": ARCHIVE_BUCKET,
            "Key": archive_key,
        }

        if version_id:
            request["VersionId"] = version_id

        response = await asyncio.to_thread(
            s3.get_object,
            **request,
        )

        body = response["Body"]

        try:
            archive_bytes = await asyncio.to_thread(
                body.read
            )
        finally:
            body.close()

        # Verify the exact archived bytes.
        actual_archive_hash = calculate_sha256(
            archive_bytes
        )

        if actual_archive_hash != expected_archive_hash:
            raise ValueError(
                "Archive SHA-256 mismatch"
            )

        # Parse the original audit JSON.
        event = json.loads(archive_bytes)

        # Verify the hash embedded in the audit record.
        if not verify_record_hash(event):
            raise ValueError(
                "Audit record hash mismatch"
            )

        print(
            f"VERIFIED: {audit_id}",
            flush=True,
        )

        return True

    except Exception as exc:

        print(
            f"INTEGRITY FAILURE: {audit_id}: {exc!r}",
            flush=True,
        )

        return False


async def main():

    client = get_client()

    collection = client["beacon"]["events"]

    await asyncio.to_thread(
        client.admin.command,
        "ping",
    )

    s3 = get_archive_client()

    print("Starting archive integrity verification", flush=True)

    cursor = collection.find({
        "archive_status": "archived",
        "archive_key": {"$exists": True},
        "archive_sha256": {"$exists": True},
    })

    verified = 0
    failed = 0

    for document in cursor:

        success = await verify_one(document, s3)

        if success:
            verified += 1
        else:
            failed += 1

    print("\nIntegrity verification complete", flush=True)
    print(f"Verified: {verified}", flush=True)
    print(f"Failed: {failed}", flush=True)

    if failed:
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
