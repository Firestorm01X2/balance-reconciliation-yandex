"""
Тесты для database-service
"""
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError
import sys
sys.path.insert(0, '..')

from main import app, SOLVER_URL

client = TestClient(app)


def test_health():
    """Проверка здоровья сервиса (не требует БД)"""
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "healthy"


def test_db_readiness_is_separate_from_liveness():
    with patch("main.Session.execute") as execute:
        assert client.get("/ready").status_code == 200
        execute.side_effect = SQLAlchemyError("offline")
        assert client.get("/ready").status_code == 503
        assert client.get("/health").status_code == 200


MODEL = {
    "flows": [{"id": "X1", "name": "Вход", "measured_value": 10, "tolerance": 0.1}],
    "nodes": [],
    "constraints": [{"terms": [{"flow_id": "X1", "coefficient": 1}], "rhs": 10}],
}


@pytest.mark.parametrize("operation", ["reconcile", "detect-errors"])
def test_calculator_calls_solver(operation):
    with patch.object(httpx.AsyncClient, "post", return_value=httpx.Response(200, json={"status": "success"})) as post:
        response = client.post(f"/api/{operation}", json=MODEL)
    assert response.status_code == 200
    assert post.await_args.args == (f"{SOLVER_URL}/api/v1/{operation}",)
    assert post.await_args.kwargs["json"]["constraints"] == MODEL["constraints"]
    assert post.await_args.kwargs["json"]["flows"][0]["measured_value"] == 10


@pytest.mark.parametrize("operation", ["reconcile", "detect-errors"])
def test_saved_period_overrides_model_readings(operation):
    model = SimpleNamespace(id=1, **MODEL)
    period = SimpleNamespace(measurements=[{"flow_id": "X1", "value": 13}])
    with (
        patch("main.get_plant_model", return_value=model),
        patch("main.get_measurement_by_period", return_value=period),
        patch.object(httpx.AsyncClient, "post", return_value=httpx.Response(200, json={"status": "success"})) as post,
    ):
        response = client.post(f"/api/{operation}", json={"plant_model_id": 1, "period_name": "A"})
    assert response.status_code == 200
    assert post.await_args.kwargs["json"]["flows"][0]["measured_value"] == 13
    assert model.flows[0]["measured_value"] == 10


def test_preserve_solver_error_detail():
    failure = {"detail": "Поиск прерван"}
    with patch.object(httpx.AsyncClient, "post", return_value=httpx.Response(400, json=failure)):
        response = client.post("/api/detect-errors", json=MODEL)
    assert response.status_code == 400
    assert response.json() == failure


@pytest.mark.parametrize("exc, status", [(httpx.ReadTimeout("timeout"), 504), (httpx.ConnectError("offline"), 502)])
def test_solver_unavailable(exc, status):
    with patch.object(httpx.AsyncClient, "post", side_effect=exc):
        response = client.post("/api/reconcile", json=MODEL)
    assert response.status_code == status
