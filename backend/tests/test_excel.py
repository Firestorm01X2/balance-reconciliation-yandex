from app.qp_solver import BalanceSolver
from seed.excel import REFERENCE, check_excel_result, excel_dataset


def test_reconcile_original_excel_sheet_2():
    model, _ = excel_dataset()
    result = BalanceSolver().solve(model["flows"], model["nodes"], model["constraints"])
    check_excel_result(result)
    # В GTst солвер использует σ = допуск / 1,96, в C34 делитель — сам допуск.
    expected_gt = REFERENCE["weighted_sum"] * 1.96**2 / REFERENCE["chi_square_limit"]
    assert abs(result["global_test"] - expected_gt) < 1e-7
