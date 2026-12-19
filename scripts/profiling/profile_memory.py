from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from memory_profiler import profile
from app.qp_solver import BalanceSolver

flows = [
    {"id": "X1", "name": "Входной поток", "measured_value": 10.005, "tolerance": 0.200},
    {"id": "X2", "name": "Поток 2", "measured_value": 3.033, "tolerance": 0.121},
    {"id": "X3", "name": "Поток 3", "measured_value": 6.831, "tolerance": 0.683},
    {"id": "X4", "name": "Поток 4", "measured_value": 1.985, "tolerance": 0.040},
    {"id": "X5", "name": "Поток 5", "measured_value": 5.093, "tolerance": 0.102},
    {"id": "X6", "name": "Поток 6", "measured_value": 4.057, "tolerance": 0.081},
    {"id": "X7", "name": "Поток 7", "measured_value": 0.991, "tolerance": 0.020},
    {"id": "X8", "name": "Поток 8", "measured_value": 66.666, "tolerance": 0.667}
]

nodes = [
    {"id": "N1", "name": "Узел 1", "equations": [
        {"flow_id": "X1", "sign": 1}, {"flow_id": "X2", "sign": -1}, {"flow_id": "X3", "sign": -1}
    ]},
    {"id": "N2", "name": "Узел 2", "equations": [
        {"flow_id": "X3", "sign": 1}, {"flow_id": "X4", "sign": -1}, {"flow_id": "X5", "sign": -1}
    ]},
    {"id": "N3", "name": "Узел 3", "equations": [
        {"flow_id": "X5", "sign": 1}, {"flow_id": "X6", "sign": -1}, {"flow_id": "X7", "sign": -1}, {"flow_id": "X8", "sign": -1}
    ]}
]

solver = BalanceSolver()

@profile
def run_ged():
    return solver.detect_gross_errors(flows, nodes)

if __name__ == '__main__':
    run_ged()
