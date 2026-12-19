"""
Тесты для database-service
"""
from fastapi.testclient import TestClient
import sys
sys.path.insert(0, '..')

from main import app

client = TestClient(app)


def test_health():
    """Проверка здоровья сервиса (не требует БД)"""
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "healthy"
