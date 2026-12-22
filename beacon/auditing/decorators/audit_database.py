
from functools import wraps
from inspect import iscoroutinefunction
from pathlib import Path

import yaml

from beacon.auditing.database.context import _CURRENT_AUDIT


CONNECTIONS_CONFIG_PATH = Path(
    "/beacon/conf/connections/connections_conf.yml"
)


def get_enabled_connections():
    """
    Return the database connections enabled in connections_conf.yml.
    """

    with CONNECTIONS_CONFIG_PATH.open(
        "r",
        encoding="utf-8"
    ) as file:
        config = yaml.safe_load(file) or {}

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

    def update_connections(audit):

        connections = get_enabled_connections()

        audit.record_database_connections(connections)

    if iscoroutinefunction(func):

        @wraps(func)
        async def async_wrapper(self, *args, **kwargs):
            if not self.audit_enabled:
                return await func(self, *args, **kwargs)

            audit = getattr(self, "audit", None)

            if audit is None:
                return await func(self, *args, **kwargs)

            token = _CURRENT_AUDIT.set(audit)

            try:
                update_connections(audit)

                return await func(self, *args, **kwargs)

            finally:
                _CURRENT_AUDIT.reset(token)

        return async_wrapper

    @wraps(func)
    def sync_wrapper(self, *args, **kwargs):

        if not self.audit_enabled:
            return func(self, *args, **kwargs)

        audit = getattr(self, "audit", None)

        if audit is None:
            return func(self, *args, **kwargs)

        token = _CURRENT_AUDIT.set(audit)

        try:
            update_connections(audit)

            return func(self, *args, **kwargs)

        finally:
            _CURRENT_AUDIT.reset(token)

    return sync_wrapper
