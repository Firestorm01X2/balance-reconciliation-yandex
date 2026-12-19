"""
Профилирование GED на крупной модели (2000 потоков, 500 узлов).
"""
from pathlib import Path
import cProfile
import pstats
import json
import time
import sys


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from app.factory import SolverFactory


# 1. Загружаем большую модель
model_path = Path(__file__).resolve().parents[1] / "models" / "large_model.json"
with model_path.open("r", encoding="utf-8") as f:
    data = json.load(f)

flows = data['flows']
nodes = data['nodes']

print(f"Загружено: {len(flows)} потоков, {len(nodes)} узлов")

solver = SolverFactory.create_solver('slsqp')


# 2. Профилирование
print("\nЗапуск профилирования GED...")
profile_path = Path(__file__).resolve().parent / "results" / "profile_ged_large.prof"
profile_path.parent.mkdir(exist_ok=True)
cProfile.run('solver.detect_gross_errors(flows, nodes)', str(profile_path))


# 3. Вывод результатов
print("\n=== ТОП-15 ФУНКЦИЙ ПО ВРЕМЕНИ ===")
p = pstats.Stats(str(profile_path))
p.sort_stats('cumulative').print_stats(15)


# 4. Чистое время выполнения (без накладных расходов cProfile)
print("\n=== ЧИСТОЕ ВРЕМЯ ===")
start = time.perf_counter()
result = solver.detect_gross_errors(flows, nodes)
elapsed = time.perf_counter() - start

print(f"Время: {elapsed:.4f} с")
print(f"Найдено ошибок: {len(result.get('suspicious_flows', []))}")
print(f"Итераций GED: {result.get('iterations', 0)}")
