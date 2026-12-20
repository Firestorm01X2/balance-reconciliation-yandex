# Импортируем основные компоненты FastAPI:
# - FastAPI: класс для создания веб-приложения
# - Depends: используется для внедрения зависимостей (например, сессии БД)
# - HTTPException: для возврата HTTP-ошибок с нужным статус-кодом
from fastapi import FastAPI, Depends, HTTPException
from repositories.plant_model_repository import PlantModelRepository
from repositories.measurement_repository import MeasurementRepository
# Импортируем Session из SQLAlchemy ORM для аннотации типа сессии
# Session используется как тип для параметра db в эндпоинтах
from sqlalchemy import text
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

# Импортируем List из typing для аннотации списков в response_model
from typing import List

# Импортируем httpx - асинхронный HTTP клиент для вызовов внешних сервисов
# Используется для отправки запросов к сервису балансировки (solver)
import httpx

# Импортируем модуль os для работы с переменными окружения
import os

# Абсолютные импорты из модулей нашего приложения
# database: содержит get_db (dependency) и init_db (инициализация БД)
from database import get_db, init_db

# models: содержит SQLAlchemy модели PlantModel и MeasurementData
from models import PlantModel, MeasurementData

# schemas: содержит Pydantic-схемы для валидации данных
from schemas import (
    CalculationInput,
    PlantModelCreate,  # Схема для создания модели установки
    PlantModelResponse,  # Схема ответа с данными модели
    MeasurementDataCreate,  # Схема для создания измерений
    MeasurementDataResponse,  # Схема ответа с измерениями
    ReconcileRequest  # Схема запроса на балансировку
)

# Создаём экземпляр FastAPI приложения
# title - название сервиса, отображаемое в документации Swagger
# version - версия API
app = FastAPI(title="Database Service", version="1.0.0")

# Определяем URL сервиса балансировки (solver) из переменной окружения
# SOLVER_URL - можно задать при запуске, например: export SOLVER_URL=http://localhost:8000
# По умолчанию используется "http://backend-service:8000" (для Docker-сети)
SOLVER_URL = os.environ.get("SOLVER_URL", "http://backend-service:8000")


# Декоратор @app.on_event("startup") - функция выполняется при запуске приложения
# Это событие происходит один раз перед началом обработки запросов
@app.on_event("startup")
def startup():
    """
    Инициализация базы данных при старте приложения.
    Создаёт все необходимые таблицы, если они ещё не существуют.
    """
    # Вызываем init_db() из database.py для создания таблиц
    init_db()


# Эндпоинт для проверки работоспособности сервиса
# @app.get - обрабатывает HTTP GET запросы
# "/health" - URL эндпоинта (обычно используется для health checks)
@app.get("/health")
def health():
    """Простая проверка, что сервис работает"""
    return {"status": "healthy"}  # Возвращаем JSON с полем status


@app.get("/ready")
def ready(db: Session = Depends(get_db)):
    """При сбое PostgreSQL исключаем Pod из Service без перезапуска процесса."""
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(503, "База данных недоступна") from exc
    return {"status": "ready"}


def save_record(db, record):
    db.add(record)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if getattr(exc.orig, "pgcode", None) == "23505":
            raise HTTPException(status_code=409, detail="Запись уже существует") from exc
        raise
    db.refresh(record)
    return record


# POST-эндпоинт для создания новой модели технологической установки
# response_model=PlantModelResponse - автоматическая валидация и сериализация ответа
@app.post("/api/plant-models", response_model=PlantModelResponse)
def create_plant_model(
        model: PlantModelCreate,  # Pydantic-модель из тела запроса
        db: Session = Depends(get_db)  # Внедрение сессии БД (зависимость)
):
    """
    Создаёт новую модель установки (структуру потоков и узлов).
    Сохраняет её в базу данных и возвращает созданную модель с ID.
    """

    # Преобразуем Pydantic-объекты в словари для хранения в JSON-полях
    # model.flows - список объектов FlowInput
    # .dict() - метод Pydantic для преобразования в словарь
    flows = [f.dict() for f in model.flows]
    nodes = [n.dict() for n in model.nodes]

    # Создаём экземпляр SQLAlchemy модели PlantModel
    db_model = PlantModel(
        name=model.name,  # Название модели
        description=model.description,  # Описание
        flows=flows,  # Список потоков (хранится как JSON)
        nodes=nodes,  # Список узлов (хранится как JSON)
        constraints=model.constraints or []  # Ограничения (если есть, иначе пустой список)
    )

    return save_record(db, db_model)


# GET-эндпоинт для получения списка всех моделей установок
# response_model=List[PlantModelResponse] - возвращаем список моделей
@app.get("/api/plant-models", response_model=List[PlantModelResponse])
def get_plant_models(db: Session = Depends(get_db), name: str | None = None):
    """Возвращает модели установок с необязательным фильтром по точному имени."""
    query = db.query(PlantModel)
    if name is not None:
        query = query.filter(PlantModel.name == name)
    return query.all()


# GET-эндпоинт для получения конкретной модели по ID
# {model_id} - параметр пути (path parameter)
@app.get("/api/plant-models/{model_id}", response_model=PlantModelResponse)
def get_plant_model(
        model_id: int,  # ID модели из URL
        db: Session = Depends(get_db)  # Сессия БД
):
    """
    Возвращает модель установки по её ID.
    Если модель не найдена - возвращает ошибку 404.
    """

    # Выполняем запрос: фильтруем по ID и берём первую запись
    model = db.query(PlantModel).filter(PlantModel.id == model_id).first()

    # Если модель не найдена (None)
    if not model:
        # Поднимаем HTTP исключение с кодом 404 (Not Found)
        raise HTTPException(status_code=404, detail="Модель не найдена")

    # Возвращаем найденную модель
    return model


