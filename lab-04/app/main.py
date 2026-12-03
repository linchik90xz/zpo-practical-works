import json
import logging
from datetime import datetime, timezone
from itertools import count
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from starlette.responses import Response

app = FastAPI(title="Incident Investigation Lab")
logger = logging.getLogger("lab.requests")
handler = logging.StreamHandler()
handler.setFormatter(logging.Formatter("%(message)s"))
logger.addHandler(handler)
logger.setLevel(logging.INFO)
logger.propagate = False
calls = count(1)
requests = Counter(
    "lab_http_requests_total", "HTTP requests", ["method", "route", "status"],
)
latency = Histogram("lab_http_request_duration_seconds", "HTTP latency", ["route"])


@app.middleware("http")
async def observe(request: Request, call_next):
    started = perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        route = getattr(request.scope.get("route"), "path", "<unmatched>")
        if route not in {"/metrics", "/health"}:
            duration = perf_counter() - started
            requests.labels(request.method, route, str(status)).inc()
            latency.labels(route).observe(duration)
            event = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "level": "ERROR" if status >= 500 else "WARNING" if status >= 400 else "INFO",
                "message": "Request completed",
                "request_id": uuid4().hex,
                "method": request.method,
                "path": route,
                "status_code": status,
                "duration_seconds": round(duration, 6),
            }
            if route == "/crash" and status == 503:
                event["reason"] = "simulated_dependency_unavailable"
            logger.log(
                logging.ERROR if status >= 500 else logging.INFO,
                json.dumps(event, separators=(",", ":")),
            )


@app.get("/")
def home():
    return {"message": "Incident investigation lab"}


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.get("/cpu")
def cpu():
    checksum = sum(value * value for value in range(150_000))
    return {"status": "ok", "checksum": checksum}


@app.get("/crash")
def crash():
    if next(calls) % 3 == 0:
        raise HTTPException(503, "Simulated dependency unavailable")
    return {"status": "ok"}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
