from abc import ABC, abstractmethod
from scipy.optimize import minimize


class OptimizationStrategy(ABC):
    @abstractmethod
    def optimize(self, objective, x0, jacobian, cons, bounds):
        pass
    
    @abstractmethod
    def get_name(self) -> str:
        pass


class SLSQPStrategy(OptimizationStrategy):
    def optimize(self, objective, x0, jacobian, cons, bounds):
        # cons здесь уже содержит 'jac' (матрицу ограничений), переданную из солвера
        return minimize(
            objective, x0,
            method='SLSQP',
            jac=jacobian,
            constraints=cons,
            bounds=bounds,
            options={'maxiter': 500, 'disp': False}
        )
    
    def get_name(self) -> str:
        return 'SLSQP'


class TrustConstrStrategy(OptimizationStrategy):
    def optimize(self, objective, x0, jacobian, cons, bounds):
        return minimize(
            objective, x0,
            method='trust-constr',
            jac=jacobian,
            constraints=cons,
            bounds=bounds,
            options={'maxiter': 500, 'disp': False}
        )
    
    def get_name(self) -> str:
        return 'trust-constr'
