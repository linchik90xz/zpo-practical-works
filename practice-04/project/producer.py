import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager

from aiokafka import AIOKafkaProducer
from aiokafka.errors import KafkaError
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

logger = logging.getLogger("uvicorn.error")


class Order(BaseModel):
    order_id: int = Field(gt=0)
    user_id: int = Field(gt=0)
    product: str = Field(min_length=1, max_length=180)
    quantity: int = Field(gt=0)


class Notification(BaseModel):
    user_id: int = Field(gt=0)
    message: str = Field(min_length=1, max_length=500)


class ErrorEvent(BaseModel):
    source: str = Field(min_length=1, max_length=80)
    message: str = Field(min_length=1, max_length=500)


@asynccontextmanager
async def lifespan(app: FastAPI):
    producer = AIOKafkaProducer(
        bootstrap_servers=os.environ["KAFKA_BOOTSTRAP"],
        value_serializer=lambda value: json.dumps(value).encode("utf-8"),
        enable_idempotence=True,
    )
    try:
        await producer.start()
        app.state.producer = producer
        yield
    finally:
        await producer.stop()


app = FastAPI(title="Kafka Producer", lifespan=lifespan)


async def publish(topic: str, event: BaseModel, request: Request):
    try:
        metadata = await asyncio.wait_for(
            request.app.state.producer.send_and_wait(topic, event.model_dump()),
            timeout=8,
        )
    except (KafkaError, asyncio.TimeoutError) as exc:
        logger.warning("Cannot confirm publication to %s: %s", topic, type(exc).__name__)
        raise HTTPException(503, "Kafka did not confirm publication") from None
    return {
        "status": "success",
        "topic": metadata.topic,
        "partition": metadata.partition,
        "offset": metadata.offset,
    }


@app.post("/orders/")
async def send_order(order: Order, request: Request):
    return await publish("orders", order, request)


@app.post("/notify/")
async def send_notification(notification: Notification, request: Request):
    return await publish("notifications", notification, request)


@app.post("/errors/")
async def send_error(error: ErrorEvent, request: Request):
    return await publish("errors", error, request)


@app.get("/health")
async def health():
    return {"status": "healthy"}
