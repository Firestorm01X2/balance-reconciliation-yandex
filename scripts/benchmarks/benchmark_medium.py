from pathlib import Path
import time
import json
import httpx

SOLVER_URL = "http://localhost:8000"  # используем port-forward

model_path = Path(__file__).resolve().parents[1] / "models" / "medium_model.json"
with model_path.open("r", encoding="utf-8") as f:
    data = json.load(f)

flows, nodes = data["flows"], data["nodes"]
print(f"Загружено: {len(flows)} потоков, {len(nodes)} узлов")

N_TASKS = 4  # 4 задачи на 2 процесса — идеальная загрузка
# Используем SOLVE (однократная балансировка), а не detect-errors (GED)
task = {"flows": flows, "nodes": nodes, "method": "slsqp"}
tasks = [task for _ in range(N_TASKS)]

def run_sequential():
    start = time.perf_counter()
    with httpx.Client(timeout=1800) as client:
        for _ in range(N_TASKS):
            r = client.post(f"{SOLVER_URL}/api/v1/reconcile", json=task)
            r.raise_for_status()
    return time.perf_counter() - start

def run_parallel():
    start = time.perf_counter()
    with httpx.Client(timeout=1800) as client:
        r = client.post(f"{SOLVER_URL}/api/v1/reconcile/batch", json={"tasks": tasks})
        r.raise_for_status()
    return time.perf_counter() - start

if __name__ == "__main__":
    print(f"Задач в батче: {N_TASKS} (метод solve)")
    print("\n[1/2] Последовательная обработка...")
    seq = run_sequential()
    print(f"  Последовательно: {seq:.2f} с")

    print("\n[2/2] Параллельная обработка...")
    par = run_parallel()
    print(f"  Параллельно:     {par:.2f} с")

    print(f"\n=== Ускорение: {seq / par:.2f}x ===")
