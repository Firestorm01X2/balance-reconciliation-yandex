"""Контрольный пример с листа «2». Файл Excel для запуска стенда не нужен."""

import json
import math
from pathlib import Path


MODEL_NAME = "[demo] Excel · Пример 1"
PERIOD_NAME = "[demo] Исходные измерения Excel"
REFERENCE = json.loads((Path(__file__).parent / "data/excel.json").read_text(encoding="utf-8"))


def excel_dataset():
    # G8:M8 и G10:M10, без округления до отображаемых трёх знаков.
    flows = [
        {"id": key, "name": "Входной поток" if key == "X1" else f"Поток {key[1:]}",
         "measured_value": row["measured"], "tolerance": row["tolerance"],
         "min_value": 0, "max_value": 10000}
        for key, row in REFERENCE["flows"].items()
    ]
    nodes = [
        {"id": f"N{i}", "name": f"Узел {i}", "equations": [
            {"flow_id": f"X{j}", "sign": sign}
            for j, sign in enumerate(row, 1) if sign
        ]}
        for i, row in enumerate(REFERENCE["matrix"], 1)
    ]
    model = {
        "name": MODEL_NAME, "description": REFERENCE["source"],
        "flows": flows, "nodes": nodes, "constraints": [],
    }
    period = {
        "period_name": PERIOD_NAME,
        "measurements": [{"flow_id": f["id"], "value": f["measured_value"]} for f in flows],
    }
    return model, [period]


def check_excel_result(result):
    """Проверяем ответ солвера по независимым значениям Excel, включая C34."""
    expected = REFERENCE["flows"]
    rows = result["balanced_flows"]
    actual = {f["id"]: f for f in rows}
    if result["status"] != "success" or len(rows) != len(expected) or actual.keys() != expected.keys():
        raise ValueError("Excel: ожидался успешный расчёт семи потоков X1–X7")

    def check(label, value, target, tolerance):
        if not math.isclose(value, target, rel_tol=0, abs_tol=tolerance):
            raise ValueError(f"{label}: получено {value}, в Excel {target}, допуск {tolerance}")

    for key, row in expected.items():
        check(f"{key} до сведения", actual[key]["original_value"], row["measured"], 1e-12)
        check(f"{key} после сведения", actual[key]["balanced_value"], row["reconciled"], 1e-5)
    for i, row in enumerate(REFERENCE["matrix"], 1):
        residual = sum(s * actual[f"X{j}"]["balanced_value"] for j, s in enumerate(row, 1))
        check(f"Невязка узла {i}", residual, 0, 1e-6)
    check("C34", result["weighted_sum_squares"], REFERENCE["weighted_sum"], 1e-7)
    check("C33", result["global_test_limit"], REFERENCE["chi_square_limit"], 1e-7)
    if result["is_consistent"] is not True:
        raise ValueError("Excel: измерения должны быть согласованы")
