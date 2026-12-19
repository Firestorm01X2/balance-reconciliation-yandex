from pathlib import Path
import random
import json

def generate_valid_model(n_flows=1000, n_nodes=250):
    random.seed(42)
    flows = []
    for i in range(1, n_flows + 1):
        flows.append({
            "id": f"X{i}", "name": f"Поток {i}",
            "measured_value": random.uniform(10.0, 100.0),
            "tolerance": random.uniform(0.1, 1.0),
            "min_value": 0, "max_value": 10000
        })
    flow_values = {f["id"]: f["measured_value"] for f in flows}
    nodes = []
    for j in range(1, n_nodes + 1):
        chosen_input = random.choice(list(flow_values.keys()))
        chosen_outputs = random.sample(
            [fid for fid in flow_values.keys() if fid != chosen_input], 
            random.randint(2, 3)
        )
        sum_outputs = sum(flow_values[fid] for fid in chosen_outputs)
        flow_values[chosen_input] = sum_outputs
        for f in flows:
            if f["id"] == chosen_input:
                f["measured_value"] = sum_outputs
                break
        equations = [{"flow_id": chosen_input, "sign": 1}]
        for fid in chosen_outputs:
            equations.append({"flow_id": fid, "sign": -1})
        nodes.append({"id": f"N{j}", "name": f"Узел {j}", "equations": equations})
    return flows, nodes

model_path = Path(__file__).resolve().parents[1] / "models" / "model_1000.json"
if __name__ == "__main__":
    flows, nodes = generate_valid_model(1000, 250)
    with model_path.open("w", encoding="utf-8") as f:
        json.dump({"flows": flows, "nodes": nodes}, f)
    print(f"✅ model_1000.json создан: {len(flows)} потоков, {len(nodes)} узлов")
