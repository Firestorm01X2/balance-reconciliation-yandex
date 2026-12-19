import json
import httpx

SOLVER_URL = "http://localhost:8000"

print("=" * 60)
print("ТЕСТ ЭКВИВАЛЕНТНОСТИ (МНОЖЕСТВЕННЫЕ ОШИБКИ)")
print("=" * 60)

# 1. Берем модель на 10 потоков и 3 узла
flows = [
    {"id": "X1", "name": "Поток 1", "measured_value": 10.0, "tolerance": 0.1},
    {"id": "X2", "name": "Поток 2", "measured_value": 3.0, "tolerance": 0.1},
    {"id": "X3", "name": "Поток 3", "measured_value": 7.0, "tolerance": 0.1},
    {"id": "X4", "name": "Поток 4", "measured_value": 5.0, "tolerance": 0.1},
    {"id": "X5", "name": "Поток 5", "measured_value": 2.0, "tolerance": 0.1},
    {"id": "X6", "name": "Поток 6", "measured_value": 8.0, "tolerance": 0.1},
    {"id": "X7", "name": "Поток 7", "measured_value": 4.0, "tolerance": 0.1},
    {"id": "X8", "name": "Поток 8", "measured_value": 1.0, "tolerance": 0.1},
    {"id": "X9", "name": "Поток 9", "measured_value": 6.0, "tolerance": 0.1},
    {"id": "X10", "name": "Поток 10", "measured_value": 9.0, "tolerance": 0.1},
]
nodes = [
    {"id": "N1", "name": "Узел 1", "equations": [
        {"flow_id": "X1", "sign": 1}, {"flow_id": "X2", "sign": -1}, {"flow_id": "X3", "sign": -1}
    ]},
    {"id": "N2", "name": "Узел 2", "equations": [
        {"flow_id": "X4", "sign": 1}, {"flow_id": "X5", "sign": -1}, {"flow_id": "X6", "sign": -1}
    ]},
    {"id": "N3", "name": "Узел 3", "equations": [
        {"flow_id": "X7", "sign": 1}, {"flow_id": "X8", "sign": -1}, {"flow_id": "X9", "sign": -1}, {"flow_id": "X10", "sign": -1}
    ]},
]

# 2. Искусственно портим 3 потока (X3, X6, X9)
# Увеличиваем значения в 20 раз, чтобы GED их точно заметил
error_flows = ["X3", "X6", "X9"]
for flow in flows:
    if flow["id"] in error_flows:
        flow["measured_value"] *= 20.0
        flow["tolerance"] = 0.01  # Делаем их "точными", чтобы выделить

print("Модель: 10 потоков, 3 узла")
print(f"Искусственно испорчены потоки: {error_flows}")
print()

task = {"flows": flows, "nodes": nodes, "method": "slsqp"}

# 3. Последовательный запуск
print("[1/2] Последовательный поиск ошибок...")
with httpx.Client(timeout=600) as client:
    r_seq = client.post(f"{SOLVER_URL}/api/v1/detect-errors", json=task)
    r_seq.raise_for_status()
    res_seq = r_seq.json()

seq_errors = {f["id"] for f in res_seq.get("suspicious_flows", [])}
seq_gtst = res_seq.get("details", {}).get("final_gtst", 0.0)
print(f"  Найдено ошибок: {len(seq_errors)}")
print(f"  ID потоков: {seq_errors}")
print(f"  Итераций: {len(res_seq.get('details', {}).get('iteration_details', []))}")
print(f"  Финальный GTst: {seq_gtst:.6f}")
print()

# 4. Параллельный запуск (через батч)
print("[2/2] Параллельный поиск ошибок (batch)...")
with httpx.Client(timeout=600) as client:
    r_par = client.post(f"{SOLVER_URL}/api/v1/detect-errors/batch", json={"tasks": [task]})
    r_par.raise_for_status()
    res_par = r_par.json()["results"][0]

par_errors = {f["id"] for f in res_par.get("suspicious_flows", [])}
par_gtst = res_par.get("details", {}).get("final_gtst", 0.0)
print(f"  Найдено ошибок: {len(par_errors)}")
print(f"  ID потоков: {par_errors}")
print(f"  Итераций: {len(res_par.get('details', {}).get('iteration_details', []))}")
print(f"  Финальный GTst: {par_gtst:.6f}")
print()

# 5. Сравниваем результаты
print("-" * 60)
print("РЕЗУЛЬТАТ СРАВНЕНИЯ:")
print("-" * 60)

success = True

if seq_errors == par_errors:
    print("ID найденных грубых ошибок СОВПАДАЮТ!")
else:
    print(f"ОШИБКА: Разные ID! Последовательно: {seq_errors}, Параллельно: {par_errors}")
    success = False

if abs(seq_gtst - par_gtst) < 1e-6:
    print("✅ Финальный глобальный тест (GTst) СОВПАДАЕТ!")
else:
    print(f" ОШИБКА: Разный GTst! Последовательно: {seq_gtst}, Параллельно: {par_gtst}")
    success = False

print()
if success:
    print(" ТЕСТ ПРОЙДЕН: Параллельная версия дает идентичные результаты!")
else:
    print(" ТЕСТ НЕ ПРОЙДЕН: Есть расхождения.")
