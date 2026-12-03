"""Run against a live Compose deployment through Nginx."""
import json
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

BASE = f"http://127.0.0.1:{os.environ.get('HTTP_PORT', '18086')}"
PATH = "/items/"
ITEM = {"name": "demo-" + uuid4().hex[:8], "description": "Test", "price": 19.9}


def request(path, payload=None):
    body = json.dumps(payload).encode() if payload is not None else None
    req = Request(BASE + path, data=body, headers={"Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=5) as response:
            return response.status, response.headers, json.load(response)
    except HTTPError as error:
        with error:
            return error.code, error.headers, json.load(error)


def main():
    assert request("/")[0] == 200
    assert request("/openapi.json")[0] == 200
    assert request(PATH)[0] == 200
    assert request(PATH)[1]["X-Cache"] == "HIT"
    assert request(PATH, ITEM)[0] == 201
    status, headers, items = request(PATH)
    assert status == 200 and headers["X-Cache"] == "MISS" and ITEM in items
    status, headers, items = request(PATH)
    assert status == 200 and headers["X-Cache"] == "HIT" and ITEM in items
    assert request(PATH, ITEM)[0] == 400
    print("Nginx -> FastAPI: HTTP 200, OpenAPI available")
    print("PostgreSQL: create HTTP 201, duplicate HTTP 400")
    print("Redis: existing HIT -> write -> MISS -> HIT with new item")
    print(f"Verified item: {ITEM['name']}")


if __name__ == "__main__":
    main()
