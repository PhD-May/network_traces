#!/usr/bin/env bash
# Create a local venv (if needed) and generate cooked-trace PNG plots under plots/.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

export MPLCONFIGDIR="${MPLCONFIGDIR:-$ROOT/.matplotlib}"
export MPLBACKEND="${MPLBACKEND:-Agg}"
mkdir -p "$MPLCONFIGDIR"

if [[ ! -x .venv/bin/python ]]; then
  python3 -m venv .venv
  .venv/bin/pip install -U pip
  .venv/bin/pip install -r scripts/requirements-plots.txt
fi

exec .venv/bin/python scripts/plot_cooked_trace_stats.py "$@"
