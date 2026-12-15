
from functools import wraps
import json
import os

from aiohttp import web

from beacon.conf.conf_override import config
from beacon.auditing.context import (
    AuditContext,
    current_audit,
    current_handler,
)
from beacon.auditing.actions import SemanticActionResolver
from beacon.auditing.models import Outcome
from beacon.auditing.publisher import AuditPublisher
from beacon.auditing.integrity import (
                        calculate_record_hash,
                        verify_record_hash,
                    )


audit_publisher = AuditPublisher(
    rabbitmq_url=os.getenv(
        "RABBITMQ_URL",
        "amqp://audit_user:audit_password@rabbitmq:5672/",
    )
)


def get_response_error_message(result):
    """
    Extract an API error message without assuming every response
    body is valid JSON.
    """
    try:
        body = json.loads(result.body)

        return body.get("error", {}).get(
            "errorMessage",
            "HTTP request failed",
        )

    except (TypeError, ValueError, AttributeError):
        return "HTTP request failed"


def audit_trace(func):

    @wraps(func)
    async def wrapper_to_HTTP_get_and_post_handler(
        self,
        *args,
        **kwargs,
    ):

        audit = await AuditContext.from_handler(
            self,
            config,
        )

        self.audit = audit

        audit_token = current_audit.set(audit)
        handler_token = current_handler.set(self)

        try:
            # Resolve the semantic action.
            try:
                resolver = SemanticActionResolver(
                    uri_subpath=config.uri_subpath
                )

                action = resolver.resolve(
                    self.request.path,
                    outcome=Outcome.pending,
                )

                audit.record_semantic_action(action)

            except Exception as exc:
                self.LOG.warning(
                    "Could not resolve semantic action: %s",
                    exc,
                )

            # Record HTTP request execution.
            event_id = audit.add_execution_event(
                event="http_request",
                function=func.__name__,
            )

            status = "interrupted"

            try:
                result = await func(self, *args, **kwargs)

                audit.enrich_from_handler(
                    self,
                    config,
                )

                if isinstance(result, web.Response):

                    audit.capture_response(result)

                    if result.status < 400:
                        status = "completed"

                    elif result.status < 500:
                        audit.set_error(
                            error_type="APIError",
                            message=get_response_error_message(result),
                            stage=(
                                "validation"
                                if result.status == 400
                                else "authentication"
                            ),
                            expected=True,
                            http_status=result.status,
                        )

                        status = "rejected"

                    else:
                        audit.set_error(
                            error_type="APIError",
                            message=get_response_error_message(result),
                            stage="request_processing",
                            expected=False,
                            http_status=result.status,
                        )

                        status = "failed"

                audit.complete_execution_event(
                    event_id,
                    status="success",
                )

                return result

            except Exception as exc:

                audit.set_error(
                    error_type=type(exc).__name__,
                    message=str(exc),
                    stage="execution",
                )

                audit.complete_execution_event(
                    event_id,
                    status="failed",
                    error_type=type(exc).__name__,
                )

                status = "failed"

                raise

            finally:

                # Final enrichment.
                try:
                    audit.enrich_from_handler(
                        self,
                        config,
                    )

                except Exception as exc:
                    audit.set_error(
                        error_type=type(exc).__name__,
                        message=str(exc),
                        stage="execution",
                    )

                    status = "failed"

                    self.LOG.exception(
                        "Could not enrich audit record"
                    )

                # Finalize the audit record.
                audit.finalize(status=status)

                # The previous hash will eventually be supplied by
                # a sequential chain manager in the consumer.
                previous_record_hash = None

                # Set persistence state before hashing.
                audit.data.integrity.persistence_status = "pending"

                # Serialize the audit record exactly once.
                # This dictionary is both hashed and published.
                audit_payload = audit.serialize()

                # Ensure the integrity fields are present in the
                # serialized dictionary before calculating its hash.
                audit_payload.setdefault("integrity", {})

                audit_payload["integrity"][
                    "previous_record_hash"
                ] = previous_record_hash

                audit_payload["integrity"]["record_hash"] = None

                # Calculate the hash from the exact serialized payload.
                record_hash = calculate_record_hash(audit_payload)

                # Store the hash in the payload.
                audit_payload["integrity"]["record_hash"] = record_hash

                # Keep the in-memory model consistent with the payload.
                audit.data.integrity.previous_record_hash = (
                    previous_record_hash
                )

                audit.data.integrity.record_hash = record_hash

                self.LOG.info(
                    "Finalized audit record: %s",
                    audit.data.audit_id,
                )

                self.LOG.debug(
                    "Audit record hash: %s",
                    record_hash,
                )

                self.LOG.debug(
                    "Previous audit record hash: %s",
                    previous_record_hash,
                )

                # Publish the exact dictionary that was hashed.
                try:


                    integrity = audit_payload.get("integrity", {})

                    self.LOG.warning(
                        "API PUBLISH HASH audit_id=%s stored=%s calculated=%s verified=%s",
                        audit_payload.get("audit_id"),
                        integrity.get("record_hash"),
                        calculate_record_hash(audit_payload),
                        verify_record_hash(audit_payload),
                    )
                    await audit_publisher.publish(
                        event_type="api.audit",
                        payload=audit_payload,
                    )

                    self.LOG.info(
                        "Audit record published to RabbitMQ: %s",
                        audit.data.audit_id,
                    )

                except Exception:
                    self.LOG.exception(
                        "Failed to publish audit record: %s",
                        audit.data.audit_id,
                    )

                    # A durable outbox is needed to guarantee delivery.
                    # Do not modify the hashed payload after this point.

        finally:
            # Always restore ContextVars.
            current_handler.reset(handler_token)
            current_audit.reset(audit_token)

    return wrapper_to_HTTP_get_and_post_handler
