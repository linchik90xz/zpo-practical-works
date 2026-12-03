from fastapi.testclient import TestClient

from app.main import app


with TestClient(app) as client:
    assert client.get("/").json()["example_sum"] == 5
    assert client.get("/health").json() == {"status": "ok"}
    result = client.get("/cpu", params={"interval": 0})
    assert result.status_code == 200
    assert 0 <= result.json()["cpu_percent"] <= 100
    assert client.get("/cpu", params={"interval": 1}).status_code == 422
    metrics = client.get("/metrics")
    assert metrics.status_code == 200
    assert "demo_cpu_percent" in metrics.text
    print("FastAPI: /, /health, /cpu, /metrics passed; invalid CPU interval -> 422")
