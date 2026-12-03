import logging
import os
from datetime import datetime, timedelta, timezone
from itertools import count
from typing import Annotated

import httpx
import jwt
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from pydantic import BaseModel, EmailStr, Field

from notify_service import Notification

app = FastAPI(title="User Service", version="1.0.0")
logger = logging.getLogger("uvicorn.error")
bearer = HTTPBearer(auto_error=False)
password_hash = PasswordHash.recommended()
dummy_hash = password_hash.hash("not-a-user-password")
users: dict[int, "User"] = {}
passwords: dict[int, str] = {}
user_ids = count(1)
issuer = "practice-03-user-service"
secret = os.environ.get("JWT_SECRET", "")
if len(secret.encode()) < 32:
    raise RuntimeError("Set JWT_SECRET to a randomly generated secret of at least 32 bytes")


class UserCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    age: int | None = Field(default=None, ge=0, le=130)


class User(UserCreate):
    id: int
    created_at: datetime
    is_active: bool = True


class Login(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128, repr=False)


class Signup(UserCreate):
    password: str = Field(min_length=8, max_length=128, repr=False)


class AccessToken(BaseModel):
    access_token: str
    token_type: str = "bearer"


def find_email(email: str) -> User | None:
    return next(
        (user for user in users.values() if user.email.casefold() == email.casefold()),
        None,
    )


def get_record(user_id: int) -> User:
    user = users.get(user_id)
    if user is None:
        raise HTTPException(404, "User not found")
    return user


def check_email(email: str, owner_id: int | None = None) -> None:
    existing = find_email(email)
    if existing is not None and existing.id != owner_id:
        raise HTTPException(400, "Email already registered")


def insert_user(data: UserCreate) -> User:
    check_email(data.email)
    user = User(
        id=next(user_ids),
        name=data.name,
        email=data.email,
        age=data.age,
        created_at=datetime.now(timezone.utc),
    )
    users[user.id] = user
    return user


async def notify(user: User) -> None:
    message = Notification(
        user_id=user.id,
        email=user.email,
        message=f"Welcome, {user.name}!",
    )
    try:
        async with httpx.AsyncClient(timeout=3) as client:
            response = await client.post(
                os.getenv("NOTIFY_URL", "http://127.0.0.1:8001/notify/"),
                json=message.model_dump(mode="json"),
            )
            response.raise_for_status()
    except httpx.HTTPError:
        logger.warning("Notification unavailable for user_id=%d", user.id)


def issue_token(user: User) -> AccessToken:
    now = datetime.now(timezone.utc)
    claims = {
        "sub": str(user.id),
        "iss": issuer,
        "iat": now,
        "exp": now + timedelta(minutes=30),
    }
    return AccessToken(access_token=jwt.encode(claims, secret, algorithm="HS256"))


def require_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> int:
    error = HTTPException(401, "Invalid or missing token", {"WWW-Authenticate": "Bearer"})
    if credentials is None:
        raise error
    try:
        claims = jwt.decode(
            credentials.credentials,
            secret,
            algorithms=["HS256"],
            issuer=issuer,
            options={"require": ["sub", "iss", "iat", "exp"]},
        )
        user_id = int(claims["sub"])
    except (jwt.InvalidTokenError, ValueError):
        raise error from None
    if user_id not in users or user_id not in passwords:
        raise error
    return user_id


def own_record(user_id: int, actor_id: int) -> User:
    user = get_record(user_id)
    if actor_id != user_id:
        raise HTTPException(403, "You can only modify your own user")
    return user


@app.get("/")
async def root():
    return {"message": "User Service is running!", "docs": "/docs"}


@app.get("/health")
async def health():
    return {"status": "healthy", "timestamp": datetime.now(timezone.utc)}


@app.post("/signup", status_code=201, response_model=AccessToken)
async def signup(data: Signup):
    hashed = password_hash.hash(data.password)
    user = insert_user(data)
    passwords[user.id] = hashed
    await notify(user)
    return issue_token(user)


@app.post("/login", response_model=AccessToken)
async def login(data: Login):
    user = find_email(data.email)
    stored = passwords.get(user.id) if user is not None else None
    valid = password_hash.verify(data.password, stored or dummy_hash)
    if user is None or stored is None or not valid:
        raise HTTPException(401, "Invalid credentials", {"WWW-Authenticate": "Bearer"})
    return issue_token(user)


@app.post("/users/", status_code=201, response_model=User)
async def create_user(data: UserCreate):
    user = insert_user(data)
    await notify(user)
    return user


@app.get("/users/", response_model=list[User])
async def list_users(
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
    min_age: Annotated[int | None, Query(ge=0, le=130)] = None,
):
    selected = [
        user for user in users.values()
        if min_age is None or (user.age is not None and user.age > min_age)
    ]
    return selected[skip:skip + limit]


@app.get("/users/{user_id}", response_model=User)
async def read_user(user_id: int):
    return get_record(user_id)


@app.put("/users/{user_id}", response_model=User)
async def update_user(
    user_id: int, data: UserCreate, actor_id: Annotated[int, Depends(require_user)]
):
    old = own_record(user_id, actor_id)
    check_email(data.email, owner_id=user_id)
    updated = old.model_copy(update=data.model_dump())
    users[user_id] = updated
    return updated


@app.delete("/users/{user_id}")
async def delete_user(user_id: int, actor_id: Annotated[int, Depends(require_user)]):
    own_record(user_id, actor_id)
    del users[user_id]
    passwords.pop(user_id, None)
    return {"message": f"User {user_id} deleted successfully"}


@app.get("/users/{user_id}/posts")
async def user_posts(user_id: int):
    get_record(user_id)
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            response = await client.get(
                os.getenv("POSTS_URL", "https://jsonplaceholder.typicode.com/posts"),
                params={"userId": user_id},
            )
            response.raise_for_status()
            posts = response.json()
            if not isinstance(posts, list):
                raise ValueError("Expected a list of posts")
            return posts
    except httpx.HTTPStatusError:
        raise HTTPException(502, "External posts API returned an error") from None
    except httpx.TimeoutException:
        raise HTTPException(504, "External posts API timed out") from None
    except (httpx.RequestError, ValueError):
        raise HTTPException(502, "External posts API unavailable") from None
