import threading

from pymongo.monitoring import CommandListener

from beacon.auditing.database.context import _CURRENT_AUDIT
from beacon.auditing.database.fingerprints import query_fingerprint


class MongoAuditListener(CommandListener):
    # Observes MongoDB command-monitoring callbacks and adds database
    # operation details to the audit context active when each command starts.

    # Operations for which the listener attempts to determine how many
    # records MongoDB returned. Other commands are recorded without a count.
    READ_OPERATIONS = {
        "find",
        "aggregate",
        "getMore",
        "count",
        "distinct"
    }

    def __init__(self):
        # Keep command metadata between the started callback and its matching
        # succeeded or failed callback. Entries are removed when completed.
        self._pending = {}

        # Protect the pending-command dictionary because monitoring callbacks
        # may be invoked from different threads.
        self._lock = threading.Lock()

    @staticmethod
    def _get_collection(command_name, command):
        # For commands whose name identifies the collection field, retrieve
        # that field from the command document.
        value = command.get(command_name)

        # Collection names are expected to be strings; return None for
        # commands that do not expose a string collection value here.
        if isinstance(value, str):
            return value

        return None

    @staticmethod
    def _get_records_returned(reply):
        # A reply that is not a dictionary cannot be inspected for a result
        # batch or a top-level count.
        if not isinstance(reply, dict):
            return None

        # MongoDB cursor responses may contain the initial batch or a later
        # batch. Add the sizes of any batch lists present in the reply.
        count = 0

        for key in ("firstBatch", "nextBatch"):

            batch = reply.get("cursor", {}).get(key)

            if isinstance(batch, list):
                count += len(batch)

        # Prefer the count calculated from cursor batches when non-zero.
        if count:
            return count

        # Some command replies expose their result count in the "n" field.
        return reply.get("n")

    @staticmethod
    def _get_error_type(failure):
        # For Python exceptions, use the exception class name as the error
        # type recorded in the audit event.
        if isinstance(failure, Exception):
            return type(failure).__name__

        # MongoDB command failure documents may provide a more specific
        # server-side error name in codeName.
        if isinstance(failure, dict):
            return failure.get("codeName") or "MongoDBError"

        # Use a generic label when the failure has another representation.
        return "MongoDBError"

    @staticmethod
    def _get_status(failure):
        # Classify timeout exceptions separately; other failures are recorded
        # with the general failed status.
        error_name = (
            type(failure).__name__
            if isinstance(failure, Exception)
            else ""
        )

        if "Timeout" in error_name:
            return "timeout"

        return "failed"

    def started(self, event):
        # Read the audit context associated with the current execution.
        # Commands without an active audit context are intentionally ignored.
        audit = _CURRENT_AUDIT.get()

        if audit is None:
            return

        # Ignore MongoDB internal connection and authentication commands.
        if event.command_name in {
            "hello",
            "isMaster",
            "saslStart",
            "saslContinue",
            "authenticate",
            "getnonce",
            "ping"
        }:
            return

        # Pair this start callback with its completion callback using the
        # current thread identifier and PyMongo request identifier.
        thread_id = threading.get_ident()

        key = (
            thread_id,
            event.request_id
        )

        # Capture the command details now, while the original command and
        # current audit context are available.
        command = event.command

        operation = event.command_name

        # Extract the collection name when the command exposes one.
        collection = self._get_collection(
            operation,
            command
        )

        # Store a fingerprint rather than the raw query command, avoiding
        # retention of the full query document in this audit metadata.
        fingerprint = query_fingerprint(command)

        # Save the metadata until succeeded() or failed() is called.
        with self._lock:

            self._pending[key] = {
                "audit": audit,
                "connection": str(event.connection_id),
                "operation": operation,
                "collection": collection,
                "query_fingerprint": fingerprint,
                "database": event.database_name,
            }

    def succeeded(self, event):
        # Forward successful command completion to the shared completion
        # handler with a success status and no failure details.
        self._complete(
            event,
            status="success",
            failure=None
        )

    def failed(self, event):
        # Classify the failure and forward the event to the same completion
        # handler used for successful commands.
        self._complete(
            event,
            status=self._get_status(event.failure),
            failure=event.failure
        )

    def _complete(
        self,
        event,
        status,
        failure
    ):
        # Reconstruct the key used by started() to locate this command's
        # saved metadata.
        thread_id = threading.get_ident()

        key = (
            thread_id,
            event.request_id
        )

        # Retrieve and remove the pending entry atomically so it is not
        # processed more than once.
        with self._lock:
            operation_data = self._pending.pop(
                key,
                None
            )

        # If no matching start event was recorded, there is nothing to add
        # to an audit context.
        if operation_data is None:
            return

        # Convert PyMongo's duration from microseconds to milliseconds and
        # round the recorded value to two decimal places.
        duration_ms = round(
            event.duration_micros / 1000,
            2
        )

        # Retrieve the MongoDB response when the monitoring event provides it.
        reply = getattr(event, "reply", None)

        # Only collect returned-record counts for successful read operations.
        # Failed operations and non-read commands retain a None count.
        records_returned = None

        if (
            status == "success"
            and operation_data["operation"] in self.READ_OPERATIONS
        ):
            records_returned = self._get_records_returned(
                reply
            )

        # Assemble the database operation entry using the metadata captured
        # at command start and the outcome details available at completion.
        operation = {
            "connection": operation_data["connection"],
            "operation": operation_data["operation"],
            "database": operation_data["database"],
            "collection": operation_data["collection"],
            "query_fingerprint": operation_data["query_fingerprint"],
            "status": status,
            "duration_ms": duration_ms,
            "records_returned": records_returned,
            "retry_count": 0,
            "error_type": (
                self._get_error_type(failure)
                if failure is not None
                else None
            )
        }

        # Attach the completed database operation to the audit context that
        # was captured when the MongoDB command started.
        operation_data["audit"].record_database_operation(
            operation
        )

    def close(self):
        # Discard any command metadata that has not yet received a completion
        # callback, then leave the listener ready for disposal or reuse.
        with self._lock:
            self._pending.clear()


# Shared listener instance intended for registration with PyMongo monitoring.
MONGO_AUDIT_LISTENER = MongoAuditListener()
