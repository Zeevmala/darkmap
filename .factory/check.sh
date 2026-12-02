#!/usr/bin/env bash
# The gate. Deterministic and offline: tests marked slow or network are excluded.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"

cd "$root/pipeline"
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest -q -m "not slow and not network"

if [ -f "$root/web/package.json" ]; then
  cd "$root/web"
  npm run check
fi
