import pytest
from fastapi.testclient import TestClient  # клиент для имитации HTTP-запросов
from app.main import app  # наше FastAPI приложение

client = TestClient(app)  # создаем тестовый клиент без запуска сервера

@pytest.fixture
def valid_payload():
    # Возвращает валидные данные для запроса (идеальный баланс 10 = 10)
    return {
        "flows": [
            {"id": "X1", "name": "In", "measured_value": 10.0, "tolerance": 0.1},
            {"id": "X2", "name": "Out", "measured_value": 10.0, "tolerance": 0.1},
        ],
        "nodes": [
            {"id": "N1", "name": "Node", "equations": [
                {"flow_id": "X1", "sign": 1},   # Вход в узел (+)
                {"flow_id": "X2", "sign": -1}   # Выход из узла (-)
            ]}
        ]
    }

# ТЕСТ 1: Проверяем, что сервис жив
def test_health_check():
    response = client.get("/health")  # Делаем GET запрос на /health
    assert response.status_code == 200  # Ожидаем статус 200 (OK)
    assert response.json()["status"] == "healthy"  # Ожидаем статус healthy в JSON

# ТЕСТ 2: Проверяем, что старая балансировка работает
def test_reconcile_endpoint(valid_payload):
    response = client.post("/api/v1/reconcile", json=valid_payload)  # Отправляем POST с валидными данными
    assert response.status_code == 200  # Ожидаем статус 200
    data = response.json()  # Получаем JSON из ответа
    assert data["status"] == "success"  # Ожидаем, что солвер отработал успешно
    assert "balanced_flows" in data  # Ожидаем наличие списка сбалансированных потоков

# ТЕСТ 3: Проверяем, что сервер отклоняет неверные данные
def test_reconcile_validation_error(valid_payload):
    bad_payload = valid_payload.copy()  # Копируем данные, чтобы не портить оригинал
    # Добавляем несуществующий поток в узел (ловим ошибку валидации)
    bad_payload["nodes"][0]["equations"].append({"flow_id": "UNKNOWN", "sign": 1})
    response = client.post("/api/v1/reconcile", json=bad_payload)  # Отправляем POST
    assert response.status_code == 400  # Ожидаем статус 400 (Bad Request)
    assert "не найден" in response.json()["detail"]  # Ожидаем текст ошибки

# ТЕСТ 4: Проверяем новый батчевый (параллельный) эндпоинт
def test_batch_endpoint(valid_payload):
    payload = {"tasks": [valid_payload, valid_payload]}  # Собираем батч из 2 задач
    response = client.post("/api/v1/reconcile/batch", json=payload)  # Отправляем POST на батчевый эндпоинт
    assert response.status_code == 200  # Ожидаем статус 200
    data = response.json()  # Получаем JSON
    assert len(data["results"]) == 2  # Ожидаем 2 результата (по одному на задачу)
    assert data["results"][0]["status"] == "success"  # Ожидаем, что первая задача решена успешно