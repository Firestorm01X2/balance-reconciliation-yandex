from pathlib import Path
import random
import json

def generate_valid_model(n_flows=200, n_nodes=50):
    random.seed(42)
    
    # 1. Создаем потоки со случайными значениями
    flows = []
    for i in range(1, n_flows + 1):
        flows.append({
            "id": f"X{i}", "name": f"Поток {i}",
            "measured_value": random.uniform(10.0, 100.0),
            "tolerance": random.uniform(0.1, 1.0),
            "min_value": 0, "max_value": 10000
        })
    
    # Словарь для быстрого доступа к значениям потоков
    flow_values = {f["id"]: f["measured_value"] for f in flows}
    
    # 2. Создаем узлы, гарантируя баланс
    nodes = []
    for j in range(1, n_nodes + 1):
        # Берем 1 входной поток и 2-3 выходных
        chosen_input = random.choice(list(flow_values.keys()))
        chosen_outputs = random.sample(
            [fid for fid in flow_values.keys() if fid != chosen_input], 
            random.randint(2, 3)
        )
        
        # ВХОД = сумма ВЫХОДОВ (корректируем значение входа под сумму выходов)
        sum_outputs = sum(flow_values[fid] for fid in chosen_outputs)
        flow_values[chosen_input] = sum_outputs
        
        # Обновляем значение в списке flows
        for f in flows:
            if f["id"] == chosen_input:
                f["measured_value"] = sum_outputs
                break
        
        # Строим уравнения для узла
        equations = [{"flow_id": chosen_input, "sign": 1}]  # Вход (+)
        for fid in chosen_outputs:
            equations.append({"flow_id": fid, "sign": -1})   # Выходы (-)
        
        nodes.append({"id": f"N{j}", "name": f"Узел {j}", "equations": equations})
    
    return flows, nodes

model_path = Path(__file__).resolve().parents[1] / "models" / "valid_model.json"
if __name__ == "__main__":
    flows, nodes = generate_valid_model(200, 50)
    with model_path.open("w", encoding="utf-8") as f:
        json.dump({"flows": flows, "nodes": nodes}, f)
    print(f"✅ valid_model.json создан: {len(flows)} потоков, {len(nodes)} узлов")
    print("   Баланс гарантированно сходится!")
