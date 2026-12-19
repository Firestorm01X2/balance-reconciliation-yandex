from pathlib import Path
import random
import json

def generate_model(n_flows=300, n_nodes=100, n_errors=2):
    random.seed(42)
    nodes = []
    flow_ids = [f"X{i}" for i in range(1, n_flows + 1)]
    for j in range(1, n_nodes + 1):
        n_links = random.randint(3, 5)
        indices = random.sample(range(n_flows), n_links)
        equations = []
        for k, idx in enumerate(indices):
            equations.append({"flow_id": flow_ids[idx], "sign": 1 if k == 0 else -1})
        nodes.append({"id": f"N{j}", "name": f"Узел {j}", "equations": equations})

    flows = []
    for i in range(1, n_flows + 1):
        flows.append({
            "id": f"X{i}", "name": f"Поток {i}",
            "measured_value": random.uniform(10, 100),
            "tolerance": random.uniform(0.1, 1.0),
            "min_value": 0, "max_value": 1000
        })

    error_indices = random.sample(range(n_flows), n_errors)
    for idx in error_indices:
        flows[idx]["measured_value"] *= random.uniform(20, 50)
        flows[idx]["tolerance"] = 0.1
    return flows, nodes

model_path = Path(__file__).resolve().parents[1] / "models" / "medium_model.json"
if __name__ == "__main__":
    flows, nodes = generate_model(300, 100, 2)
    with model_path.open("w", encoding="utf-8") as f:
        json.dump({"flows": flows, "nodes": nodes}, f)
    print("✅ medium_model.json создан (300 потоков, 100 узлов)")
