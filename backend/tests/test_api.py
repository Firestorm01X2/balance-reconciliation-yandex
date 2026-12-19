import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

@pytest.fixture
def valid_payload():
    return {
        "flows": [
            {"id": "X1", "name": "In", "measured_value": 10.0, "tolerance": 0.1},
            {"id": "X2", "name": "Out", "measured_value": 10.0, "tolerance": 0.1},
        ],
        "nodes": [
            {"id": "N1", "name": "Node", "equations": [
                {"flow_id": "X1", "sign": 1},
                {"flow_id": "X2", "sign": -1}
            ]}
        ]
    }

def test_health_check():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"

def test_reconcile_endpoint(valid_payload):
    response = client.post("/api/v1/reconcile", json=valid_payload)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert "balanced_flows" in data

def test_reconcile_validation_error(valid_payload):
    bad_payload = valid_payload.copy()
    bad_payload["nodes"][0]["equations"].append({"flow_id": "UNKNOWN", "sign": 1})
    response = client.post("/api/v1/reconcile", json=bad_payload)
    assert response.status_code == 400
    assert "не найден" in response.json()["detail"]

def test_batch_endpoint(valid_payload):
    payload = {"tasks": [valid_payload, valid_payload]}
    response = client.post("/api/v1/reconcile/batch", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert len(data["results"]) == 2
    assert data["results"][0]["status"] == "success"
