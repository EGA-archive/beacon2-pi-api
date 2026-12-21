
import asyncio
import json
from typing import Any

import aio_pika
from aio_pika import Message, DeliveryMode

from beacon.logs.logs import initialize_logger
from beacon.conf.conf_override import config


class AuditPublisher:
    def __init__(
        self,
        rabbitmq_url: str,
        exchange_name: str = "audit_logs",
    ):
        self.rabbitmq_url = rabbitmq_url
        self.exchange_name = exchange_name

        self._connection = None
        self._channel = None
        self._exchange = None

        # Protect connection initialization and shutdown.
        self._lock = asyncio.Lock()
        self._initialized = False

        self.LOG = initialize_logger(config.level)

    async def connect(self):
        if self._initialized:
            return

        async with self._lock:
            if self._initialized:
                return

            try:
                self._connection = await aio_pika.connect_robust(
                    self.rabbitmq_url
                )

                self._channel = await self._connection.channel(
                    publisher_confirms=True,
                    on_return_raises=True,
                )

                self._exchange = await self._channel.declare_exchange(
                    self.exchange_name,
                    aio_pika.ExchangeType.TOPIC,
                    durable=True,
                )

                queue = await self._channel.declare_queue(
                    "audit_queue",
                    durable=True,
                )

                await queue.bind(
                    exchange=self._exchange,
                    routing_key="api.*",
                )

                await queue.bind(
                    exchange=self._exchange,
                    routing_key="file.*",
                )

                self._initialized = True

                self.LOG.info(
                    "Audit publisher connected to RabbitMQ"
                )

            except Exception:
                self.LOG.exception(
                    "Could not initialize audit publisher"
                )

                if self._connection is not None:
                    if not self._connection.is_closed:
                        await self._connection.close()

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
        await self.connect()

        if not self._initialized or self._exchange is None:
            raise RuntimeError(
                "Audit publisher is not initialized"
            )

        message_body = json.dumps(
            {
                "event_type": event_type,
                "payload": payload,
            },
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")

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
            confirmation = await self._exchange.publish(
                message=message,
                routing_key=event_type,
                mandatory=True,
            )

            self.LOG.debug(
                "RabbitMQ confirmed audit publication: %s",
                payload.get("audit_id"),
            )

            return confirmation

        except Exception:
            self.LOG.exception(
                "Failed to publish audit event: %s",
                payload.get("audit_id"),
            )
            raise

    async def close(self):
        async with self._lock:
            if self._connection is not None:
                if not self._connection.is_closed:
                    await self._connection.close()

            self._connection = None
            self._channel = None
            self._exchange = None
            self._initialized = False
