import pytest
import numpy as np
from types import SimpleNamespace
from unittest.mock import Mock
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
    last = {f["id"]: f["balanced_value"] for f in details["iteration_details"][-1]["balanced_flows"]}
    for suspect in result["suspicious_flows"]:
        assert suspect["balanced_value"] == last[suspect["id"]]
    assert all(f["tolerance"] == 0.1 for f in simple_flows)


@pytest.mark.parametrize("rhs", [10.0, 9.0])
def test_global_test_nonzero_rhs(simple_flows, rhs):
    constraint = {"terms": [{"flow_id": "X1", "coefficient": 1.0}], "rhs": rhs}
    result = BalanceSolver().solve(simple_flows, [], [constraint])
    assert result["status"] == "success"
    assert result["balanced_flows"][0]["balanced_value"] == pytest.approx(rhs)
    assert result["global_test_original"] == pytest.approx(((10.0 - rhs) * 1.96 / 0.1) ** 2)
    assert result["is_consistent"] == (rhs == 10.0)
    assert result["max_disbalance"] < 1e-6


@pytest.mark.parametrize("delta, expected", [([0, 0.2, 0], 0.2), ([-0.3, -0.3, 0], 0.3)])
def test_max_disbalance_includes_nodes_and_constraints(simple_flows, simple_nodes, delta, expected):
    # Имитируем приближённое решение, чтобы константа 0 не проходила проверку.
    strategy = Mock()
    strategy.get_name.return_value = "test"
    strategy.optimize.return_value = SimpleNamespace(success=True, x=np.array([10, 3, 7]) + delta, nit=1)
    constraint = {"terms": [{"flow_id": "X1", "coefficient": 1}], "rhs": 10}
    result = BalanceSolver(strategy).solve(simple_flows, simple_nodes, [constraint])
    assert result["max_disbalance"] == pytest.approx(expected)


def test_global_test_failure_is_not_a_clean_result(monkeypatch, simple_flows, simple_nodes):
    monkeypatch.setattr("app.qp_solver.pinv", Mock(side_effect=np.linalg.LinAlgError("SVD failed")))
    result = BalanceSolver().detect_gross_errors(simple_flows, simple_nodes)
    assert result["status"] == "error"
    assert result["has_errors"] is None
    assert result["details"]["is_consistent_final"] is None


def test_detect_reports_failure_after_successful_iteration(simple_flows, simple_nodes):
    solver = BalanceSolver()
    simple_flows[0]["measured_value"] = 20
    first = solver.solve(simple_flows, simple_nodes)
    solver.solve = Mock(side_effect=[first, {"status": "failed", "message": "Нет решения"}])
    result = solver.detect_gross_errors(simple_flows, simple_nodes)
    assert result["status"] == "failed"
    assert result["has_errors"] is None
    assert result["details"]["iterations"] == 1
    assert result["details"]["final_gtst"] is None
    assert "итерации 2" in result["message"]


def test_inconsistent_data_without_localized_error(simple_flows, simple_nodes):
    simple_flows[0]["measured_value"] += 0.2
    result = BalanceSolver().detect_gross_errors(simple_flows, simple_nodes)
    assert result["status"] == "inconclusive"
    assert result["has_errors"] is None
    assert result["details"]["final_gtst"] > 1
    assert not result["suspicious_flows"]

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
