import logging
import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Lock
from typing import Annotated, Literal
from uuid import uuid4

from dotenv import dotenv_values
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from jose import JWTError, jwt
from pwdlib import PasswordHash
from pydantic import BaseModel, EmailStr, Field

log = logging.getLogger("jwt_lab.audit")
hasher = PasswordHash.recommended()
ISSUER = "jwt-lab"
AUDIENCE = "jwt-lab-api"
ALGORITHM = "HS256"
Password = Annotated[str, Field(min_length=12, max_length=128)]
Username = Annotated[str, Field(min_length=3, max_length=40, pattern=r"^[a-zA-Z0-9_-]+$")]


class Login(BaseModel):
    username: Username
    password: Password


class Registration(Login):
    email: EmailStr
    role: Literal["user", "admin"] = "user"


class Refresh(BaseModel):
    refresh_token: Annotated[str, Field(min_length=1, max_length=4096)]


class PasswordChange(BaseModel):
    current_password: Password
    new_password: Password


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"


@dataclass
class User:
    username: str
    email: str
    password_hash: str
    role: str = "user"
    epoch: int = 0


def unauthorized():
    return HTTPException(401, "Invalid credentials", {"WWW-Authenticate": "Bearer"})


def create_app(env_file: str | Path = ".env") -> FastAPI:
    path = Path(env_file)
    if not path.is_file():
        raise RuntimeError("A private .env file is required")
    settings = dotenv_values(path) | dict(os.environ)
    secret = settings.get("SECRET_KEY") or ""
    if len(secret.encode()) < 32:
        raise RuntimeError("SECRET_KEY must contain at least 32 bytes")
    access_minutes = int(settings.get("ACCESS_TOKEN_EXPIRE_MINUTES") or "15")
    if not 1 <= access_minutes <= 60:
        raise RuntimeError("ACCESS_TOKEN_EXPIRE_MINUTES must be 1..60")

    users: dict[str, User] = {}
    active_refresh: dict[str, tuple[str, int]] = {}
    lock = Lock()
    dummy_hash = hasher.hash(uuid4().hex)
    app = FastAPI(title="JWT Protected Microservice")
    bearer = OAuth2PasswordBearer(tokenUrl="token", auto_error=False)
    trusted_origin = settings.get("TRUSTED_ORIGIN") or "http://127.0.0.1:8000"

    admin_username = settings.get("ADMIN_USERNAME")
    admin_password = settings.get("ADMIN_PASSWORD")
    if admin_username or admin_password:
        admin = Registration(
            username=admin_username, password=admin_password,
            email="admin@example.org", role="admin",
        )
        users[admin.username] = User(
            admin.username, admin.email, hasher.hash(admin.password), "admin"
        )

    @app.middleware("http")
    async def check_origin(request: Request, call_next):
        origin = request.headers.get("origin")
        if request.method in {"POST", "PUT", "PATCH", "DELETE"} and origin:
            if origin != trusted_origin:
                from fastapi.responses import JSONResponse

                return JSONResponse({"detail": "Origin refused"}, status_code=403)
        return await call_next(request)

    def issue(user: User, deadline: int | None = None) -> TokenPair:
        now = datetime.now(timezone.utc)
        current = int(now.timestamp())
        exp_refresh = deadline or int((now + timedelta(days=7)).timestamp())
        for jti, (_, expiry) in list(active_refresh.items()):
            if expiry <= current:
                del active_refresh[jti]
        common = {
            "sub": user.username, "ver": user.epoch, "iat": current,
            "iss": ISSUER, "aud": AUDIENCE,
        }
        jti = uuid4().hex
        access = jwt.encode(
            common | {"type": "access", "jti": uuid4().hex,
                      "exp": min(current + access_minutes * 60, exp_refresh)},
            secret, algorithm=ALGORITHM,
        )
        refresh = jwt.encode(
            common | {"type": "refresh", "jti": jti, "exp": exp_refresh},
            secret, algorithm=ALGORITHM,
        )
        active_refresh[jti] = (user.username, exp_refresh)
        return TokenPair(access_token=access, refresh_token=refresh)

    def identify(token: str | None, kind: str):
        if token is None:
            raise unauthorized()
        try:
            claims = jwt.decode(
                token, secret, algorithms=[ALGORITHM], issuer=ISSUER, audience=AUDIENCE,
                options={
                    "require_exp": True, "require_sub": True, "require_jti": True,
                    "require_iat": True, "require_iss": True, "require_aud": True,
                },
            )
        except JWTError as error:
            raise unauthorized() from error
        user = users.get(claims["sub"])
        if (
            user is None or claims.get("type") != kind or claims.get("ver") != user.epoch
            or claims["exp"] <= int(datetime.now(timezone.utc).timestamp())
        ):
            raise unauthorized()
        return user, claims

    def revoke_all(user: User):
        user.epoch += 1
        for jti, (owner, _) in list(active_refresh.items()):
            if owner == user.username:
                del active_refresh[jti]

    def login(username: str, password: str):
        with lock:
            user = users.get(username)
            valid = len(password) <= 128 and hasher.verify(
                password, user.password_hash if user else dummy_hash,
            )
            if not user or not valid:
                log.info("login result=denied")
                raise unauthorized()
            log.info("login result=accepted")
            return issue(user)

    @app.get("/")
    @app.get("/public-info")
    def public_info():
        return {"message": "Public information"}

    @app.post("/register", status_code=201)
    def register(data: Registration, auth: Annotated[str | None, Depends(bearer)]):
        with lock:
            if data.role == "admin":
                if not auth or identify(auth, "access")[0].role != "admin":
                    raise HTTPException(403, "Administrator role required")
            if data.username in users:
                raise HTTPException(409, "Username already exists")
            users[data.username] = User(
                data.username, data.email, hasher.hash(data.password), data.role
            )
            return {"username": data.username, "role": data.role}

    @app.post("/token", response_model=TokenPair)
    def token(form: Annotated[OAuth2PasswordRequestForm, Depends()]):
        return login(form.username, form.password)

    @app.post("/token/custom", response_model=TokenPair)
    def token_custom(data: Login):
        return login(data.username, data.password)

    @app.post("/refresh", response_model=TokenPair)
    def refresh(data: Refresh):
        with lock:
            user, claims = identify(data.refresh_token, "refresh")
            if active_refresh.pop(claims["jti"], None) is None:
                raise unauthorized()
            return issue(user, claims["exp"])

    @app.post("/logout")
    def logout(data: Refresh):
        with lock:
            _, claims = identify(data.refresh_token, "refresh")
            if active_refresh.pop(claims["jti"], None) is None:
                raise unauthorized()
            return {"message": "Refresh token revoked"}

    @app.get("/protected")
    def protected(auth: Annotated[str | None, Depends(bearer)]):
        with lock:
            user, _ = identify(auth, "access")
            return {"username": user.username, "email": user.email, "role": user.role}

    @app.get("/protected/admin")
    def admin_only(auth: Annotated[str | None, Depends(bearer)]):
        with lock:
            user, _ = identify(auth, "access")
            if user.role != "admin":
                raise HTTPException(403, "Administrator role required")
            return {"message": "Admin panel"}

    @app.post("/token/revoke-all")
    def revoke(auth: Annotated[str | None, Depends(bearer)]):
        with lock:
            user, _ = identify(auth, "access")
            revoke_all(user)
            return {"message": "All sessions revoked"}

    @app.post("/password/change")
    def change_password(data: PasswordChange, auth: Annotated[str | None, Depends(bearer)]):
        with lock:
            user, _ = identify(auth, "access")
            if not hasher.verify(data.current_password, user.password_hash):
                raise unauthorized()
            user.password_hash = hasher.hash(data.new_password)
            revoke_all(user)
            return {"message": "Password changed"}

    return app
