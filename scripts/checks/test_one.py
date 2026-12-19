from pathlib import Path
import json
import httpx

model_path = Path(__file__).resolve().parents[1] / "models" / "valid_model.json"
with model_path.open("r", encoding="utf-8") as f:
    data = json.load(f)

task = {"flows": data["flows"], "nodes": data["nodes"], "method": "slsqp"}

with httpx.Client(timeout=60) as client:
    r = client.post("http://localhost:8000/api/v1/reconcile", json=task)
    print(f"Status: {r.status_code}")
    if r.status_code == 200:
        print(f"Global test: {r.json().get('global_test')}")
    else:
        print(f"Error: {r.text}")
