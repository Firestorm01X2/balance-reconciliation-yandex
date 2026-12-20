#!/usr/bin/env bash
set -euo pipefail

case "$1" in
  backend)
    python -m pip install -r backend/requirements.txt pytest httpx
    python -m pytest -q backend/tests
    ;;
  database_service)
    cd database_service
    python -m pip install -r requirements.txt pytest
    python -m pytest -q tests
    ;;
  seed)
    python -m unittest -v seed.test_seed
    ;;
  *)
    echo "Expected backend, database_service or seed" >&2
    exit 2
    ;;
esac
