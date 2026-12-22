from functools import wraps
from inspect import iscoroutinefunction
from pathlib import Path

import yaml

from beacon.auditing.database.context import _CURRENT_AUDIT


# Location of the YAML file that defines the database connections used
# by the application, including whether each connection is enabled.
CONNECTIONS_CONFIG_PATH = Path(
    "/beacon/conf/connections/connections_conf.yml"
)


def get_enabled_connections():
    """
    Return the database connections enabled in connections_conf.yml.
    """

    # Load the connection configuration as UTF-8 YAML. Treat an empty
    # configuration file as an empty mapping so iteration remains safe.
    with CONNECTIONS_CONFIG_PATH.open(
        "r",
        encoding="utf-8"
    ) as file:
        config = yaml.safe_load(file) or {}

    # Include only entries whose settings are mappings and whose
    # connection_enabled flag is explicitly set to True. Sorting makes
    # the resulting list deterministic.
    return sorted(
        name
        for name, settings in config.items()
        if isinstance(settings, dict)
        and settings.get("connection_enabled") is True
    )


def audit_database(func):
    """
    Propagate the audit context to database operations
    and capture the configured database connections.
    """

    # Record the enabled connection names on the current audit object.
    # This helper is shared by the synchronous and asynchronous wrappers.
    def update_connections(audit):

        connections = get_enabled_connections()

        audit.record_database_connections(connections)

    # Select a wrapper that preserves the execution model of the decorated
    # function: coroutine functions remain asynchronous, while ordinary
    # functions use the synchronous wrapper below.
    if iscoroutinefunction(func):

        @wraps(func)
        async def async_wrapper(self, *args, **kwargs):
            # When auditing is disabled, call the original coroutine
            # directly without setting or updating an audit context.
            if not self.audit_enabled:
                return await func(self, *args, **kwargs)

            # The handler may not have an audit object. In that case,
            # preserve the original operation and skip audit propagation.
            audit = getattr(self, "audit", None)

            if audit is None:
                return await func(self, *args, **kwargs)

            # Store the audit object in the context variable so database
            # instrumentation executed within this call can access it.
            # Keep the returned token to restore the previous context.
            token = _CURRENT_AUDIT.set(audit)

            try:
                # Capture the currently enabled database connections before
                # invoking the decorated asynchronous operation.
                update_connections(audit)

                return await func(self, *args, **kwargs)

            finally:
                # Restore the context even if connection recording or the
                # decorated operation raises an exception.
                _CURRENT_AUDIT.reset(token)

        return async_wrapper

    @wraps(func)
    def sync_wrapper(self, *args, **kwargs):

        # Bypass all audit-context work when auditing is disabled.
        if not self.audit_enabled:
            return func(self, *args, **kwargs)

        # If no audit object is attached to the handler, execute the
        # original synchronous function without propagating a context.
        audit = getattr(self, "audit", None)

        if audit is None:
            return func(self, *args, **kwargs)

        # Make the audit object available to database instrumentation
        # for the duration of this synchronous call.
        token = _CURRENT_AUDIT.set(audit)

        try:
            # Record the enabled database connections before executing
            # the decorated synchronous operation.
            update_connections(audit)

            return func(self, *args, **kwargs)

        finally:
            # Restore the prior context on both success and failure.
            _CURRENT_AUDIT.reset(token)

    return sync_wrapper
