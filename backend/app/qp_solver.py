import numpy as np
from scipy.optimize import Bounds
from scipy import stats
from scipy.linalg import pinv
from typing import List, Dict, Optional
import hashlib
import json

from .strategies import OptimizationStrategy, SLSQPStrategy


def to_python(obj):
    if isinstance(obj, (np.bool_, bool)):
        return bool(obj)
    elif isinstance(obj, (np.integer, int)):
        return int(obj)
    elif isinstance(obj, (np.floating, float)):
        return float(obj)
    elif isinstance(obj, np.ndarray):
        return obj.tolist()
    elif isinstance(obj, dict):
        return {k: to_python(v) for k, v in obj.items()}
    elif isinstance(obj, (list, tuple)):
        return [to_python(i) for i in obj]
    return obj


class BalanceSolver:
    def __init__(self, strategy: Optional[OptimizationStrategy] = None):
        self.strategy = strategy or SLSQPStrategy()
        self._matrix_cache = {}

    def solve(self, flows: List[Dict], nodes: List[Dict],
              constraints: Optional[List[Dict]] = None):
        n = len(flows)
        flow_ids = [f['id'] for f in flows]

        x0 = np.array([f['measured_value'] for f in flows])
        tols = np.array([f['tolerance'] for f in flows])
        lb = np.array([f.get('min_value', 0) for f in flows])
        ub = np.array([f.get('max_value', 10000) for f in flows])

        # Строим плотную матрицу Aeq (500x2000 это 8МБ, терпимо для памяти)
        Aeq = self._build_matrix_cached(nodes, flow_ids, n)
        beq = np.zeros(len(nodes))

        if not n or not (nodes or constraints):
            return {'status': 'failed', 'message': 'Нужны потоки и хотя бы одно уравнение баланса'}
        if not np.all(np.isfinite(tols) & (tols > 0)):
            return {'status': 'failed', 'message': 'Допуски измерений должны быть положительными'}
        inv_tols = 1.0 / tols
        H = np.diag(inv_tols ** 2)
        f = -H @ x0

        if constraints:
            A_extra, b_extra = self._build_constraints(constraints, flow_ids, n)
            if A_extra is not None:
                Aeq = np.vstack([Aeq, A_extra])
                beq = np.hstack([beq, b_extra])

        try:
            bounds = Bounds(lb, ub)

            def objective(x):
                return 0.5 * x @ H @ x + f @ x

            jacobian = lambda x: H @ x + f

            # ВАЖНО: передаем матрицу Aeq как якобиан ограничений!
            cons = {
                'type': 'eq', 
                'fun': lambda x: Aeq @ x - beq,
                'jac': lambda x: Aeq  # <--- Это спасает от 36 секунд
            }

            result = self.strategy.optimize(
                objective, x0, jacobian, cons, bounds
            )

            if result.success:
                balanced_flows = []
                for i, flow in enumerate(flows):
                    balanced_flows.append({
                        'id': flow['id'],
                        'name': flow['name'],
                        'original_value': float(x0[i]),
                        'balanced_value': float(result.x[i]),
                        'correction': float(result.x[i] - x0[i]),
                        'relative_error': abs(result.x[i] - x0[i]) / x0[i] * 100 if x0[i] != 0 else 0
                    })

                gt_result = self._calc_global_test(Aeq, beq, x0, tols)

                return to_python({
                    'status': 'success',
                    'balanced_flows': balanced_flows,
                    'weighted_sum_squares': float(np.sum(((result.x - x0) * inv_tols) ** 2)),
                    'max_disbalance': float(np.max(np.abs(Aeq @ result.x - beq))),
                    'iterations': result.nit,
                    'method': self.strategy.get_name(),
                    'global_test': gt_result['GTst'],
                    'global_test_limit': gt_result['GT_limit'],
                    'global_test_original': gt_result['GT_original'],
                    'is_consistent': gt_result['is_consistent'],
                    'degrees_of_freedom': gt_result['degrees_of_freedom'],
                })
            else:
                return {'status': 'failed', 'message': 'Решение не найдено'}
        except Exception as e:
            return {'status': 'error', 'message': str(e)}

    def _calc_global_test(self, Aeq, beq, x0, tolerances):
        # Проверяем исходные измерения по тем же уравнениям, что и при оптимизации.
        residual = Aeq @ x0 - beq
        variances = (tolerances / 1.96) ** 2
        covariance = (Aeq * variances) @ Aeq.T
        inverse, rank = pinv(covariance, return_rank=True)
        if not rank:
            raise ValueError("Глобальный тест не определён для нулевого ранга")
        statistic = float(residual.T @ inverse @ residual)
        if not np.isfinite(statistic):
            raise ValueError("Не удалось вычислить глобальный тест")
        limit = float(stats.chi2.ppf(0.95, rank))
        return {
            'GTst': statistic / limit,
            'GT_original': statistic,
            'GT_limit': limit,
            'degrees_of_freedom': rank,
            'is_consistent': statistic <= limit,
        }

    def find_gross_errors_full(self, flows, nodes, constraints=None, max_iterations=5):
        """На каждой итерации уменьшаем вес наиболее подозрительного измерения."""
        if max_iterations < 1:
            raise ValueError("Число итераций должно быть положительным")
        current_flows = [flow.copy() for flow in flows]
        history = []
        suspects = {}

        for iteration in range(1, max_iterations + 1):
            result = self.solve(current_flows, nodes, constraints)
            if result['status'] != 'success':
                return {
                    'status': result['status'],
                    'message': f"Поиск прерван на итерации {iteration}. {result['message']}",
                    'iterations': len(history),
                    'iteration_details': history,
                    'is_consistent_final': None,
                    'final_gtst': None,
                    'suspicious_flows': list(suspects.values()),
                }

            balanced = result['balanced_flows']
            step = {
                'iteration': iteration,
                'gtst': result['global_test'],
                'is_consistent': result['is_consistent'],
                'balanced_flows': balanced,
                'suspicious_in_this_iteration': [],
            }
            history.append(step)
            if step['is_consistent']:
                step['message'] = 'Данные согласованы'
                break

            tolerances = np.array([f['tolerance'] for f in current_flows])
            corrections = np.array([f['correction'] for f in balanced])
            residuals = -corrections / (tolerances / 1.96)
            index = np.argmax(np.abs(residuals))
            residual = float(residuals[index])
            if abs(residual) <= 2.5:
                step['message'] = 'Не удалось локализовать источник невязки'
                break

            flow = current_flows[index]
            flow_id = flow['id']
            if flow_id not in suspects:
                suspects[flow_id] = dict(flow, standardized_residual=residual, iteration_found=iteration)
            step['suspicious_in_this_iteration'] = [{
                'id': flow_id, 'standardized_residual': residual, 'iteration': iteration,
            }]
            step['message'] = f'Найден подозрительный поток: {flow_id}'
            flow['tolerance'] *= 10

        # В последнем сведении учтены изменения весов предыдущих итераций.
        for flow in history[-1]['balanced_flows']:
            if flow['id'] in suspects:
                suspects[flow['id']]['balanced_value'] = flow['balanced_value']

        return {
            'status': 'success' if history[-1]['is_consistent'] else 'inconclusive',
            'suspicious_flows': list(suspects.values()),
            'iterations': len(history),
            'final_gtst': history[-1]['gtst'],
            'is_consistent_final': history[-1]['is_consistent'],
            'iteration_details': history,
        }

    def detect_gross_errors(self, flows, nodes, constraints=None):
        result = self.find_gross_errors_full(flows, nodes, constraints)
        suspects = result['suspicious_flows']
        if result['status'] in ('failed', 'error'):
            message = result['message']
            has_errors = None
        elif not result['is_consistent_final']:
            message = "Измерения остаются несогласованными. Проверьте данные и ограничения."
            has_errors = True if suspects else None
        else:
            has_errors = bool(suspects)
            message = (f"Подозрительных измерений: {len(suspects)}" if suspects
                       else "Грубых ошибок не обнаружено")
        return {
            'status': result['status'],
            'has_errors': has_errors,
            'suspicious_flows': suspects,
            'message': message,
            'details': result,
        }

    def _build_matrix(self, nodes: List[Dict], flow_ids: List[str], n: int):
        m = len(nodes)
        Aeq = np.zeros((m, n))
        flow_to_idx = {fid: i for i, fid in enumerate(flow_ids)}

        for i, node in enumerate(nodes):
            for eq in node.get('equations', []):
                flow_id = eq['flow_id']
                sign = eq.get('sign', 1)
                if flow_id in flow_to_idx:
                    Aeq[i, flow_to_idx[flow_id]] += sign
        return Aeq

    def _build_matrix_cached(self, nodes, flow_ids, n):
        key = hashlib.md5(
            (json.dumps(nodes, sort_keys=True) + str(flow_ids)).encode()
        ).hexdigest()
        if key not in self._matrix_cache:
            self._matrix_cache[key] = self._build_matrix(nodes, flow_ids, n)
        return self._matrix_cache[key]

    def _build_constraints(self, constraints: List[Dict], flow_ids: List[str], n: int):
        if not constraints:
            return None, None
        flow_to_idx = {fid: i for i, fid in enumerate(flow_ids)}
        A_extra = []
        b_extra = []
        for constr in constraints:
            row = np.zeros(n)
            for term in constr['terms']:
                flow_id = term['flow_id']
                coeff = term['coefficient']
                if flow_id in flow_to_idx:
                    row[flow_to_idx[flow_id]] = coeff
            b_extra.append(constr.get('rhs', 0))
            A_extra.append(row)
        return np.array(A_extra), np.array(b_extra)
