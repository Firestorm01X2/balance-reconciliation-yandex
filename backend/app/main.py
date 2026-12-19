from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List

from .schemas import BalanceRequest, BalanceResponse, BalancedFlow
from .logger_config import setup_logger
from .container import Container
from .parallel_solver import solve_batch, detect_batch, shutdown as shutdown_parallel

logger = setup_logger(__name__)
container = Container()

app = FastAPI(title="Balance Reconciliation Service", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---- Pydantic-модели для батча ----

class BatchTaskRequest(BalanceRequest):
    """Одна задача батча: всё как BalanceRequest + выбор стратегии."""
    method: str = "slsqp"


class BatchRequest(BaseModel):
    tasks: List[BatchTaskRequest]


# ---- Жизненный цикл ----

@app.on_event("shutdown")
def shutdown_event():
    """Корректно гасим пул процессов при остановке приложения."""
    shutdown_parallel()


# ---- Существующие эндпоинты (не меняем) ----

@app.get("/health")
async def health_check():
    logger.info("Health check")
    return {"status": "healthy", "version": "1.0.0"}


@app.post("/api/v1/reconcile", response_model=BalanceResponse)
async def reconcile_balance(request: BalanceRequest):
    """Расчёт баланса потоков (одна задача, через DI-контейнер)."""
    logger.info(f"Запрос на балансировку: {len(request.flows)} потоков, {len(request.nodes)} узлов")

    flow_ids = {f.id for f in request.flows}
    for node in request.nodes:
        for eq in node.equations:
            if eq.flow_id not in flow_ids:
                error_msg = f"Поток {eq.flow_id} не найден в узле {node.id}"
                logger.error(error_msg)
                raise HTTPException(status_code=400, detail=error_msg)

    flows = [f.dict() for f in request.flows]
    nodes = [n.dict() for n in request.nodes]
    constraints = [c.dict() for c in request.constraints] if request.constraints else None

    solver = container.solver()
    try:
        result = solver.solve(flows, nodes, constraints)
    except Exception as e:
        logger.error(f"Ошибка расчёта: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Внутренняя ошибка расчёта")

    if result['status'] != 'success':
        error_msg = result.get('message', 'Ошибка решения')
        logger.warning(f"Расчёт не удался: {error_msg}")
        raise HTTPException(status_code=400, detail=error_msg)

    logger.info(f"Баланс рассчитан: GTst={result.get('global_test', 'N/A')}")
    return BalanceResponse(
        status=result['status'],
        balanced_flows=[BalancedFlow(**f) for f in result['balanced_flows']],
        weighted_sum_squares=result['weighted_sum_squares'],
        max_disbalance=result['max_disbalance'],
        iterations=result['iterations'],
        global_test=result.get('global_test'),
        global_test_limit=result.get('global_test_limit'),
        global_test_original=result.get('global_test_original'),
        is_consistent=result.get('is_consistent'),
        degrees_of_freedom=result.get('degrees_of_freedom')
    )


@app.post("/api/v1/detect-errors")
async def detect_gross_errors(request: BalanceRequest):
    """Поиск грубых ошибок методом GED (одна задача, через DI-контейнер)."""
    logger.info(f"Запрос на поиск ошибок: {len(request.flows)} потоков")

    flow_ids = {f.id for f in request.flows}
    for node in request.nodes:
        for eq in node.equations:
            if eq.flow_id not in flow_ids:
                error_msg = f"Поток {eq.flow_id} не найден в узле {node.id}"
                logger.error(error_msg)
                raise HTTPException(status_code=400, detail=error_msg)

    flows = [f.dict() for f in request.flows]
    nodes = [n.dict() for n in request.nodes]
    constraints = [c.dict() for c in request.constraints] if request.constraints else None

    solver = container.solver()
    try:
        result = solver.detect_gross_errors(flows, nodes, constraints)
    except Exception as e:
        logger.error(f"Ошибка GED: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Внутренняя ошибка поиска ошибок")

    logger.info(f"GED завершён: {result.get('message', '')}")
    return result


# ---- НОВЫЕ батчевые эндпоинты (параллельные) ----

def _validate_request(t: BalanceRequest) -> None:
    flow_ids = {f.id for f in t.flows}
    for node in t.nodes:
        for eq in node.equations:
            if eq.flow_id not in flow_ids:
                raise HTTPException(
                    status_code=400,
                    detail=f"Поток {eq.flow_id} не найден в узле {node.id}",
                )


def _to_task(t: BatchTaskRequest) -> dict:
    return {
        "flows": [f.dict() for f in t.flows],
        "nodes": [n.dict() for n in t.nodes],
        "constraints": [c.dict() for c in t.constraints] if t.constraints else None,
        "method": t.method,
    }


@app.post("/api/v1/reconcile/batch")
def reconcile_batch(request: BatchRequest):
    """
    Параллельная балансировка нескольких независимых задач.
    Использует ProcessPoolExecutor — реальное ускорение на CPU-bound задачах.
    """
    for t in request.tasks:
        _validate_request(t)
    tasks = [_to_task(t) for t in request.tasks]
    results = solve_batch(tasks)
    return {"results": results}


@app.post("/api/v1/detect-errors/batch")
def detect_errors_batch(request: BatchRequest):
    """Параллельный поиск грубых ошибок для нескольких независимых наборов."""
    for t in request.tasks:
        _validate_request(t)
    tasks = [_to_task(t) for t in request.tasks]
    results = detect_batch(tasks)
    return {"results": results}
