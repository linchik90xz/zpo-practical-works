import os
import socket

import psycopg
from fastapi import FastAPI, HTTPException
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

app = FastAPI(title="FastAPI on Kubernetes")


class Item(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    price: float = Field(ge=0, allow_inf_nan=False)


def connect():
    return psycopg.connect(
        host="postgres",
        dbname="items",
        user="items",
        password=os.environ["POSTGRES_PASSWORD"],
        connect_timeout=3,
        row_factory=dict_row,
    )


@app.get("/")
def root():
    return {"message": "Hello from Kubernetes!", "pod": socket.gethostname()}


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.get("/version")
def version():
    return {"version": os.environ.get("APP_VERSION", "unknown")}


@app.post("/items/", status_code=201)
def create_item(item: Item):
    try:
        with connect() as db:
            db.execute(
                "INSERT INTO items (name, price) VALUES (%s, %s)",
                (item.name, item.price),
            )
    except psycopg.errors.UniqueViolation:
        raise HTTPException(400, "Item already exists") from None
    return item


@app.get("/items/{name}", response_model=Item)
def get_item(name: str):
    with connect() as db:
        item = db.execute(
            "SELECT name, price FROM items WHERE name = %s", (name,)
        ).fetchone()
    if item is None:
        raise HTTPException(404, "Item not found")
    return item
