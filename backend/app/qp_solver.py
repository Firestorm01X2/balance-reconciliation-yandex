import numpy as np
from scipy.optimize import minimize, Bounds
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

        inv_tols = np.zeros(n)
        for i, tol in enumerate(tols):
            if tol > 0:
                inv_tols[i] = 1.0 / tol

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

                gt_result = self._calc_global_test(Aeq, x0, tols)

                return to_python({
                    'status': 'success',
                    'balanced_flows': balanced_flows,
                    'weighted_sum_squares': float(np.sum(((result.x - x0) * inv_tols) ** 2)),
                    'max_disbalance': 0.0,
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

    def _calc_global_test(self, Aeq, x0, tolerances):
        n = len(x0)
        m = Aeq.shape[0]
        coef_delta = 1.96
        xStd = np.array(tolerances) / coef_delta
        xSigma = np.diag(xStd ** 2)
        r = Aeq @ x0
        V = Aeq @ xSigma @ Aeq.T

        try:
            GT_original = float(r.T @ pinv(V) @ r)
        except:
            GT_original = 0.0

        alpha = 0.05
        degrees_of_freedom = m
        GT_limit = float(stats.chi2.ppf(1 - alpha, degrees_of_freedom))

        if GT_original == 0 and GT_limit == 0:
            GTst = 0.0
        else:
            GTst = GT_original / GT_limit

        is_consistent = GT_original <= GT_limit

        return {
            'GTst': GTst,
            'GT_original': GT_original,
            'GT_limit': GT_limit,
            'degrees_of_freedom': degrees_of_freedom,
            'is_consistent': is_consistent,
        }

    def _calculate_standardized_residuals(self, Aeq, x0, tolerances, balanced_flows):
        coef_delta = 1.96
        sigma = np.array(tolerances) / coef_delta
        x_balanced = np.array([f['balanced_value'] for f in balanced_flows])
        residuals = x0 - x_balanced
        standardized_residuals = residuals / sigma
        return to_python(standardized_residuals)

    def find_gross_errors_full(self, flows, nodes, constraints=None, max_iterations=5):
        """

        """

        # Делаем копии входных данных, чтобы не мутировать оригинальные объекты
        #
        current_flows = [flow.copy() for flow in flows]
        current_nodes = [node.copy() for node in nodes]

        all_results = []
        suspicious_flows = []  # накопленный список найденных подозрительных потоков
        found_flow_ids = set()  # ID уже найденных потоков (защита от повторного добавления)

        for iteration in range(max_iterations):
            # Решаем задачу балансировки на текущем  наборе данных
            result = self.solve(current_flows, current_nodes, constraints)

            # Если решатель не смог отработать  прекращаем поиск
            if result['status'] != 'success':
                break

            # Глобальный тест: > 1.0 означает наличие грубых ошибок
            gtst = result.get('global_test', 1.0)

            # Формируем результат текущей итерации
            iteration_result = {
                'iteration': iteration + 1,
                'gtst': gtst,
                'is_consistent': result.get('is_consistent', True),
                'balanced_flows': result.get('balanced_flows', []),
                'suspicious_in_this_iteration': []
            }

            # Если gtst <= 1.0 — данные согласованы, искать больше нечего
            if gtst <= 1.0:
                iteration_result['message'] = 'Данные согласованы'
                all_results.append(iteration_result)
                break

            # --- Вычисление невязок для поиска самого "плохого" потока ---

            # Матрица ограничений (кэшируется, чтобы не пересчитывать одинаковые наборы)
            balanced_flows = result['balanced_flows']
            Aeq = self._build_matrix_cached(
                current_nodes,
                [f['id'] for f in current_flows],
                len(current_flows)
            )
            # Вектор измеренных значений и вектор допусков
            x0 = np.array([f['measured_value'] for f in current_flows])
            tols = np.array([f['tolerance'] for f in current_flows])

            # Стандартизированные невязки: показывают, насколько сильно
            # каждый поток отклоняется от сбалансированного значения
            # с учётом его допуска
            standardized_residuals = self._calculate_standardized_residuals(
                Aeq, x0, tols, balanced_flows
            )

            # Берём поток с максимальной по модулю невязкой
            max_idx = np.argmax(np.abs(standardized_residuals))
            max_residual = standardized_residuals[max_idx]
            threshold = 2.5  # порог подозрительности

            if abs(max_residual) > threshold:
                # Поток действительно подозрительный — запоминаем его
                flow_id = current_flows[max_idx]['id']

                # Добавляем в список только если ещё не находили избегаем дублей
                if flow_id not in found_flow_ids:
                    found_flow_ids.add(flow_id)
                    suspicious_flow = current_flows[max_idx].copy()
                    suspicious_flow['standardized_residual'] = float(max_residual)
                    suspicious_flow['iteration_found'] = iteration + 1
                    suspicious_flows.append(suspicious_flow)

                # Сохраняем информацию об итерации
                iteration_result['suspicious_in_this_iteration'] = [{
                    'id': flow_id,
                    'standardized_residual': float(max_residual),
                    'iteration': iteration + 1
                }]
                iteration_result['message'] = f'Найден подозрительный поток: {flow_id}'

                # Отключаемпоток от поиска: сильно увеличиваем допуск,
                # чтобы он перестал влиять на gtst и невязки на следующих итерациях
                current_flows[max_idx]['tolerance'] = current_flows[max_idx]['tolerance'] * 10
            else:
                # Ни один поток не превысил порог считаем поиск завершённым
                iteration_result['message'] = 'Подозрительных потоков не найдено'
                all_results.append(iteration_result)
                break

            all_results.append(iteration_result)

        # Возвращаем
        return to_python({
            'suspicious_flows': suspicious_flows,
            'iterations': len(all_results),
            'final_gtst': all_results[-1]['gtst'] if all_results else 1.0,
            'is_consistent_final': all_results[-1]['is_consistent'] if all_results else True,
            'iteration_details': all_results
        })
    def detect_gross_errors(self, flows, nodes, constraints=None):
        result = self.find_gross_errors_full(flows, nodes, constraints, max_iterations=5)

        if result['suspicious_flows']:
            return to_python({
                'has_errors': True,
                'suspicious_flows': result['suspicious_flows'],
                'message': f"Обнаружено {len(result['suspicious_flows'])} подозрительных измерений",
                'details': result
            })
        else:
            return to_python({
                'has_errors': False,
                'suspicious_flows': [],
                'message': "Грубых ошибок не обнаружено",
                'details': result
            })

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
