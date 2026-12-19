import pytest
from app.parallel_solver import solve_batch, detect_batch, _get_executor

@pytest.fixture
def valid_task():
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
        ],
        "method": "slsqp"
    }

def test_solve_batch_empty():
    assert solve_batch([]) == []

def test_solve_batch_single(valid_task):
    results = solve_batch([valid_task])
    assert len(results) == 1
    assert results[0]["status"] == "success"

def test_solve_batch_parallel(valid_task):
    tasks = [valid_task.copy() for _ in range(4)]
    results = solve_batch(tasks)
    assert len(results) == 4
    for r in results:
        assert r["status"] == "success"

def test_executor_singleton(valid_task):
    executor1 = _get_executor()
    executor2 = _get_executor()
    assert executor1 is executor2

def test_detect_batch(valid_task):
    tasks = [valid_task.copy() for _ in range(2)]
    results = detect_batch(tasks)
    assert len(results) == 2
    assert "has_errors" in results[0]
