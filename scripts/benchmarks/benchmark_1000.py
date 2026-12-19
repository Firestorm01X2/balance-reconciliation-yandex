from pathlib import Path
import time
import json
import httpx

# Прямое подключение, чтобы никакой Ingress не оборвал соединение
SOLVER_URL = "http://localhost:8000"

model_path = Path(__file__).resolve().parents[1] / "models" / "model_1000.json"
with model_path.open("r", encoding="utf-8") as f:
    data = json.load(f)

flows, nodes = data["flows"], data["nodes"]
print(f"Загружено: {len(flows)} потоков, {len(nodes)} узлов")

N_TASKS = 2  # Берем 2 задачи, чтобы последовательно было ~500 сек, а параллельно ~250 сек
task = {"flows": flows, "nodes": nodes, "method": "slsqp"}
tasks = [task for _ in range(N_TASKS)]

def run_sequential():
    start = time.perf_counter()
    # Огромный таймаут, чтобы дождаться конца
    with httpx.Client(timeout=3600) as client:
        for _ in range(N_TASKS):
            print("  Отправка последовательного запроса...")
            r = client.post(f"{SOLVER_URL}/api/v1/detect-errors", json=task)
            r.raise_for_status()
    return time.perf_counter() - start

def run_parallel():
    start = time.perf_counter()
    with httpx.Client(timeout=3600) as client:
        print("  Отправка батч-запроса...")
        r = client.post(f"{SOLVER_URL}/api/v1/detect-errors/batch", json={"tasks": tasks})
        r.raise_for_status()
    return time.perf_counter() - start

if __name__ == "__main__":
    print(f"Задач в батче: {N_TASKS} (метод detect-errors, GED)")
    print("\n[1/2] Последовательная обработка (может занять несколько минут)...")
    seq = run_sequential()
    print(f"  Последовательно: {seq:.2f} с")

    print("\n[2/2] Параллельная обработка...")
    par = run_parallel()
    print(f"  Параллельно:     {par:.2f} с")

    print(f"\n=== Ускорение: {seq / par:.2f}x ===")
