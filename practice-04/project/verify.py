import json
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen

PRODUCER = "http://127.0.0.1:8000"
CONSUMER = "http://127.0.0.1:8001"


def request(base, path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"Content-Type": "application/json"} if data else {}
    with urlopen(Request(base + path, data=data, headers=headers), timeout=12) as response:
        return json.load(response)


def wait_until(check, description, timeout=40):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            result = check()
            if result:
                return result
        except OSError:
            pass
        time.sleep(0.25)
    raise RuntimeError(f"Timed out waiting for {description}")


def verify():
    for base in (PRODUCER, CONSUMER):
        wait_until(lambda: request(base, "/health")["status"] == "healthy", base)

    run_id = time.time_ns() // 1_000_000
    samples = [
        ("/orders/", "orders", {"order_id": run_id + i, "user_id": 100, "product": "Laptop", "quantity": 1})
        for i in range(4)
    ]
    samples.extend([
        ("/notify/", "notifications", {"user_id": 100, "message": f"Order ready {run_id}"}),
        ("/errors/", "errors", {"source": "demo", "message": f"Test error {run_id}"}),
    ])

    def send(sample):
        path, topic, body = sample
        metadata = request(PRODUCER, path, body)
        assert metadata["status"] == "success" and metadata["topic"] == topic
        return metadata

    start = time.monotonic()
    with ThreadPoolExecutor(max_workers=len(samples)) as pool:
        results = list(pool.map(send, samples))
    for (path, _, _), metadata in zip(samples, results):
        print(f"POST {path} -> {metadata['topic']}, partition={metadata['partition']}, offset={metadata['offset']}")

    def all_received():
        received = {topic: request(CONSUMER, f"/{topic}/")[topic] for topic in ("orders", "notifications", "errors")}
        return all(body in received[topic] for _, topic, body in samples)

    wait_until(all_received, "all six messages")
    print("GET orders, notifications, errors: all six messages received")
    print(f"Elapsed for six messages: {time.monotonic() - start:.2f}s")


if __name__ == "__main__":
    verify()
