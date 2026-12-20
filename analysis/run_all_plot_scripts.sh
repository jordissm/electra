#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Use the active environment even if a system python3 precedes it on PATH.
if [[ -z "${PYTHON:-}" ]]; then
  environment="${VIRTUAL_ENV:-${CONDA_PREFIX:-}}"
  if [[ -n "$environment" && -x "$environment/bin/python" ]]; then
    PYTHON="$environment/bin/python"
  else
    PYTHON=python3
  fi
fi
exec "$PYTHON" "${SCRIPT_DIR}/run_all_plot_scripts.py" "$@"
