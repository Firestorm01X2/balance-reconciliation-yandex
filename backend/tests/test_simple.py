from app.schemas import FlowInput, NodeInput, BalanceRequest
from app.qp_solver import BalanceSolver

def test_import_schemas():
    assert FlowInput is not None
    assert NodeInput is not None

def test_import_solver():
    assert BalanceSolver is not None

def test_create_flow():
    flow = FlowInput(id="X1", name="In", measured_value=10.0, tolerance=0.1)
    assert flow.id == "X1"
    assert flow.measured_value == 10.0

def test_create_node():
    node = NodeInput(id="N1", name="Node", equations=[])
    assert node.id == "N1"

def test_create_balance_request():
    req = BalanceRequest(flows=[], nodes=[])
    assert req.flows == []
    assert req.constraints is None

def test_solver_initialization():
    solver = BalanceSolver()
    assert solver.strategy is not None

def test_solver_solve_simple():
    flows = [
        {"id": "X1", "name": "In", "measured_value": 10.0, "tolerance": 0.1},
        {"id": "X2", "name": "Out", "measured_value": 10.0, "tolerance": 0.1},
    ]
    nodes = [
        {"id": "N1", "name": "Node", "equations": [
            {"flow_id": "X1", "sign": 1},
            {"flow_id": "X2", "sign": -1}
        ]}
    ]
    solver = BalanceSolver()
    result = solver.solve(flows, nodes)
    assert result["status"] == "success"
