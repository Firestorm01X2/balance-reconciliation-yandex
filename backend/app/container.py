"""
DI-контейнер для приложения.
"""
from dependency_injector import containers, providers
from .factory import SolverFactory


class Container(containers.DeclarativeContainer):
    """Контейнер зависимостей."""

    # Солвер с SLSQP стратегией (Singleton — один на всё приложение)
    solver = providers.Singleton(
        SolverFactory.create_solver,
        method='slsqp'
    )
