
# Monitor protected Beacon configuration files and publish audit events.
# The monitor compares periodic file fingerprints with MongoDB's last committed
# state. Pending events are stored before publication so they can be retried.

import asyncio
import hashlib
import os
import pwd
import stat
import uuid

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from beacon.auditing.publisher import AuditPublisher
from beacon.auditing.integrity import calculate_record_hash
from beacon.connections.mongo.client import get_client


# Capture the operating-system identity once; it is included in file events
# to identify the local process account responsible for the observation.
uid = os.getuid()
username = pwd.getpwuid(uid).pw_name

# Files whose content and filesystem metadata are monitored for changes.
MONITORED_PATHS = [
    "/beacon/conf/conf.py",
    "/beacon/conf/conf_default.py",
]

# Time to wait between completed monitoring scans.
SCAN_INTERVAL_SECONDS = 5

# MongoDB collection holding the last committed snapshot and any pending event.
MONGO_DATABASE = "beacon"
STATE_COLLECTION = "file_monitor_state"


def utc_now() -> str:
    # Return the current UTC time as an ISO-8601 string.
    return datetime.now(timezone.utc).isoformat()


def file_snapshot(path_string: str) -> dict[str, Any]:
    """Return a fingerprint without following the final symlink."""

    # Return the file's state, metadata and content fingerprint.
    # lstat() inspects the path itself rather than following its final symlink.
    # Regular-file content is hashed in chunks to avoid loading the whole file
    # into memory. The before/after checks detect some changes during inspection.
    path = Path(path_string)

    try:
        # Inspect the directory entry without following the final symlink.
        info = path.lstat()

        # Record symlinks as symlinks; do not hash the file they point to.
        if stat.S_ISLNK(info.st_mode):
            return {
                "status": "symlink",
                "target": os.readlink(path),
                "mode": stat.S_IMODE(info.st_mode),
                "uid": info.st_uid,
                "gid": info.st_gid,
            }

        # Directories, sockets, devices and other special files are not read.
        if not stat.S_ISREG(info.st_mode):
            return {
                "status": "not_regular_file",
                "target": str(path),
                "mode": stat.S_IMODE(info.st_mode),
                "uid": info.st_uid,
                "gid": info.st_gid,
            }

        # Calculate a content fingerprint for a regular file.
        digest = hashlib.sha256()

        # O_NOFOLLOW prevents opening a final-component symlink where supported.
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(path, flags)

        try:
            # Compare the opened descriptor with the earlier path inspection.
            # This helps detect replacement of the file between lstat() and open().
            opened_info = os.fstat(fd)

            if (
                opened_info.st_dev != info.st_dev
                or opened_info.st_ino != info.st_ino
                or not stat.S_ISREG(opened_info.st_mode)
            ):
                raise OSError("File changed while being inspected")

            # Read in 1 MiB chunks so memory use stays bounded for large files.
            with os.fdopen(fd, "rb", closefd=False) as file:
                for chunk in iter(
                    lambda: file.read(1024 * 1024), b""
                ):
                    digest.update(chunk)

            # Check metadata again to detect changes while the hash was computed.
            after = os.fstat(fd)

            if (
                after.st_size != opened_info.st_size
                or after.st_mtime_ns != opened_info.st_mtime_ns
                or after.st_ctime_ns != opened_info.st_ctime_ns
            ):
                raise OSError("File changed while being hashed")

        finally:
            os.close(fd)

        # Include content and relevant ownership/permission metadata in snapshot.
        return {
            "status": "present",
            "sha256": digest.hexdigest(),
            "size": info.st_size,
            "mode": stat.S_IMODE(info.st_mode),
            "uid": info.st_uid,
            "gid": info.st_gid,
        }

    # Missing paths are represented as a normal state, not an inspection error.
    except FileNotFoundError:
        return {"status": "missing"}

    # Inspection failures are represented explicitly so transient access issues
    # are not mistaken for deletion or modification.
    except (PermissionError, OSError) as exc:
        return {
            "status": "inspection_error",
            "error": type(exc).__name__,
        }


