from pathlib import Path
import time
import json
import httpx

SOLVER_URL = "http://localhost:8082"

model_path = Path(__file__).resolve().parents[1] / "models" / "light_model.json"
with model_path.open("r", encoding="utf-8") as f:
    data = json.load(f)

flows = data["flows"]
nodes = data["nodes"]
print(f"Загружено: {len(flows)} потоков, {len(nodes)} узлов")

N_TASKS = 2  # 2 задачи для быстрого теста
task = {"flows": flows, "nodes": nodes, "method": "slsqp"}
tasks = [task for _ in range(N_TASKS)]

def run_sequential():
    start = time.perf_counter()
    # Увеличили таймаут до 1800 секунд (30 минут) на всякий случай
    with httpx.Client(timeout=1800) as client:
        for _ in range(N_TASKS):
            r = client.post(f"{SOLVER_URL}/api/v1/detect-errors", json=task)
            r.raise_for_status()
    return time.perf_counter() - start

def run_parallel():
    start = time.perf_counter()
    with httpx.Client(timeout=1800) as client:
        r = client.post(f"{SOLVER_URL}/api/v1/detect-errors/batch", json={"tasks": tasks})
        r.raise_for_status()
    return time.perf_counter() - start

if __name__ == "__main__":
    print(f"Задач в батче: {N_TASKS}")
    print("\n[1/2] Последовательная обработка...")
    seq = run_sequential()
    print(f"  Последовательно: {seq:.2f} с")

    print("\n[2/2] Параллельная обработка...")
    par = run_parallel()
    print(f"  Параллельно:     {par:.2f} с")

    print(f"\n=== Ускорение: {seq / par:.2f}x ===")
