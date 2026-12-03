"""Send a bounded synthetic workload to the lab's local port-forward."""
from collections import Counter
from datetime import datetime, timezone
from time import sleep
from urllib.error import HTTPError
from urllib.request import urlopen

BASE = "http://127.0.0.1:18084"


def request(route):
    try:
        with urlopen(BASE + route, timeout=5) as response:
            return response.status
    except HTTPError as error:
        with error:
            return error.code


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def main():
    assert request("/health") == 200
    # Establish a baseline long enough for multiple Prometheus scrapes.
    for _ in range(12):
        assert request("/") == 200
        sleep(1)
    print("Incident started:", utc(), flush=True)
    responses = Counter()
    for _ in range(36):
        responses[request("/crash")] += 1
        assert request("/cpu") == 200
        sleep(0.25)
    print("Incident ended:", utc())
    print("Synthetic crash responses:", dict(sorted(responses.items())))
    assert responses == {200: 24, 503: 12}


if __name__ == "__main__":
    main()
