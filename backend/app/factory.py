"""
Паттерн Factory — фабрика солверов.

Централизованно создаёт BalanceSolver с нужной стратегией.
"""
from .strategies import (
    OptimizationStrategy,
    SLSQPStrategy,
    TrustConstrStrategy,
)


class SolverFactory:
    """Фабрика для создания солверов с разными стратегиями"""
    
    # Реестр стратегий
    _strategies = {
        'slsqp': SLSQPStrategy,
        'trust-constr': TrustConstrStrategy,
    }
    
    @classmethod
    def create_strategy(cls, method: str) -> OptimizationStrategy:
        """
        Создать стратегию по имени.
        
        Параметры:
        - method: 'slsqp' или 'trust-constr'
        
        Возвращает: объект стратегии
        """
        method_lower = method.lower()
        if method_lower not in cls._strategies:
            available = ', '.join(cls._strategies.keys())
            raise ValueError(
                f"Неизвестный метод: {method}. Доступные: {available}"
            )
        return cls._strategies[method_lower]()
    
    @classmethod
    def create_solver(cls, method: str = 'slsqp'):
        """
        Создать BalanceSolver с указанной стратегией.
        
        Параметры:
        - method: 'slsqp' или 'trust-constr'
        
        Возвращает: объект BalanceSolver
        """
        from .qp_solver import BalanceSolver
        strategy = cls.create_strategy(method)
        return BalanceSolver(strategy=strategy)
    
    @classmethod
    def available_methods(cls) -> list:
        """Вернуть список доступных методов."""
        return list(cls._strategies.keys())
