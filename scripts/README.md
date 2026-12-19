# Вспомогательные скрипты

Команды ниже выполняются из корня проекта. Скрипты определяют пути к данным и backend по своему расположению, поэтому в PyCharm можно оставить рабочую папку по умолчанию.

| Папка | Содержимое |
| --- | --- |
| benchmarks | Замеры времени и сравнение солверов |
| generators | Генерация JSON-моделей |
| models | Восемь готовых входных моделей |
| profiling | Профилирование CPU и памяти |
| profiling/results | Файлы cProfile с расширением .prof |
| checks | Ручные проверки HTTP API |

## Проверка работающего солвера

Запустите Docker Desktop и в PowerShell выполните

```powershell
docker compose up -d --build --wait
python -m pip install httpx
python scripts/checks/test_one.py
python scripts/benchmarks/benchmark_100.py
python scripts/checks/test_equivalence.py
```

Большинство HTTP-скриптов обращается к localhost:8000. Как и в исходном проекте, benchmark_large.py использует localhost:8082 и light_model.json. Для локального Compose на порту 8000 ту же модель читает benchmark_light.py.

## Генерация и профилирование

Все модели уже входят в архив. Запуск генератора перезаписывает соответствующий файл в scripts/models. Например, команда ниже обновит tiny_model.json.

```powershell
python scripts/generators/gen_tiny.py
```

Для запуска профилировщиков и сравнения солверов из отдельного виртуального окружения Python выполните

```powershell
python -m pip install -r backend/requirements.txt memory-profiler "pulp[cbc]>=4"
python scripts/profiling/profile_cpu.py
python scripts/profiling/profile_memory.py
python scripts/benchmarks/compare_solvers.py
```

Сценарий profile_large_timeout.py использует SIGALRM, поэтому ему нужна среда с поддержкой этого сигнала, например Linux или WSL. Для Windows можно использовать profile_large.py без тайм-аута.

Основные автотесты остались в backend/tests и database_service/tests. Скрипты из checks требуют запущенного солвера и выполняются отдельно.
