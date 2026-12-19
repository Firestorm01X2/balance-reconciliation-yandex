import json
import os
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .datasets import datasets
from .excel import MODEL_NAME, PERIOD_NAME, check_excel_result


def request(path, payload=None):
    base = os.getenv("DATABASE_SERVICE_URL", "http://127.0.0.1:8001").rstrip("/")
    data = json.dumps(payload).encode() if payload is not None else None
    req = Request(base + path, data=data, headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=10) as response:
        return json.load(response)


def populate():
    models = {m["name"]: m for m in request("/api/plant-models") if m["version"] == 1}
    for model, periods in datasets():
        name = model["name"]
        saved = models.get(name)
        if saved is None:
            saved = request("/api/plant-models", model)
        elif any(saved[field] != model[field] for field in ("flows", "nodes", "constraints")):
            raise RuntimeError(f"{name} уже существует с другой схемой. Загрузка остановлена.")

        path = f"/api/measurements/{saved['id']}"
        existing = {p["period_name"] for p in request(path)}
        added = 0
        for period in periods:
            if period["period_name"] not in existing:
                request(path, period)
                added += 1
        print(f"{name} (id={saved['id']}) — добавлено смен: {added}")
        if name == MODEL_NAME:
            result = request("/api/reconcile", {
                "plant_model_id": saved["id"], "period_name": PERIOD_NAME,
            })
            check_excel_result(result)
            print(f"Excel: проверены 7 потоков, 3 узла, C34 = {result['weighted_sum_squares']:.8f}")


def main():
    deadline = time.monotonic() + 120
    while True:
        try:
            request("/health")
            populate()
            return
        except (URLError, TimeoutError, ConnectionError) as exc:
            # После 409 от параллельной Job перечитываем уже сохранённые записи.
            if isinstance(exc, HTTPError) and exc.code != 409 and exc.code < 500:
                raise
            if time.monotonic() >= deadline:
                raise
            print(f"Повтор загрузки через 3 с. Причина: {exc}")
            time.sleep(3)


if __name__ == "__main__":
    main()
