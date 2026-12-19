"""Учебные схемы и воспроизводимые измерения. Все расходы в т/ч."""

import json
import random
from pathlib import Path

from .excel import excel_dataset


DATA = Path(__file__).with_name("data")


def build_model(spec):
    if "branches" in spec:
        branches = spec["branches"]
        values = {int(i): value for i, value in spec["outlets"].items()}
    else:
        # У корня три выхода, у следующих узлов по четыре. Всего 4*N потоков.
        n = spec["node_count"]
        branches = [[1, 2, 3, 4]]
        for i in range(2, n + 1):
            branches.append([i, *range(4 * i - 3, 4 * i + 1)])
        values = {i: 1 + i % 5 for i in range(n + 1, 4 * n + 1)}

    # Считаем входы от конечных выходов к корню, чтобы баланс сходился точно.
    for inlet, *outlets in reversed(branches):
        values[inlet] = sum(values[i] for i in outlets)

    return {
        "name": spec["name"],
        "description": f"Разделение потоков, {len(branches)} узл. Расходы в т/ч. Эталон в смене 1.",
        "flows": [
            {"id": f"X{i}", "name": f"Поток {i}", "measured_value": value,
             "tolerance": 0.1, "min_value": 0, "max_value": 10000}
            for i, value in sorted(values.items())
        ],
        "nodes": [
            {"id": f"N{j}", "name": f"Узел {j}", "equations": [
                {"flow_id": f"X{i}", "sign": 1 if k == 0 else -1}
                for k, i in enumerate(branch)
            ]}
            for j, branch in enumerate(branches, 1)
        ],
        "constraints": [],
    }


def build_period(flows, spec):
    rng = random.Random(spec["noise_seed"]) if "noise_seed" in spec else None
    offsets = spec.get("offsets", {})
    measurements = []
    for flow in flows:
        delta = rng.uniform(-0.05, 0.05) if rng else offsets.get(flow["id"], 0)
        measurements.append({
            "flow_id": flow["id"],
            "value": round(flow["measured_value"] + delta, 4),
        })
    return {"period_name": spec["period_name"], "measurements": measurements}


def datasets():
    models = json.loads((DATA / "models.json").read_text(encoding="utf-8"))
    periods = json.loads((DATA / "periods.json").read_text(encoding="utf-8"))
    for spec in models:
        model = build_model(spec)
        yield model, [build_period(model["flows"], p) for p in periods]
    yield excel_dataset()
