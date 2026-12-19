"""
Сравнение нашего сервиса (BalanceSolver + Strategy) с PuLP 4.0 + CBC.
"""
from pathlib import Path
import time
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from app.factory import SolverFactory
from app.strategies import SLSQPStrategy, TrustConstrStrategy
import pulp


# ============================================================
# ТЕСТОВЫЕ ДАННЫЕ (Пример 2 — 8 потоков, 3 узла)
# ============================================================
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


# ============================================================
# 1. НАШ СЕРВИС (SLSQP через Factory)
# ============================================================
print("=" * 60)
print("1. НАШ СЕРВИС (BalanceSolver + SLSQP через Factory)")
print("=" * 60)

solver = SolverFactory.create_solver('slsqp')

# Прогрев
solver.solve(flows, nodes, None)

# Замер времени
times_our = []
for i in range(3):
    start = time.perf_counter()
    result_our = solver.solve(flows, nodes, None)
    elapsed = time.perf_counter() - start
    times_our.append(elapsed)

avg_our = sum(times_our) / len(times_our)
print(f"Время (3 запуска): {[f'{t:.6f}' for t in times_our]}")
print(f"Среднее время: {avg_our:.6f} с")
print(f"Статус: {result_our['status']}")
print(f"Метод: {result_our.get('method', 'N/A')}")
print(f"GTst: {result_our.get('global_test', 0):.4f}")


# ============================================================
# 2. НАШ СЕРВИС (trust-constr через Factory)
# ============================================================
print()
print("=" * 60)
print("2. НАШ СЕРВИС (BalanceSolver + trust-constr через Factory)")
print("=" * 60)

solver_trust = SolverFactory.create_solver('trust-constr')

# Прогрев
solver_trust.solve(flows, nodes, None)

# Замер времени
times_trust = []
for i in range(3):
    start = time.perf_counter()
    result_trust = solver_trust.solve(flows, nodes, None)
    elapsed = time.perf_counter() - start
    times_trust.append(elapsed)

avg_trust = sum(times_trust) / len(times_trust)
print(f"Время (3 запуска): {[f'{t:.6f}' for t in times_trust]}")
print(f"Среднее время: {avg_trust:.6f} с")
print(f"Статус: {result_trust['status']}")
print(f"Метод: {result_trust.get('method', 'N/A')}")


# ============================================================
# 3. PuLP (CBC solver)
# ============================================================
print()
print("=" * 60)
print("3. PuLP 4.0 + CBC solver")
print("=" * 60)


def solve_with_pulp():
    prob = pulp.LpProblem("Balance", pulp.LpMinimize)

    x = {}
    for f in flows:
        var = prob.add_variable(f['id'], cat=pulp.LpContinuous)
        var.lowBound = 0
        var.upBound = 10000
        x[f['id']] = var

    deviations = {}
    for f in flows:
        dev = prob.add_variable(f"dev_{f['id']}", cat=pulp.LpContinuous)
        dev.lowBound = 0
        deviations[f['id']] = dev
        prob += x[f['id']] - f['measured_value'] <= dev
        prob += f['measured_value'] - x[f['id']] <= dev

    prob += pulp.lpSum([
        deviations[f['id']] / f['tolerance'] for f in flows
    ])

    for node in nodes:
        prob += pulp.lpSum([
            eq['sign'] * x[eq['flow_id']] for eq in node['equations']
        ]) == 0

    stats = prob.solve(pulp.COIN_CMD(msg=0))
    return prob, x, stats


solve_with_pulp()

times_pulp = []
for i in range(3):
    start = time.perf_counter()
    prob, x_pulp, stats = solve_with_pulp()
    elapsed = time.perf_counter() - start
    times_pulp.append(elapsed)

avg_pulp = sum(times_pulp) / len(times_pulp)
print(f"Время (3 запуска): {[f'{t:.6f}' for t in times_pulp]}")
print(f"Среднее время: {avg_pulp:.6f} с")


# ============================================================
# ИТОГОВОЕ СРАВНЕНИЕ
# ============================================================
print()
print("=" * 60)
print("ИТОГОВОЕ СРАВНЕНИЕ")
print("=" * 60)
print(f"Наш (SLSQP):         {avg_our:.6f} с")
print(f"Наш (trust-constr):  {avg_trust:.6f} с")
print(f"PuLP (CBC):          {avg_pulp:.6f} с")

print()
print("Доступные методы в Factory:", SolverFactory.available_methods())
