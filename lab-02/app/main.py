from typing import Annotated

import psutil
from fastapi import FastAPI, Query, Response
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Gauge, generate_latest

from app.utils import add

app = FastAPI(title="SAST Demo")
registry = CollectorRegistry()
cpu = Gauge("demo_cpu_percent", "System CPU utilization", registry=registry)


@app.get("/")
def root():
    return {"message": "SAST Demo", "example_sum": add(2, 3)}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/cpu")
def cpu_usage(
    interval: Annotated[float, Query(ge=0, le=0.5)] = 0.1,
):
    percent = psutil.cpu_percent(interval=interval)
    cpu.set(percent)
    return {"cpu_percent": percent}


@app.get("/metrics")
def metrics():
    return Response(content=generate_latest(registry), media_type=CONTENT_TYPE_LATEST)
