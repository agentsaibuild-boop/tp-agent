#!/bin/bash
set -e

echo "Installing llm-gateway package..."
pip install -q -e /packages/llm-gateway

echo "Starting RQ worker..."
exec rq worker --with-scheduler ingest legislation