# POST-эндпоинт для сохранения измерений для конкретной модели
# {model_id} - ID модели, к которой относятся измерения
@app.post("/api/measurements/{model_id}", response_model=MeasurementDataResponse)
def create_measurement(
        model_id: int,  # ID модели из URL
        measurement: MeasurementDataCreate,  # Данные измерений из тела запроса
        db: Session = Depends(get_db)  # Сессия БД
):
    """
    Сохраняет измерения (значения потоков) для указанной модели и периода.
    """

    # Проверяем, существует ли модель с таким ID
    model = db.query(PlantModel).filter(PlantModel.id == model_id).first()
    if not model:
        raise HTTPException(status_code=404, detail="Модель не найдена")

    # Создаём запись измерений в БД
    db_measurement = MeasurementData(
        plant_model_id=model_id,  # Внешний ключ на модель
        period_name=measurement.period_name,  # Название периода (например, "2024-01")
        description=measurement.description,  # Описание периода
        measurements=measurement.measurements  # Список измерений (хранится как JSON)
    )

    return save_record(db, db_measurement)


# GET-эндпоинт для получения всех измерений для модели
@app.get("/api/measurements/{model_id}", response_model=List[MeasurementDataResponse])
def get_measurements(
        model_id: int,  # ID модели
        db: Session = Depends(get_db)  # Сессия БД
):
    """
    Возвращает список всех измерений (по всем периодам) для указанной модели.
    """

    # Запрос: фильтр по plant_model_id, сортировка по умолчанию - по id
    return db.query(MeasurementData).filter(
        MeasurementData.plant_model_id == model_id
    ).all()


# GET-эндпоинт для получения измерений за конкретный период
@app.get("/api/measurements/{model_id}/{period_name}", response_model=MeasurementDataResponse)
def get_measurement_by_period(
        model_id: int,  # ID модели
        period_name: str,  # Название периода из URL
        db: Session = Depends(get_db)  # Сессия БД
):
    """
    Возвращает измерения для конкретной модели и конкретного периода.
    """

    # Запрос с двумя условиями фильтрации
    measurement = db.query(MeasurementData).filter(
        MeasurementData.plant_model_id == model_id,  # Условие 1: ID модели
        MeasurementData.period_name == period_name  # Условие 2: название периода
    ).first()  # Берём первую (и единственную) запись

    # Если данные не найдены
    if not measurement:
        raise HTTPException(status_code=404, detail="Данные не найдены")

    return measurement


# GET-эндпоинт для получения визуализации модели (структуры)
# response_model не указан - значит возвращаем произвольный JSON
@app.get("/api/plant-models/{model_id}/visualization")
def get_model_visualization(
        model_id: int,  # ID модели
        db: Session = Depends(get_db)  # Сессия БД
):
    """
    Возвращает данные модели в формате, удобном для визуализации.
    Используется фронтендом для отображения графа потоков.
    """

    # Ищем модель по ID
    model = db.query(PlantModel).filter(PlantModel.id == model_id).first()
    if not model:
        raise HTTPException(status_code=404, detail="Модель не найдена")

    # Возвращаем обогащённый объект со статистикой
    return {
        "id": model.id,  # ID модели
        "name": model.name,  # Название
        "flows": model.flows,  # Список потоков
        "nodes": model.nodes,  # Список узлов
        "stats": {  # Статистика модели
            "flow_count": len(model.flows),  # Количество потоков
            "node_count": len(model.nodes)  # Количество узлов
        }
    }


def calculation_payload(
    request: ReconcileRequest | CalculationInput, db: Session = Depends(get_db)
):
    """Для калькулятора используем входные данные, для периода подставляем показания из БД."""
    if isinstance(request, CalculationInput):
        return request.model_dump()

    model = get_plant_model(request.plant_model_id, db)
    period = get_measurement_by_period(model.id, request.period_name, db)
    values = {m["flow_id"]: m["value"] for m in period.measurements}
    return {
        "flows": [
            {**flow, "measured_value": values.get(flow["id"], flow["measured_value"])}
            for flow in model.flows
        ],
        "nodes": model.nodes,
        "constraints": model.constraints,
    }


async def call_solver(operation, payload):
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(f"{SOLVER_URL}/api/v1/{operation}", json=payload)
    except httpx.TimeoutException as exc:
        raise HTTPException(504, "Сервис расчёта не ответил за 30 секунд") from exc
    except httpx.RequestError as exc:
        raise HTTPException(502, "Сервис расчёта недоступен") from exc

    try:
        result = response.json()
    except ValueError as exc:
        raise HTTPException(502, "Некорректный ответ сервиса расчёта") from exc
    if not isinstance(result, dict):
        raise HTTPException(502, "Некорректный ответ сервиса расчёта")
    if response.status_code != 200:
        raise HTTPException(response.status_code, result.get("detail", "Ошибка расчёта"))
    return result


@app.post("/api/reconcile")
async def reconcile(payload: dict = Depends(calculation_payload)):
    """Сведение баланса по модели или по сохранённому периоду."""
    return await call_solver("reconcile", payload)


@app.post("/api/detect-errors")
async def detect_errors(payload: dict = Depends(calculation_payload)):
    """Поиск грубых ошибок по модели или по сохранённому периоду."""
    return await call_solver("detect-errors", payload)
