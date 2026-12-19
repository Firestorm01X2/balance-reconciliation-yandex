import pytest
import numpy as np
from app.qp_solver import BalanceSolver
from app.factory import SolverFactory
from app.strategies import SLSQPStrategy

@pytest.fixture
def simple_flows():
    return [
        {"id": "X1", "name": "In", "measured_value": 10.0, "tolerance": 0.1},
        {"id": "X2", "name": "Out1", "measured_value": 3.0, "tolerance": 0.1},
        {"id": "X3", "name": "Out2", "measured_value": 7.0, "tolerance": 0.1},
    ]

@pytest.fixture
def simple_nodes():
    return [
        {"id": "N1", "name": "Node", "equations": [
            {"flow_id": "X1", "sign": 1},
            {"flow_id": "X2", "sign": -1},
            {"flow_id": "X3", "sign": -1}
        ]}
    ]

def test_build_matrix_correctness(simple_flows, simple_nodes):
    solver = BalanceSolver()
    flow_ids = [f["id"] for f in simple_flows]
    Aeq = solver._build_matrix(simple_nodes, flow_ids, len(simple_flows))
    assert Aeq.shape == (1, 3)
    np.testing.assert_array_equal(Aeq, np.array([[1, -1, -1]]))

def test_solve_perfect_data(simple_flows, simple_nodes):
    solver = BalanceSolver()
    result = solver.solve(simple_flows, simple_nodes)
    assert result["status"] == "success"
    assert result["global_test"] <= 1.0
    for f in result["balanced_flows"]:
        assert abs(f["correction"]) < 1e-5

def test_solve_with_disbalance(simple_flows, simple_nodes):
    simple_flows[2]["measured_value"] = 8.0
    solver = BalanceSolver()
    result = solver.solve(simple_flows, simple_nodes)
    assert result["status"] == "success"
    assert result["global_test"] > 1.0
    balanced = {f["id"]: f["balanced_value"] for f in result["balanced_flows"]}
    residual = balanced["X1"] - balanced["X2"] - balanced["X3"]
    assert abs(residual) < 1e-6

def test_factory_creates_correct_strategy():
    solver = SolverFactory.create_solver(method="slsqp")
    assert isinstance(solver.strategy, SLSQPStrategy)
    with pytest.raises(ValueError):
        SolverFactory.create_solver(method="non_existent_method")

def test_detect_gross_errors_consistent_data(simple_flows, simple_nodes):
    solver = BalanceSolver()
    result = solver.detect_gross_errors(simple_flows, simple_nodes)
    assert result["has_errors"] is False
    assert result["suspicious_flows"] == []

def test_detect_gross_errors_with_outlier(simple_flows, simple_nodes):
    simple_flows[2]["measured_value"] = 20.0
    solver = BalanceSolver()
    result = solver.detect_gross_errors(simple_flows, simple_nodes)
    assert result["has_errors"] is True
    assert len(result["suspicious_flows"]) > 0
    details = result["details"]
    assert "iteration_details" in details
    assert details["iterations"] > 0
    first_iter = details["iteration_details"][0]
    assert first_iter["gtst"] > 1.0
    assert first_iter["is_consistent"] is False

def test_detect_gross_errors_structure(simple_flows, simple_nodes):
    simple_flows[2]["measured_value"] = 20.0
    solver = BalanceSolver()
    result = solver.detect_gross_errors(simple_flows, simple_nodes)
    details = result["details"]
    assert "suspicious_flows" in details
    assert "iterations" in details
    assert "final_gtst" in details
    assert "is_consistent_final" in details
    assert "iteration_details" in details
    if details["iteration_details"]:
        it = details["iteration_details"][0]
        assert "iteration" in it
        assert "gtst" in it
        assert "balanced_flows" in it
