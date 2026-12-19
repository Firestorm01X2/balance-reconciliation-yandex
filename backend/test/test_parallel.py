import pytest
# Импортируем тестируемые функции из нашего модуля параллельности
from app.parallel_solver import solve_batch, detect_batch, _get_executor

# ФИКСТУРА: создает тестовые данные для одной задачи
@pytest.fixture
def valid_task():
    return {
        "flows": [  # Два потока с идеальным балансом (10 = 10)
            {"id": "X1", "name": "In", "measured_value": 10.0, "tolerance": 0.1},
            {"id": "X2", "name": "Out", "measured_value": 10.0, "tolerance": 0.1},
        ],
        "nodes": [  # Узел: X1 входит (+), X2 выходит (-)
            {"id": "N1", "name": "Node", "equations": [
                {"flow_id": "X1", "sign": 1},
                {"flow_id": "X2", "sign": -1}
            ]}
        ],
        "method": "slsqp"  # Указываем, какую стратегию оптимизации использовать
    }

# ТЕСТ 1: Пустой батч не должен падать
def test_solve_batch_empty():
    assert solve_batch([]) == []  # Передаем пустой список, ожидаем пустой список

# ТЕСТ 2: Одна задача решается (оптимизация без запуска пула)
def test_solve_batch_single(valid_task):
    results = solve_batch([valid_task])  # Передаем список из 1 задачи
    assert len(results) == 1  # Ожидаем 1 результат
    assert results[0]["status"] == "success"  # Ожидаем успешный статус

# ТЕСТ 3: Батч из 4 задач решается параллельно
def test_solve_batch_parallel(valid_task):
    tasks = [valid_task.copy() for _ in range(4)]  # Создаем копии (4 задачи)
    results = solve_batch(tasks)  # Запускаем батч
    assert len(results) == 4  # Ожидаем 4 результата (по одному на задачу)
    for r in results:  # Проходимся по каждому результату
        assert r["status"] == "success"  # Проверяем, что все успешны

# ТЕСТ 4: Пул процессов создается только один раз (синглтон)
def test_executor_singleton(valid_task):
    executor1 = _get_executor()  # Получаем пул первый раз
    executor2 = _get_executor()  # Получаем пул второй раз
    assert executor1 is executor2  # Проверяем, что это один и тот же объект в памяти

# ТЕСТ 5: Батчевый поиск грубых ошибок
def test_detect_batch(valid_task):
    tasks = [valid_task.copy() for _ in range(2)]  # Создаем 2 задачи
    results = detect_batch(tasks)  # Запускаем батч поиска ошибок
    assert len(results) == 2  # Ожидаем 2 результата
    assert "has_errors" in results[0]  # Проверяем, что в ответе есть поле has_errors