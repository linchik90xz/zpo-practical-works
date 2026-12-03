import asyncio
import json
import logging
import os
from collections import deque
from contextlib import asynccontextmanager, suppress
from typing import Literal

from aiokafka import AIOKafkaConsumer
from aiokafka.errors import CommitFailedError
from fastapi import FastAPI, HTTPException, Request

TOPICS = ("orders", "notifications", "errors")
logger = logging.getLogger("uvicorn.error")


async def process(record, received):
    await asyncio.sleep(1)
    try:
        event = json.loads(record.value)
        if not isinstance(event, dict):
            raise ValueError("Expected a JSON object")
    except (ValueError, UnicodeError, TypeError):
        logger.warning("Skipped invalid record: %s/%d/%d", record.topic, record.partition, record.offset)
        return
    received[record.topic].append(event)
    logger.info("Processed %s partition=%d offset=%d", record.topic, record.partition, record.offset)


async def consume(consumer, received):
    while True:
        batch = await consumer.getmany(timeout_ms=1000, max_records=20)
        if not batch:
            continue
        tasks = [
            asyncio.create_task(process(record, received))
            for records in batch.values()
            for record in records
        ]
        await asyncio.gather(*tasks)
        offsets = {partition: records[-1].offset + 1 for partition, records in batch.items() if records}
        try:
            await consumer.commit(offsets)
        except CommitFailedError:
            logger.warning("Group membership changed before commit; events may be read again")


@asynccontextmanager
async def lifespan(app: FastAPI):
    consumer = AIOKafkaConsumer(
        *TOPICS,
        bootstrap_servers=os.environ["KAFKA_BOOTSTRAP"],
        group_id="practice-04",
        enable_auto_commit=False,
        auto_offset_reset="earliest",
    )
    task = None
    try:
        await consumer.start()
        app.state.received = {topic: deque(maxlen=200) for topic in TOPICS}
        task = asyncio.create_task(consume(consumer, app.state.received))
        app.state.task = task
        yield
    finally:
        try:
            if task is not None:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
        finally:
            await consumer.stop()


app = FastAPI(title="Kafka Consumer", lifespan=lifespan)


@app.get("/health")
async def health(request: Request):
    if request.app.state.task.done():
        raise HTTPException(503, "Kafka consumer is unavailable")
    return {"status": "healthy"}


@app.get("/{topic}/")
async def received(topic: Literal["orders", "notifications", "errors"], request: Request):
    messages = list(request.app.state.received[topic])
    return {topic: messages, "count": len(messages)}