def classify_change(
    old: dict[str, Any],
    new: dict[str, Any],
) -> str | None:

    # Map two snapshots to an audit event type, or None if no event is due.
    if old == new:
        return None

    old_status = old["status"]
    new_status = new["status"]

    # Do not report a new event when the current state could not be inspected.
    if new_status == "inspection_error":
        return None

    # A previously unavailable observation has become readable again.
    if old_status == "inspection_error":
        return "file.observation_restored"

    # A path has appeared since the previous committed snapshot.
    if old_status == "missing" and new_status != "missing":
        return "file.created"

    # A previously observed path no longer exists.
    if old_status != "missing" and new_status == "missing":
        return "file.deleted"

    # For regular files, distinguish content changes from metadata-only changes.
    if old_status == "present" and new_status == "present":

        if old.get("sha256") != new.get("sha256"):
            return "file.modified"

        if old != new:
            return "file.metadata_changed"

    if old != new:
        return "file.state_changed"

    return None


def build_file_audit_event(
    path: str,
    old: dict,
    new: dict,
    event_type: str,
) -> dict:

    # Build and hash the audit record describing one observed file change.

    # A unique ID identifies this occurrence of a change.
    # It is stored in MongoDB before publication and reused on retry.
    event_id = str(uuid.uuid4())

    # Keep the event structure consistent with the shared audit-event schema.
    event = {
        "audit_id": event_id,
        "event_id": event_id,

        "timestamp": utc_now(),

        "actor": username,

        "auth": {
            "method": "file_monitor",
            "uid": uid,
        },

        "source": "local_system.file_monitor",

        "target": path,

        "previous_state": old,
        "current_state": new,

        "outcome": "observed",

        "integrity": {
            "record_hash": None,
            "previous_record_hash": None,
        },
    }

    # Calculate the event's initial integrity hash after all other fields exist.
    event["integrity"]["record_hash"] = (
        calculate_record_hash(event)
    )

    return event

# Coordinate snapshot comparison, durable event staging and message publication.

class FileMonitor:

    def __init__(
        self,
        publisher: AuditPublisher,
        collection,
        paths: list[str],
        interval: int = SCAN_INTERVAL_SECONDS,
    ):

        # Publisher sends events to the shared audit messaging infrastructure.
        self.publisher = publisher
        self.collection = collection

        # Normalize paths and remove duplicates while preserving their order.
        self.paths = list(dict.fromkeys(
            str(Path(p).absolute()) for p in paths
        ))

        self.interval = interval

    # Create an initial baseline only when one does not already exist. Existing
    # snapshots and pending events are deliberately preserved across restarts.

    def initialize_path(self, path: str) -> None:

        # Capture the state that future scans will use as their comparison baseline.
        snapshot = file_snapshot(path)

        self.collection.update_one(
            {"_id": path},
            {
                "$setOnInsert": {
                    "snapshot": snapshot,
                    "created_at": utc_now(),
                }
            },
            upsert=True,
        )

    async def initialize(self) -> None:
        # Ensure every monitored path has a persistent MongoDB baseline.

        for path in self.paths:

            # Run the synchronous MongoDB operation outside the event-loop thread.
            await asyncio.to_thread(
                self.initialize_path,
                path,
            )

        print(
            "File Monitor initialized using MongoDB state",
            flush=True,
        )

    # Persist the complete event before attempting publication. The conditional
# update prevents overwriting another pending event for the same monitored path.

    def stage_pending_event(
        self,
        path: str,
        event_type: str,
        event: dict,
        new_state: dict,
    ) -> None:

        # Only stage an event if this path does not already have one awaiting delivery.
        result = self.collection.update_one(
            {
                "_id": path,
                "pending_event": {"$exists": False},
            },
            {
                "$set": {
                    "pending_event": {
                        "event_type": event_type,
                        "event": event,
                        "new_state": new_state,
                        "created_at": utc_now(),
                    }
                }
            },
        )

        # A failed match indicates an existing pending event or a missing baseline.
        if result.matched_count != 1:
            raise RuntimeError(
                f"Could not stage pending event for {path}. "
                "Another monitor may be processing this path."
            )

    # Publish the staged event, then commit its new snapshot only after publication
