
import inspect
from functools import wraps

from beacon.auditing.context import current_audit, current_handler
from beacon.auditing.actions import SemanticActionResolver
from beacon.auditing.models import Outcome


GRANULARITY_RANK = {
    "record": 0,
    "count": 1,
    "boolean": 2,
}


def audit_authorization(func):
    """
    Automatically captures dataset authorization decisions
    and records them in the current audit context.

    Supports:
        - Successful authorization.
        - Dataset authorization failures (403).
        - Authentication failures (401), when this function
          is actually reached.
        - Requested and effective granularity.
        - Semantic authorization actions.

    The original function's return value and exceptions are
    preserved.
    """

    signature = inspect.signature(func)

    @wraps(func)
    async def wrapper(self, *args, **kwargs):
        if not kwargs.get("audit_enabled", False):
            return await func(self, *args, **kwargs)

        # Retrieve the current audit context.
        audit = current_audit.get()

        # Recover function arguments.
        bound = signature.bind_partial(
            self,
            *args,
            **kwargs
        )

        requested_datasets = (
            bound.arguments.get("requested_datasets") or []
        )

        requested_ids = set(requested_datasets)

        # Retrieve requested granularity from the HTTP handler.
        handler = current_handler.get()
        requested_granularity = None

        if handler:
            requested_granularity = (
                handler.request_attributes
                .qparams.query.requestedGranularity
            )

        # Execute the original authorization function.
        try:
            result = await func(self, *args, **kwargs)

        except Exception as exc:

            # Identify HTTP authentication/authorization failures.
            status = (
                getattr(exc, "status", None)
                or getattr(exc, "status_code", None)
            )

            if audit is not None and status in (401, 403):

                reason = (
                    "authentication_required"
                    if status == 401
                    else "permission_denied"
                )

                # Record the requested datasets as rejected.
                decisions = [
                    {
                        "dataset": dataset,
                        "security_level": None,
                        "allowed": False,
                        "requested_granularity": requested_granularity,
                        "allowed_granularity": None,
                        "effective_granularity": None,
                        "reason": reason,
                    }
                    for dataset in sorted(requested_ids)
                ]

                audit.update_authorization(
                    requested_datasets=sorted(requested_ids),
                    authorized_datasets=[],
                    decisions=decisions
                )

                audit.record_semantic_action(
                    SemanticActionResolver.resolve_event(
                        "authorization.denied",
                        outcome=Outcome.denied,
                        reason=reason,
                    )
                )

            # Preserve the original exception and HTTP response.
            raise

        # No audit context: preserve normal application behaviour.
        if audit is None:
            return result

        # Retrieve authorized datasets.
        authorized_datasets = result or []

        authorized_ids = {
            dataset.dataset
            for dataset in authorized_datasets
        }

        rejected_ids = requested_ids - authorized_ids

        decisions = []

        # Record decisions for authorized datasets.
        for dataset in authorized_datasets:

            effective_granularity = None

            if requested_granularity is not None:
                effective_granularity = max(
                    requested_granularity,
                    dataset.granularity,
                    key=lambda value: GRANULARITY_RANK[value],
                )

            decisions.append({
                "dataset": dataset.dataset,
                "security_level": dataset.security_level,
                "allowed": True,
                "requested_granularity": requested_granularity,
                "allowed_granularity": dataset.granularity,
                "effective_granularity": effective_granularity,
                "reason": "permission_granted",
            })

        # Record decisions for rejected datasets.
        for dataset in sorted(rejected_ids):

            decisions.append({
                "dataset": dataset,
                "security_level": None,
                "allowed": False,
                "requested_granularity": requested_granularity,
                "allowed_granularity": None,
                "effective_granularity": None,
                "reason": "not_authorized",
            })

        # Enrich the audit authorization section.
        audit.update_authorization(
            requested_datasets=sorted(requested_ids),
            authorized_datasets=sorted(authorized_ids),
            decisions=decisions
        )

        # Record successful authorization.
        if authorized_ids:
            audit.record_semantic_action(
                SemanticActionResolver.resolve_event(
                    "authorization.granted",
                    outcome=Outcome.success
                )
            )

        # Record denied authorization.
        if rejected_ids:
            audit.record_semantic_action(
                SemanticActionResolver.resolve_event(
                    "authorization.denied",
                    outcome=Outcome.denied,
                    reason=(
                        "One or more requested datasets "
                        "are not authorized for access."
                    ),
                )
            )

        # Preserve the original return value.
        return result

    return wrapper
