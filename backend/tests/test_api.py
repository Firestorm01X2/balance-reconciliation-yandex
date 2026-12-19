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


def test_detect_infeasible_restriction_single_and_batch(valid_payload):
    impossible = dict(valid_payload, constraints=[
        {"terms": [{"flow_id": "X1", "coefficient": 1}], "rhs": -1},
    ])
    url = "/api/v1/detect-errors"
    response = client.post(url, json=impossible)
    assert response.status_code == 400
    assert "Поиск прерван" in response.json()["detail"]
    response = client.post(url + "/batch", json={"tasks": [impossible, valid_payload]})
    failed, ok = response.json()["results"]
    assert failed["status"] == "failed" and failed["has_errors"] is None
    assert ok["status"] == "success" and ok["has_errors"] is False


@pytest.mark.parametrize("operation", ["reconcile", "detect-errors"])
def test_constraint_must_reference_existing_flow(valid_payload, operation):
    valid_payload["constraints"] = [{"terms": [{"flow_id": "unknown", "coefficient": 1}], "rhs": 4}]
    response = client.post(f"/api/v1/{operation}", json=valid_payload)
    assert response.status_code == 400
    assert "unknown" in response.json()["detail"]
