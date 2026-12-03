import json
import logging
import os
import socket
from contextlib import asynccontextmanager

import psycopg
from fastapi import FastAPI, HTTPException, Response
from psycopg.rows import dict_row
from pydantic import BaseModel, Field
from redis import Redis

log = logging.getLogger("uvicorn.error")
cache = Redis(host="cache", decode_responses=True, socket_timeout=2)
GENERATION = "items:generation"


class Item(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = ""
    price: float = Field(ge=0, allow_inf_nan=False)


def connect():
    return psycopg.connect(
        host="db",
        dbname="items",
        user="items",
        password=os.environ["POSTGRES_PASSWORD"],
        connect_timeout=3,
        row_factory=dict_row,
    )


@asynccontextmanager
async def lifespan(_: FastAPI):
    handler = logging.FileHandler("/var/log/items/app.log")
    handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    log.addHandler(handler)
    try:
        with connect() as db:
            db.execute("SELECT pg_advisory_xact_lock(6001)")
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS items (
                    name VARCHAR(100) PRIMARY KEY,
                    description TEXT NOT NULL,
                    price DOUBLE PRECISION NOT NULL CHECK (price >= 0)
                )
                """
            )
        yield
    finally:
        log.removeHandler(handler)
        handler.close()


app = FastAPI(title="FastAPI with Docker", lifespan=lifespan)


@app.get("/")
def root():
    return {"message": "Hello from FastAPI in Docker!", "instance": socket.gethostname()}


@app.post("/items/", status_code=201)
def create_item(item: Item):
    try:
        with connect() as db:
            db.execute(
                "INSERT INTO items (name, description, price) VALUES (%s, %s, %s)",
                (item.name, item.description, item.price),
            )
    except psycopg.errors.UniqueViolation:
        raise HTTPException(400, "Item already exists") from None
    cache.incr(GENERATION)
    log.info("Created item")
    return {"message": f"Item {item.name} created"}


@app.get("/items/", response_model=list[Item])
def get_items(response: Response):
    generation = cache.get(GENERATION) or "0"
    key = f"items:all:{generation}"
    saved = cache.get(key)
    if saved is not None:
        response.headers["X-Cache"] = "HIT"
        return json.loads(saved)
    with connect() as db:
        items = db.execute(
            "SELECT name, description, price FROM items ORDER BY name"
        ).fetchall()
    cache.set(key, json.dumps(items), ex=30)
    response.headers["X-Cache"] = "MISS"
    return items
