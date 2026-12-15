
import asyncio
import json
import os
import sys

from beacon.connections.mongo.client import get_client
from beacon.auditing.archive import get_archive_client
from beacon.auditing.integrity import (
    calculate_sha256,
    verify_record_hash,
)


ARCHIVE_BUCKET = os.getenv(
    "AUDIT_STORAGE_BUCKET",
    "beacon-audit-locked",
)


async def verify_one(document, s3):
    """
    Verify one archived audit record:
      1. Retrieve the exact S3 object version.
      2. Verify the SHA-256 of the archived bytes.
      3. Parse the archived JSON.
      4. Verify the record hash.
      5. Compare the archived record with MongoDB metadata.
    """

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

        # 1. Verify the exact archived bytes.
        actual_archive_hash = calculate_sha256(
            archive_bytes
        )

        if actual_archive_hash != expected_archive_hash:
            raise ValueError(
                "Archive SHA-256 mismatch"
            )

        # 2. Parse archived audit JSON.
        event = json.loads(archive_bytes)

        if event.get("audit_id") != audit_id:
            raise ValueError(
                "Audit ID does not match MongoDB metadata"
            )

        # 3. Verify the audit record's own hash.
        if not verify_record_hash(event):
            raise ValueError(
                "Audit record hash mismatch"
            )

        integrity = event.get("integrity", {})

        record_hash = integrity.get(
            "record_hash"
        )

        previous_record_hash = integrity.get(
            "previous_record_hash"
        )

        if not record_hash:
            raise ValueError(
                "Missing record_hash"
            )

        # 4. Compare archived integrity fields with MongoDB.
        mongo_integrity = document.get(
            "integrity", {}
        )

        if (
            mongo_integrity.get("record_hash")
            != record_hash
        ):
            raise ValueError(
                "MongoDB record_hash differs from archived record"
            )

        if (
            mongo_integrity.get("previous_record_hash")
            != previous_record_hash
        ):
            raise ValueError(
                "MongoDB previous_record_hash differs from archived record"
            )

        sequence = document.get(
            "_chain_sequence"
        )

        if sequence is None:
            raise ValueError(
                "Missing chain sequence in MongoDB"
            )

        print(
            f"VERIFIED: {audit_id} "
            f"(sequence={sequence})",
            flush=True,
        )

        return {
            "success": True,
            "audit_id": audit_id,
            "sequence": sequence,
            "record_hash": record_hash,
            "previous_record_hash": previous_record_hash,
        }

    except Exception as exc:

        print(
            f"INTEGRITY FAILURE: {audit_id}: {exc!r}",
            flush=True,
        )

        return {
            "success": False,
            "audit_id": audit_id,
            "sequence": document.get("_chain_sequence"),
            "error": str(exc),
        }


def verify_chain_link(
    current_record,
    expected_previous_hash,
    expected_sequence,
):
    """
    Verify that a record links to the preceding record
    and that its sequence number is consecutive.
    """

    audit_id = current_record["audit_id"]
    sequence = current_record["sequence"]
    previous_hash = current_record["previous_record_hash"]

    if sequence != expected_sequence:
        raise ValueError(
            f"Chain sequence gap: expected "
            f"{expected_sequence}, got {sequence} "
            f"for {audit_id}"
        )

    if previous_hash != expected_previous_hash:
        raise ValueError(
            f"Previous record hash mismatch for {audit_id}"
        )

    return True


async def main():

    client = get_client()

    collection = client["beacon"]["events"]

    await asyncio.to_thread(
        client.admin.command,
        "ping",
    )

    s3 = get_archive_client()

    print(
        "Starting archive integrity verification",
        flush=True,
    )

    # Only verify archived records that belong to the new chain.
    cursor = collection.find({
        "archive_status": "archived",
        "archive_key": {"$exists": True},
        "archive_sha256": {"$exists": True},
        "_chain_sequence": {"$exists": True},
    }).sort(
        "_chain_sequence",
        1,
    )

    verified = 0
    failed = 0
    chain_verified = 0

    expected_previous_hash = None
    expected_sequence = 1

    previous_chain_valid = True

    async for document in cursor:

        result = await verify_one(
            document,
            s3,
        )

        if not result["success"]:
            failed += 1
            previous_chain_valid = False
            continue

        # Do not claim subsequent links are verified if an
        # earlier record in the chain failed verification.
        if not previous_chain_valid:
            print(
                f"CHAIN NOT VERIFIED: {result['audit_id']} "
                "(an earlier record failed)",
                flush=True,
            )
            failed += 1
            continue

        try:
            verify_chain_link(
                current_record=result,
                expected_previous_hash=expected_previous_hash,
                expected_sequence=expected_sequence,
            )

            verified += 1
            chain_verified += 1

            # Advance the chain only after successful verification.
            expected_previous_hash = result["record_hash"]
            expected_sequence += 1

        except Exception as exc:

            print(
                f"CHAIN INTEGRITY FAILURE: "
                f"{result['audit_id']}: {exc!r}",
                flush=True,
            )

            failed += 1
            previous_chain_valid = False

    # Count older archived records that were not assigned
    # a chain sequence by the new consumer.
    legacy_count = await asyncio.to_thread(
        collection.count_documents,
        {
            "archive_status": "archived",
            "_chain_sequence": {"$exists": False},
        },
    )

    print(
        "\nIntegrity verification complete",
        flush=True,
    )

    print(
        f"Verified: {verified}",
        flush=True,
    )

    print(
        f"Chain links verified: {chain_verified}",
        flush=True,
    )

    print(
        f"Failed: {failed}",
        flush=True,
    )

    print(
        f"Legacy archived records without chain sequence: "
        f"{legacy_count}",
        flush=True,
    )

    if failed:
        sys.exit(1)

    client.close()


if __name__ == "__main__":
    asyncio.run(main())
