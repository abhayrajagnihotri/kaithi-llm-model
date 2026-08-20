#!/bin/sh
set -e

echo "→ Starting API on 0.0.0.0:8000..."
exec uvicorn src.api.main:app --host 0.0.0.0 --port 8000
