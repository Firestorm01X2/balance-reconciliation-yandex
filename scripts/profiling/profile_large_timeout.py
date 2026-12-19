"""
Профилирование GED на крупной модели с таймаутом.
"""
from pathlib import Path
import json
import time
import sys
import signal


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from app.factory import SolverFactory


# Загружаем модель
model_path = Path(__file__).resolve().parents[1] / "models" / "large_model.json"
with model_path.open("r", encoding="utf-8") as f:
    data = json.load(f)

flows = data['flows']
nodes = data['nodes']

print(f"Загружено: {len(flows)} потоков, {len(nodes)} узлов")

solver = SolverFactory.create_solver('slsqp')


# Функция для таймаута
def timeout_handler(signum, frame):
    raise TimeoutError("Превышено время выполнения (30 секунд)")


# Устанавливаем таймаут на 30 секунд
signal.signal(signal.SIGALRM, timeout_handler)
signal.alarm(30)

try:
    start = time.perf_counter()
    result = solver.detect_gross_errors(flows, nodes)
    elapsed = time.perf_counter() - start
    signal.alarm(0)  # Отключаем таймаут

    print(f"\nВремя: {elapsed:.4f} с")
    print(f"Найдено ошибок: {len(result.get('suspicious_flows', []))}")
    print(f"Итераций GED: {result.get('iterations', 0)}")
    
except TimeoutError as e:
    signal.alarm(0)
    print(f"\n❌ {e}")
    print("Алгоритм не успел завершиться за 30 секунд на модели 2000×500.")
