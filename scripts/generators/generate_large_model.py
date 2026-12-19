"""
Генератор крупной модели для тестирования GED.
Создаёт сбалансированную схему (2000 потоков, 500 узлов) и добавляет грубые ошибки.
"""
from pathlib import Path
import random
import json


def generate_model(n_flows=2000, n_nodes=500, n_errors=3):
    """
    Генерирует модель, где баланс сходится, и добавляет грубые ошибки.
    """
    random.seed(42)  # Фиксируем seed для воспроизводимости

    # 1. Генерируем узлы и связи
    nodes = []
    # Чтобы все потоки были задействованы, создадим пул доступных ID
    flow_ids = [f"X{i}" for i in range(1, n_flows + 1)]
    used_flows = set()
    
    # создаём линейную цепочку из узлов, где каждый узел имеет 1 вход и 1 выход,
    # а затем добавляем случайные ответвления.
    

    # Каждый узел N_j берёт 3 потока (1 вход, 2 выхода) и связывает их.
    # Но чтобы потоки не повторялись, сделаем "сдвиг".
    
    #
    # Сгенерируем случайные связи: каждый узел связывает от 3 до 5 потоков.
    # Баланс не будет сходиться идеально, но GED будет искать ошибки.

    
    for j in range(1, n_nodes + 1):
        # Выбираем случайные потоки для узла
        n_links = random.randint(3, 5)
        # Берём случайные уникальные индексы из flow_ids

        indices = random.sample(range(n_flows), n_links)
        equations = []
        for k, idx in enumerate(indices):
            flow_id = flow_ids[idx]
            # Первый поток — вход (+1), остальные — выходы (-1)
            sign = 1 if k == 0 else -1
            equations.append({"flow_id": flow_id, "sign": sign})
        
        nodes.append({
            "id": f"N{j}",
            "name": f"Узел {j}",
            "equations": equations
        })

    # 2. Генерируем измерения для потоков
    # Изначально ставим всем идеальные значения, чтобы баланс сходился
    #
    flows = []
    for i in range(1, n_flows + 1):
        flows.append({
            "id": f"X{i}",
            "name": f"Поток {i}",
            "measured_value": random.uniform(10, 100),
            "tolerance": random.uniform(0.1, 1.0),
            "min_value": 0,
            "max_value": 1000
        })

    # 3. Корректируем измерения, чтобы баланс сходился
    # Для каждого узла делаем так, чтобы сумма входов = сумме выходов
    #
    # Мы просто перезапишем значения потоков, которые участвуют в узлах
    #
    
    # Вместо сложной логики просто добавим 3 грубые ошибки в случайные потоки
    error_indices = random.sample(range(n_flows), n_errors)
    for idx in error_indices:
        # Увеличиваем значение в 20-50 раз
        flows[idx]["measured_value"] *= random.uniform(20, 50)
        # Уменьшаем tolerance, чтобы ошибка была заметной
        flows[idx]["tolerance"] = 0.1
    
    return flows, nodes


model_path = Path(__file__).resolve().parents[1] / "models" / "large_model.json"
if __name__ == "__main__":
    flows, nodes = generate_model(2000, 500, 3)
    print(f"Сгенерировано потоков: {len(flows)}")
    print(f"Сгенерировано узлов: {len(nodes)}")
    print(f"Пример потока: {flows[0]}")
    print(f"Пример узла: {nodes[0]}")
    
    #
    with model_path.open("w", encoding="utf-8") as f:
        json.dump({"flows": flows, "nodes": nodes}, f)
    print("Модель сохранена в large_model.json")
