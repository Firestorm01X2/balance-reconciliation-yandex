import time
import httpx

# Используем порт 8000 (port-forward) или 8082 (Ingress). 
# Если port-forward запущен, ставим 8000.
SOLVER_URL = "http://localhost:8000"

# Данные из profile_cpu.py (8 потоков, 3 узла)
flows = [
    {"id": "X1", "name": "Входной поток", "measured_value": 10.005, "tolerance": 0.200},
    {"id": "X2", "name": "Поток 2", "measured_value": 3.033, "tolerance": 0.121},
    {"id": "X3", "name": "Поток 3", "measured_value": 6.831, "tolerance": 0.683},
    {"id": "X4", "name": "Поток 4", "measured_value": 1.985, "tolerance": 0.040},
    {"id": "X5", "name": "Поток 5", "measured_value": 5.093, "tolerance": 0.102},
    {"id": "X6", "name": "Поток 6", "measured_value": 4.057, "tolerance": 0.081},
    {"id": "X7", "name": "Поток 7", "measured_value": 0.991, "tolerance": 0.020},
    {"id": "X8", "name": "Поток 8", "measured_value": 66.666, "tolerance": 0.667},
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
    ]},
]

N_TASKS = 8
task = {"flows": flows, "nodes": nodes, "method": "slsqp"}
tasks = [task for _ in range(N_TASKS)]

def run_sequential():
    start = time.perf_counter()
    with httpx.Client(timeout=600) as client:
        for _ in range(N_TASKS):
            r = client.post(f"{SOLVER_URL}/api/v1/detect-errors", json=task)
            r.raise_for_status()
    return time.perf_counter() - start

def run_parallel():
    start = time.perf_counter()
    with httpx.Client(timeout=600) as client:
        r = client.post(f"{SOLVER_URL}/api/v1/detect-errors/batch", json={"tasks": tasks})
        r.raise_for_status()
    return time.perf_counter() - start

if __name__ == "__main__":
    print(f"Задач в батче: {N_TASKS}")
    print("Запуск последовательной обработки...")
    seq = run_sequential()
    print(f"  Последовательно: {seq:.2f} с")

    print("Запуск параллельной обработки...")
    par = run_parallel()
    print(f"  Параллельно:     {par:.2f} с")

    print(f"\nУскорение: {seq / par:.2f}x")