# succeeds. If publishing raises, the pending record remains available for retry.

    async def publish_pending_event(
        self,
        path: str,
        pending: dict,
    ) -> None:

        # Reuse the stored event and its ID on retries; do not create a new event.
        event = pending["event"]
        event_type = pending["event_type"]

        # If publication fails, execution stops here and the pending event remains
        # in MongoDB for a later scan or process restart.
        await self.publisher.publish(
            event_type,
            event,
        )

        # Advance the baseline only after the publisher reports success. Match the
        # stored audit ID so this update cannot commit a different pending event.
        result = await asyncio.to_thread(
            self.collection.update_one,
            {
                "_id": path,
                "pending_event.event.audit_id": event["audit_id"],
            },
            {
                "$set": {
                    "snapshot": pending["new_state"],
                    "last_observed": utc_now(),
                },
                "$unset": {
                    "pending_event": "",
                },
            },
        )

        # Treat an unexpected update result as a failed commit rather than silently
        # discarding the pending event or assuming the baseline was advanced.
        if result.modified_count != 1:
            raise RuntimeError(
                f"Could not commit file-monitor state for {path}"
            )

        print(
            f"Published and committed {event_type}: {path}",
            flush=True,
        )

    # Perform one pass over all configured paths, prioritizing retries before
# inspecting current filesystem state.

    async def scan_once(self) -> None:
        # Check each monitored path and publish any newly detected change.

        for path in self.paths:

            # MongoDB access is synchronous, so move it off the event-loop thread.
            document = await asyncio.to_thread(
                self.collection.find_one,
                {"_id": path},
            )

            # Initialization should have created this baseline; missing state is
            # treated as an operational error rather than silently recreated here.
            if document is None:
                raise RuntimeError(
                    f"Missing MongoDB baseline for {path}"
                )

            # Always retry an existing pending event first. Do not compare a newer
            # filesystem state until the earlier event has been published/committed.
            pending = document.get("pending_event")

            if pending is not None:

                print(
                    f"Retrying pending file event: {path}",
                    flush=True,
                )

                await self.publish_pending_event(
                    path,
                    pending,
                )

                continue

            # The stored snapshot is the last state whose event (if any) was committed.
            old = document["snapshot"]

            # Hashing and filesystem inspection can block; run them in a worker thread.
            new = await asyncio.to_thread(
                file_snapshot,
                path,
            )

            # A failed inspection is reported once when first observed. Repeated
            # failures do not generate a new event on every scan.
            if new["status"] == "inspection_error":

                if old.get("status") == "inspection_error":
                    continue

                print(
                    f"Cannot inspect {path}: {new['error']}",
                    flush=True,
                )

                event_type = "file.inspection_error"

            else:

                # Ignore unchanged snapshots; otherwise classify the transition.
                event_type = classify_change(old, new)

                if event_type is None:
                    continue

            event = build_file_audit_event(
                path=path,
                old=old,
                new=new,
                event_type=event_type,
            )

            # Persist the event before publishing it. This ordering provides a
            # retry point if RabbitMQ is unavailable or publication fails.
            await asyncio.to_thread(
                self.stage_pending_event,
                path,
                event_type,
                event,
                new,
            )

            # Use the same staged data for the immediate publication attempt.
            pending = {
                "event_type": event_type,
                "event": event,
                "new_state": new,
            }

            await self.publish_pending_event(
                path,
                pending,
            )

    # Initialize persistent baselines, then scan continuously at the configured interval.

    async def run(self) -> None:
        # Initialize monitoring and run periodic scans until the task is stopped.

        await self.initialize()

        # This loop intentionally runs for the lifetime of the monitor task.
        while True:

            await self.scan_once()

            await asyncio.sleep(self.interval)


async def main() -> None:
    # Create dependencies, start the monitor and close resources on exit.

    # Require the broker URL from the container/runtime environment.
    rabbitmq_url = os.environ["RABBITMQ_URL"]

    # Obtain the configured MongoDB client and the collection used for monitor state.
    mongo_client = get_client()

    collection = mongo_client[
        MONGO_DATABASE
    ][STATE_COLLECTION]

    # The publisher manages the connection used to send file-monitor audit events.
    publisher = AuditPublisher(rabbitmq_url)

    try:

        # Establish the messaging connection before starting the monitoring loop.
        await publisher.connect()

        monitor = FileMonitor(
            publisher=publisher,
            collection=collection,
            paths=MONITORED_PATHS,
            interval=SCAN_INTERVAL_SECONDS,
        )

        await monitor.run()

    finally:

        # Close both external resources even if initialization or scanning fails.
        await publisher.close()
        mongo_client.close()


# Start the asynchronous monitor when this module is executed as a script.
if __name__ == "__main__":
    asyncio.run(main())
