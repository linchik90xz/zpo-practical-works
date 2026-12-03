import asyncio
import json
import os
from statistics import median
from time import perf_counter
from uuid import uuid4

import pika
from aiokafka import AIOKafkaConsumer, AIOKafkaProducer
from aiokafka.structs import TopicPartition

SAMPLES = 10
TOPIC = "broker-comparison"


async def kafka_latencies():
    broker = "kafka:29092"
    sender = AIOKafkaProducer(bootstrap_servers=broker, enable_idempotence=True)
    receiver = AIOKafkaConsumer(bootstrap_servers=broker, enable_auto_commit=False)
    partition = TopicPartition(TOPIC, 0)
    receiver.assign([partition])
    measurements = []
    try:
        await sender.start()
        await receiver.start()
        await receiver.seek_to_end()
        for index in range(SAMPLES + 1):
            payload = json.dumps({"event": str(uuid4()), "iteration": index}).encode()
            start = perf_counter()
            await sender.send_and_wait(TOPIC, payload, partition=0)
            record = await asyncio.wait_for(receiver.getone(partition), timeout=8)
            assert record.value == payload
            if index:
                measurements.append((perf_counter() - start) * 1000)
    finally:
        try:
            await receiver.stop()
        finally:
            await sender.stop()
    return measurements


def rabbit_latencies():
    auth = pika.PlainCredentials("lab", os.environ["RABBITMQ_DEFAULT_PASS"])
    connection = pika.BlockingConnection(
        pika.ConnectionParameters("rabbitmq", credentials=auth, blocked_connection_timeout=8)
    )
    channel = connection.channel()
    queue = channel.queue_declare(queue="lab-broker-comparison", durable=True).method.queue
    channel.confirm_delivery()
    measurements = []
    try:
        for index in range(SAMPLES + 1):
            payload = json.dumps({"event": str(uuid4()), "iteration": index}).encode()
            start = perf_counter()
            channel.basic_publish(
                exchange="", routing_key=queue, body=payload,
                properties=pika.BasicProperties(delivery_mode=2), mandatory=True,
            )
            method, _, message = channel.basic_get(queue=queue, auto_ack=False)
            assert method is not None and message == payload
            channel.basic_ack(delivery_tag=method.delivery_tag)
            if index:
                measurements.append((perf_counter() - start) * 1000)
    finally:
        connection.close()
    return measurements


if __name__ == "__main__":
    print(f"Kafka: {SAMPLES} events, median {median(asyncio.run(kafka_latencies())):.2f} ms")
    print(f"RabbitMQ: {SAMPLES} events, median {median(rabbit_latencies()):.2f} ms")
