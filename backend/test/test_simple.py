# Импортируем схемы данных (Pydantic) для проверки их создания
from app.schemas import FlowInput, NodeInput, BalanceRequest
# Импортируем сам солвер для проверки его инициализации и работы
from app.qp_solver import BalanceSolver

# ТЕСТ 1: Проверяем, что схемы вообще импортируются (нет ошибок в коде)
def test_import_schemas():
    assert FlowInput is not None  # Схема потока существует
    assert NodeInput is not None  # Схема узла существует

# ТЕСТ 2: Проверяем, что солвер импортируется
def test_import_solver():
    assert BalanceSolver is not None  # Класс солвера существует

# ТЕСТ 3: Проверяем создание объекта потока
def test_create_flow():
    # Создаем поток с валидными данными
    flow = FlowInput(id="X1", name="In", measured_value=10.0, tolerance=0.1)
    assert flow.id == "X1"  # ID сохранился правильно
    assert flow.measured_value == 10.0  # Значение сохранилось правильно

# ТЕСТ 4: Проверяем создание объекта узла
def test_create_node():
    # Создаем узел с пустым списком уравнений
    node = NodeInput(id="N1", name="Node", equations=[])
    assert node.id == "N1"  # ID узла сохранился

# ТЕСТ 5: Проверяем создание запроса на балансировку
def test_create_balance_request():
    # Создаем запрос с пустыми списками потоков и узлов
    req = BalanceRequest(flows=[], nodes=[])
    assert req.flows == []  # Список потоков пуст
    assert req.constraints is None  # Ограничения по умолчанию None (не заданы)

# ТЕСТ 6: Проверяем, что солвер инициализируется со стратегией
def test_solver_initialization():
    solver = BalanceSolver()  # Создаем экземпляр
    assert solver.strategy is not None  # У него есть стратегия (SLSQP по умолчанию)

# ТЕСТ 7: Проверяем простейший расчет баланса "от начала до конца"
def test_solver_solve_simple():
    # Данные идеальны: X1 = X2 = 10
    flows = [
        {"id": "X1", "name": "In", "measured_value": 10.0, "tolerance": 0.1},
        {"id": "X2", "name": "Out", "measured_value": 10.0, "tolerance": 0.1},
    ]
    # Узел: X1 входит (+), X2 выходит (-)
    nodes = [
        {"id": "N1", "name": "Node", "equations": [
            {"flow_id": "X1", "sign": 1},
            {"flow_id": "X2", "sign": -1}
        ]}
    ]
    solver = BalanceSolver()  # Создаем солвер
    result = solver.solve(flows, nodes)  # Запускаем расчет
    assert result["status"] == "success"  # Проверяем, что расчет прошел успешно