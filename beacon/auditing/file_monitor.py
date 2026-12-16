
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


uid = os.getuid()
username = pwd.getpwuid(uid).pw_name

MONITORED_PATHS = [
    "/beacon/conf/conf.py",
    "/beacon/conf/conf_default.py",
]

SCAN_INTERVAL_SECONDS = 5

MONGO_DATABASE = "beacon"
STATE_COLLECTION = "file_monitor_state"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def file_snapshot(path_string: str) -> dict[str, Any]:
    """Return a fingerprint without following the final symlink."""

    path = Path(path_string)

    try:
        info = path.lstat()

        if stat.S_ISLNK(info.st_mode):
            return {
                "status": "symlink",
                "target": os.readlink(path),
                "mode": stat.S_IMODE(info.st_mode),
                "uid": info.st_uid,
                "gid": info.st_gid,
            }

        if not stat.S_ISREG(info.st_mode):
            return {
                "status": "not_regular_file",
                "target": str(path),
                "mode": stat.S_IMODE(info.st_mode),
                "uid": info.st_uid,
                "gid": info.st_gid,
            }

        digest = hashlib.sha256()

        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(path, flags)

        try:
            opened_info = os.fstat(fd)

            if (
                opened_info.st_dev != info.st_dev
                or opened_info.st_ino != info.st_ino
                or not stat.S_ISREG(opened_info.st_mode)
            ):
                raise OSError("File changed while being inspected")

            with os.fdopen(fd, "rb", closefd=False) as file:
                for chunk in iter(
                    lambda: file.read(1024 * 1024), b""
                ):
                    digest.update(chunk)

            after = os.fstat(fd)

            if (
                after.st_size != opened_info.st_size
                or after.st_mtime_ns != opened_info.st_mtime_ns
                or after.st_ctime_ns != opened_info.st_ctime_ns
            ):
                raise OSError("File changed while being hashed")

        finally:
            os.close(fd)

        return {
            "status": "present",
            "sha256": digest.hexdigest(),
            "size": info.st_size,
            "mode": stat.S_IMODE(info.st_mode),
            "uid": info.st_uid,
            "gid": info.st_gid,
        }

    except FileNotFoundError:
        return {"status": "missing"}

    except (PermissionError, OSError) as exc:
        return {
            "status": "inspection_error",
            "error": type(exc).__name__,
        }


def classify_change(
    old: dict[str, Any],
    new: dict[str, Any],
) -> str | None:

    if old == new:
        return None

    old_status = old["status"]
    new_status = new["status"]

    if new_status == "inspection_error":
        return None

    if old_status == "inspection_error":
        return "file.observation_restored"

    if old_status == "missing" and new_status != "missing":
        return "file.created"

    if old_status != "missing" and new_status == "missing":
        return "file.deleted"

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

    # A unique ID identifies this occurrence of a change.
    # It is stored in MongoDB before publication and reused on retry.
    event_id = str(uuid.uuid4())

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

    event["integrity"]["record_hash"] = (
        calculate_record_hash(event)
    )

    return event

# Create class for instantiating auditing events for files modification

class FileMonitor:

    def __init__(
        self,
        publisher: AuditPublisher,
        collection,
        paths: list[str],
        interval: int = SCAN_INTERVAL_SECONDS,
    ):

        self.publisher = publisher
        self.collection = collection

        self.paths = list(dict.fromkeys(
            str(Path(p).absolute()) for p in paths
        ))

        self.interval = interval

    # Initialize mongoDB and update/insert record for the state of the modified files

    def initialize_path(self, path: str) -> None:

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

        for path in self.paths:

            await asyncio.to_thread(
                self.initialize_path,
                path,
            )

        print(
            "File Monitor initialized using MongoDB state",
            flush=True,
        )

    # Store an event that still needs to happen to record it until the event is finally published

    def stage_pending_event(
        self,
        path: str,
        event_type: str,
        event: dict,
        new_state: dict,
    ) -> None:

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

        if result.matched_count != 1:
            raise RuntimeError(
                f"Could not stage pending event for {path}. "
                "Another monitor may be processing this path."
            )

    # Publish a pending event and update the mongoDB record to new state

    async def publish_pending_event(
        self,
        path: str,
        pending: dict,
    ) -> None:

        event = pending["event"]
        event_type = pending["event_type"]

        # If publication fails, the pending event remains in MongoDB.
        await self.publisher.publish(
            event_type,
            event,
        )

        # Only advance the baseline after publication succeeds.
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

        if result.modified_count != 1:
            raise RuntimeError(
                f"Could not commit file-monitor state for {path}"
            )

        print(
            f"Published and committed {event_type}: {path}",
            flush=True,
        )

    # Scan file for a pending event

    async def scan_once(self) -> None:

        for path in self.paths:

            document = await asyncio.to_thread(
                self.collection.find_one,
                {"_id": path},
            )

            if document is None:
                raise RuntimeError(
                    f"Missing MongoDB baseline for {path}"
                )

            # Always retry an existing pending event first.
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

            old = document["snapshot"]

            new = await asyncio.to_thread(
                file_snapshot,
                path,
            )

            if new["status"] == "inspection_error":

                if old.get("status") == "inspection_error":
                    continue

                print(
                    f"Cannot inspect {path}: {new['error']}",
                    flush=True,
                )

                event_type = "file.inspection_error"

            else:

                event_type = classify_change(old, new)

                if event_type is None:
                    continue

            event = build_file_audit_event(
                path=path,
                old=old,
                new=new,
                event_type=event_type,
            )

            # Persist the event before publishing it.
            await asyncio.to_thread(
                self.stage_pending_event,
                path,
                event_type,
                event,
                new,
            )

            pending = {
                "event_type": event_type,
                "event": event,
                "new_state": new,
            }

            await self.publish_pending_event(
                path,
                pending,
            )

    # Initialize the file monitoring for auditing modified files

    async def run(self) -> None:

        await self.initialize()

        while True:

            await self.scan_once()

            await asyncio.sleep(self.interval)


async def main() -> None:

    rabbitmq_url = os.environ["RABBITMQ_URL"]

    mongo_client = get_client()

    collection = mongo_client[
        MONGO_DATABASE
    ][STATE_COLLECTION]

    publisher = AuditPublisher(rabbitmq_url)

    try:

        await publisher.connect()

        monitor = FileMonitor(
            publisher=publisher,
            collection=collection,
            paths=MONITORED_PATHS,
            interval=SCAN_INTERVAL_SECONDS,
        )

        await monitor.run()

    finally:

        await publisher.close()
        mongo_client.close()


if __name__ == "__main__":
    asyncio.run(main())
