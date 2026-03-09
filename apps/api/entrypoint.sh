#!/bin/bash
set -e

echo "Installing llm-gateway package..."
pip install -q -e /packages/llm-gateway

# If arguments are provided, execute them directly (used by migrator service)
if [ $# -gt 0 ]; then
  exec "$@"
fi

echo "Running Alembic migrations..."
alembic upgrade head

echo "Starting API server..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
