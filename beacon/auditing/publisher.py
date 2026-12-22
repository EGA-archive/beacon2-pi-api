import asyncio
import json
from typing import Any

import aio_pika
from aio_pika import Message, DeliveryMode

from beacon.logs.logs import initialize_logger
from beacon.conf.conf_override import config


class AuditPublisher:
    # Publishes API and File Monitor audit events to the shared RabbitMQ
    # exchange. The consumer receives the routed messages from audit_queue.
    def __init__(
        self,
        rabbitmq_url: str,
        exchange_name: str = "audit_logs",
    ):
        # Keep the connection details so connect() can establish the
        # RabbitMQ connection lazily, when the first event is published.
        self.rabbitmq_url = rabbitmq_url
        self.exchange_name = exchange_name

        # These references are populated by connect() and cleared by close()
        # or when connection initialization fails.
        self._connection = None
        self._channel = None
        self._exchange = None

        # Protect connection initialization and shutdown.
        # The lock prevents concurrent callers from creating or closing the
        # same connection resources at the same time.
        self._lock = asyncio.Lock()
        self._initialized = False

        # Use the application's configured logging level.
        self.LOG = initialize_logger(config.level)

    async def connect(self):
        # Return immediately when a usable publisher has already been set up.
        if self._initialized:
            return

        # Recheck the state after acquiring the lock: another coroutine may
        # have completed initialization while this coroutine was waiting.
        async with self._lock:
            if self._initialized:
                return

            try:
                # Establish a robust connection. aio-pika can attempt to
                # recover the connection if RabbitMQ temporarily disconnects.
                self._connection = await aio_pika.connect_robust(
                    self.rabbitmq_url
                )

                # Enable publisher confirms so publish() can receive broker
                # confirmation, and raise when a mandatory message is returned.
                self._channel = await self._connection.channel(
                    publisher_confirms=True,
                    on_return_raises=True,
                )

                # Declare a durable topic exchange. Topic routing allows
                # consumers to subscribe to event families such as api.* and
                # file.* while keeping the exchange available across restarts.
                self._exchange = await self._channel.declare_exchange(
                    self.exchange_name,
                    aio_pika.ExchangeType.TOPIC,
                    durable=True,
                )

                # Declare the shared durable queue used by the audit consumer.
                queue = await self._channel.declare_queue(
                    "audit_queue",
                    durable=True,
                )

                # Route API audit events to the shared queue.
                await queue.bind(
                    exchange=self._exchange,
                    routing_key="api.*",
                )

                # Route File Monitor audit events to the same queue.
                await queue.bind(
                    exchange=self._exchange,
                    routing_key="file.*",
                )

                # Mark the publisher as ready only after all required
                # connection, exchange, queue, and binding steps succeed.
                self._initialized = True

                self.LOG.info(
                    "Audit publisher connected to RabbitMQ"
                )

            except Exception:
                # Log the initialization failure and release any partially
                # created connection resources before allowing the exception
                # to propagate to the caller.
                self.LOG.exception(
                    "Could not initialize audit publisher"
                )

                if self._connection is not None:
                    if not self._connection.is_closed:
                        await self._connection.close()

                # Reset all state so a later connect() call can retry cleanly.
                self._connection = None
                self._channel = None
                self._exchange = None
                self._initialized = False

                raise

    async def publish(
        self,
        event_type: str,
        payload: dict[str, Any],
    ):
        # Ensure the connection and routing infrastructure exist before
        # attempting to publish the event.
        await self.connect()

        # Do not publish if initialization did not leave a usable exchange.
        if not self._initialized or self._exchange is None:
            raise RuntimeError(
                "Audit publisher is not initialized"
            )

        # Wrap the event type and payload in the envelope expected by the
        # audit consumer. Reject NaN and Infinity because they are not valid
        # standard JSON values; preserve non-ASCII characters in UTF-8.
        message_body = json.dumps(
            {
                "event_type": event_type,
                "payload": payload,
            },
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")

        # Mark the message as persistent so RabbitMQ can retain it when the
        # durable queue and exchange are used. The audit ID is also attached
        # as the broker message ID to aid tracing and correlation.
        message = Message(
            body=message_body,
            content_type="application/json",
            content_encoding="utf-8",
            delivery_mode=DeliveryMode.PERSISTENT,
            message_id=str(payload.get("audit_id", "")),
        )

        try:
            # No global publish lock:
            # independent requests can publish concurrently.
            # Publisher confirms are enabled on the channel created above.
            confirmation = await self._exchange.publish(
                message=message,
                routing_key=event_type,
                mandatory=True,
            )

            # Record successful broker confirmation for troubleshooting.
            self.LOG.debug(
                "RabbitMQ confirmed audit publication: %s",
                payload.get("audit_id"),
            )

            return confirmation

        except Exception:
            # Log the event identifier with the failure, then propagate the
            # exception so the caller can apply its retry/error handling.
            self.LOG.exception(
                "Failed to publish audit event: %s",
                payload.get("audit_id"),
            )
            raise

    async def close(self):
        # Serialize shutdown with connection initialization.
        async with self._lock:
            if self._connection is not None:
                # Close the underlying connection only when it is still open.
                if not self._connection.is_closed:
                    await self._connection.close()

            # Clear references and readiness state so the publisher can be
            # initialized again if it is subsequently reused.
            self._connection = None
            self._channel = None
            self._exchange = None
            self._initialized = False
