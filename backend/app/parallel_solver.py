"""
Параллельный запуск солвера через пул процессов.

Почему процессы, а не потоки:
  - solve() и detect_gross_errors() — CPU-bound (numpy/scipy держат GIL)
  - потоки не дадут ускорения, процессы дадут

Почему НЕ используем DI-контейнер:
  - Container и его провайдеры не picklable → не передать в дочерний процесс
  - _matrix_cache нельзя шарить между процессами
  - каждый процесс создаёт свой BalanceSolver со своей стратегией
"""

import os
from concurrent.futures import ProcessPoolExecutor
from typing import List, Dict, Optional

_MAX_WORKERS = int(os.environ.get("SOLVER_MAX_WORKERS", os.cpu_count() or 4))
_EXECUTOR: Optional[ProcessPoolExecutor] = None


def _get_executor() -> ProcessPoolExecutor:
    global _EXECUTOR
    if _EXECUTOR is None:
        _EXECUTOR = ProcessPoolExecutor(max_workers=_MAX_WORKERS)
    return _EXECUTOR


def _make_solver(method: str):
    """Создаёт солвер внутри дочернего процесса. Импорт локальный — для spawn."""
    from .factory import SolverFactory
    return SolverFactory.create_solver(method=method)


def _run_solve(task: Dict) -> Dict:
    """Одна независимая задача балансировки — в отдельном процессе."""
    solver = _make_solver(task.get("method", "slsqp"))
    return solver.solve(task["flows"], task["nodes"], task.get("constraints"))


def _run_detect(task: Dict) -> Dict:
    """Одна независимая задача поиска грубых ошибок — в отдельном процессе."""
    solver = _make_solver(task.get("method", "slsqp"))
    return solver.detect_gross_errors(task["flows"], task["nodes"], task.get("constraints"))


def solve_batch(tasks: List[Dict]) -> List[Dict]:
    """Параллельно решает список независимых задач балансировки."""
    if not tasks:
        return []
    if len(tasks) == 1:
        return [_run_solve(tasks[0])]
    return list(_get_executor().map(_run_solve, tasks))


def detect_batch(tasks: List[Dict]) -> List[Dict]:
    """Параллельно ищет грубые ошибки в списке независимых наборов."""
    if not tasks:
        return []
    if len(tasks) == 1:
        return [_run_detect(tasks[0])]
    return list(_get_executor().map(_run_detect, tasks))


def shutdown() -> None:
    """Корректно гасит пул при завершении приложения."""
    global _EXECUTOR
    if _EXECUTOR is not None:
        _EXECUTOR.shutdown(wait=True)
        _EXECUTOR = None
