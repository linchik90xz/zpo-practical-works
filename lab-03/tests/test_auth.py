from secrets import token_hex

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

ADMIN = "admin"
EMAIL = "member@example.org"


@pytest.fixture
def setup(tmp_path, monkeypatch):
    for name in ("SECRET_KEY", "ACCESS_TOKEN_EXPIRE_MINUTES", "TRUSTED_ORIGIN",
                 "ADMIN_USERNAME", "ADMIN_PASSWORD"):
        monkeypatch.delenv(name, raising=False)
    password = token_hex(20)
    config = tmp_path / ".env"
    config.write_text(f"SECRET_KEY={token_hex(32)}\nADMIN_USERNAME={ADMIN}\n"
                      f"ADMIN_PASSWORD={password}\nACCESS_TOKEN_EXPIRE_MINUTES=2\n")
    with TestClient(create_app(config)) as client:
        yield client, config, password


def bearer(tokens, kind="access"):
    return {"Authorization": f"Bearer {tokens[f'{kind}_token']}"}


def login(client, password, username="member", form=False):
    data = {"username": username, "password": password}
    response = (
        client.post("/token", data=data) if form else client.post("/token/custom", json=data)
    )
    assert response.status_code == 200
    return response.json()


def account(client):
    password = token_hex(20)
    assert client.post("/register", json={
        "username": "member", "email": EMAIL, "password": password,
    }).status_code == 201
    return password


def refresh(client, tokens, endpoint="/refresh"):
    return client.post(endpoint, json={"refresh_token": tokens["refresh_token"]})


def test_public_and_unauthenticated(setup):
    client, _, _ = setup
    assert client.get("/").status_code == 200
    assert client.get("/public-info").status_code == 200
    assert client.get("/protected").status_code == 401


def test_role_and_token_type_separation(setup):
    client, _, admin_password = setup
    user_tokens = login(client, account(client), form=True)
    assert client.get("/protected", headers=bearer(user_tokens)).status_code == 200
    assert client.get("/protected", headers=bearer(user_tokens, "refresh")).status_code == 401
    assert client.get("/protected/admin", headers=bearer(user_tokens)).status_code == 403
    attempted_admin = {"username": "admin-new", "email": EMAIL, "password": token_hex(20), "role": "admin"}
    assert client.post("/register", json=attempted_admin).status_code == 403
    admin_tokens = login(client, admin_password, ADMIN)
    assert client.get("/protected/admin", headers=bearer(admin_tokens)).status_code == 200
    assert client.post("/register", json=attempted_admin, headers=bearer(admin_tokens)).status_code == 201


def test_refresh_rotation_and_logout(setup):
    client, _, _ = setup
    tokens = login(client, account(client))
    renewed = refresh(client, tokens)
    assert renewed.status_code == 200
    assert refresh(client, tokens).status_code == 401
    assert refresh(client, renewed.json(), "/logout").status_code == 200
    assert refresh(client, renewed.json()).status_code == 401


def test_revoke_all_and_new_login(setup):
    client, _, _ = setup
    password = account(client)
    first, second = login(client, password), login(client, password)
    assert client.post("/token/revoke-all", headers=bearer(first)).status_code == 200
    for pair in (first, second):
        assert client.get("/protected", headers=bearer(pair)).status_code == 401
        assert refresh(client, pair).status_code == 401
    assert client.get("/protected", headers=bearer(login(client, password))).status_code == 200


def test_password_change(setup):
    client, _, _ = setup
    password, new_password = account(client), token_hex(20)
    tokens = login(client, password)
    changed = client.post("/password/change", headers=bearer(tokens),
                          json={"current_password": password, "new_password": new_password})
    assert changed.status_code == 200
    assert refresh(client, tokens).status_code == 401
    assert client.get("/protected", headers=bearer(tokens)).status_code == 401
    assert client.post("/token/custom", json={"username": "member", "password": password}).status_code == 401
    login(client, new_password)


def test_key_rotation_and_required_env(setup):
    client, config, admin_password = setup
    tokens = login(client, admin_password, ADMIN)
    with pytest.raises(RuntimeError, match="private .env"):
        create_app(config.with_name("missing"))
    config.write_text(f"SECRET_KEY={token_hex(32)}\nADMIN_USERNAME={ADMIN}\n"
                      f"ADMIN_PASSWORD={admin_password}\n")
    with TestClient(create_app(config)) as restarted:
        assert restarted.get("/protected", headers=bearer(tokens)).status_code == 401
        assert restarted.get("/protected", headers=bearer(login(restarted, admin_password, ADMIN))).status_code == 200


def test_origin_validation(setup):
    client, _, _ = setup
    data = {"username": "member", "email": EMAIL, "password": token_hex(20)}
    assert client.post("/register", json=data, headers={"Origin": "https://example.invalid"}).status_code == 403
    assert client.post("/register", json=data, headers={"Origin": "http://127.0.0.1:8000"}).status_code == 201
