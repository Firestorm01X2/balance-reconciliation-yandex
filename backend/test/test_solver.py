import pytest  # Фреймворк для тестирования
import numpy as np  # Для проверки матриц (assert_array_equal)
from app.qp_solver import BalanceSolver  # Наш солвер
from app.factory import SolverFactory  # Фабрика для создания солверов
from app.strategies import SLSQPStrategy  # Стратегия оптимизации

# ФИКСТУРА 1: Идеальные потоки (X1 = X2 + X3, т.е. 10 = 3 + 7)
@pytest.fixture
def simple_flows():
    return [
        {"id": "X1", "name": "In", "measured_value": 10.0, "tolerance": 0.1},
        {"id": "X2", "name": "Out1", "measured_value": 3.0, "tolerance": 0.1},
        {"id": "X3", "name": "Out2", "measured_value": 7.0, "tolerance": 0.1},
    ]

# ФИКСТУРА 2: Узел, описывающий уравнение X1 - X2 - X3 = 0
@pytest.fixture
def simple_nodes():
    return [
        {"id": "N1", "name": "Node", "equations": [
            {"flow_id": "X1", "sign": 1},   # Вход (+)
            {"flow_id": "X2", "sign": -1},  # Выход (-)
            {"flow_id": "X3", "sign": -1}   # Выход (-)
        ]}
    ]

# ТЕСТ 1: Проверяем, что матрица уравнений строится правильно
def test_build_matrix_correctness(simple_flows, simple_nodes):
    solver = BalanceSolver()  # Создаем солвер
    flow_ids = [f["id"] for f in simple_flows]  # Список ID: ['X1', 'X2', 'X3']
    Aeq = solver._build_matrix(simple_nodes, flow_ids, len(simple_flows))  # Строим матрицу
    assert Aeq.shape == (1, 3)  # Ожидаем 1 строку (узел) и 3 столбца (потоки)
    np.testing.assert_array_equal(Aeq, np.array([[1, -1, -1]]))  # Ожидаем [1, -1, -1]

# ТЕСТ 2: Если данные идеальны, солвер ничего не должен менять
def test_solve_perfect_data(simple_flows, simple_nodes):
    solver = BalanceSolver()
    result = solver.solve(simple_flows, simple_nodes)  # Запускаем балансировку
    assert result["status"] == "success"  # Успех
    assert result["global_test"] <= 1.0  # Глобальный тест <= 1 (данные согласованы)
    for f in result["balanced_flows"]:  # Проходимся по каждому потоку
        assert abs(f["correction"]) < 1e-5  # Исправление близко к нулю

# ТЕСТ 3: Если данные сломаны, солвер должен найти баланс
def test_solve_with_disbalance(simple_flows, simple_nodes):
    simple_flows[2]["measured_value"] = 8.0  # Ломаем X3: вместо 7 пишем 8
    solver = BalanceSolver()
    result = solver.solve(simple_flows, simple_nodes)  # Запускаем балансировку
    assert result["status"] == "success"  # Успех
    assert result["global_test"] > 1.0  # Глобальный тест > 1 (есть ошибка)
    balanced = {f["id"]: f["balanced_value"] for f in result["balanced_flows"]}  # Собираем результаты в словарь
    residual = balanced["X1"] - balanced["X2"] - balanced["X3"]  # Считаем остаток уравнения
    assert abs(residual) < 1e-6  # Остаток должен быть близок к нулю (уравнение сбалансировано)

# ТЕСТ 4: Проверяем фабрику стратегий
def test_factory_creates_correct_strategy():
    solver = SolverFactory.create_solver(method="slsqp")  # Создаем солвер с SLSQP
    assert isinstance(solver.strategy, SLSQPStrategy)  # Проверяем класс стратегии
    with pytest.raises(ValueError):  # Ожидаем ошибку
        SolverFactory.create_solver(method="non_existent_method")  # Передаем несуществующий метод

# ТЕСТ 5: Если данные идеальны, GED не находит ошибок
def test_detect_gross_errors_consistent_data(simple_flows, simple_nodes):
    solver = BalanceSolver()
    result = solver.detect_gross_errors(simple_flows, simple_nodes)  # Запускаем поиск ошибок
    assert result["has_errors"] is False  # Ошибок нет
    assert result["suspicious_flows"] == []  # Подозрительных потоков нет

# ТЕСТ 6: Если есть выброс, GED должен его найти
def test_detect_gross_errors_with_outlier(simple_flows, simple_nodes):
    simple_flows[2]["measured_value"] = 20.0  # Подсовываем выброс в X3
    solver = BalanceSolver()
    result = solver.detect_gross_errors(simple_flows, simple_nodes)  # Запускаем GED
    assert result["has_errors"] is True  # Ошибка найдена
    assert len(result["suspicious_flows"]) > 0  # Есть хотя бы один подозрительный поток
    details = result["details"]  # Достаем детали
    assert "iteration_details" in details  # В деталях есть итерации
    assert details["iterations"] > 0  # Итераций больше нуля
    first_iter = details["iteration_details"][0]  # Берем первую итерацию
    assert first_iter["gtst"] > 1.0  # На первой итерации gtst > 1 (ошибка видна)
    assert first_iter["is_consistent"] is False  # Данные несогласованы

# ТЕСТ 7: Проверяем структуру ответа GED
def test_detect_gross_errors_structure(simple_flows, simple_nodes):
    simple_flows[2]["measured_value"] = 20.0  # Подсовываем выброс
    solver = BalanceSolver()
    result = solver.detect_gross_errors(simple_flows, simple_nodes)  # Запускаем GED
    details = result["details"]  # Достаем детали
    assert "suspicious_flows" in details  # Поле есть
    assert "iterations" in details  # Поле есть
    assert "final_gtst" in details  # Поле есть
    assert "is_consistent_final" in details  # Поле есть
    assert "iteration_details" in details  # Поле есть
    if details["iteration_details"]:  # Если итерации есть
        it = details["iteration_details"][0]  # Берем первую
        assert "iteration" in it  # Поле есть
        assert "gtst" in it  # Поле есть
        assert "balanced_flows" in it  # Поле есть