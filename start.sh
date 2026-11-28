#!/bin/sh
set -eu
cd "$(dirname "$0")"
exec .venv/bin/python -m uvicorn lab.app:app --host 127.0.0.1 --port "${LAB_PORT:-8765}"
