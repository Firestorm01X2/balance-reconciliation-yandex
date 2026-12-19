FROM python:3.11-slim
WORKDIR /app
COPY __init__.py datasets.py excel.py seed.py ./seed/
COPY data ./seed/data
USER 10001
CMD ["python", "-u", "-B", "-m", "seed.seed"]
