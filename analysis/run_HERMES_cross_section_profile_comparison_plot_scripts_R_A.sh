#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HERMES_DIR="${SCRIPT_DIR}/scripts/HERMES"
PLOT_SCRIPT_DIR="${HERMES_DIR}/cross_section_profile_comparison/R_A"
EXPERIMENTAL_DATA_DIR="${SCRIPT_DIR}/experimental_data"
OUTPUT_DIR="${SCRIPT_DIR}/output/plots/HERMES/cross_section_profile_comparison/R_A"
PYTHON="${PYTHON:-python3}"
FAILURES=0

echo "Running cross-section profile comparison R_A plot scripts for HERMES data..."

run_plot() {
  local script_path="$1"
  local output_filename="$2"
  shift 2

  if ! "${PYTHON}" "${script_path}" \
    --config "${PLOT_SCRIPT_DIR}/RA_vs_zh_inputs.yaml" \
    --data-dir "${EXPERIMENTAL_DATA_DIR}/HERMES/R_A" \
    --output-dir "${OUTPUT_DIR}" \
    --output-filename "${output_filename}" \
    "$@"; then
    echo "[warn] ${script_path##*/} failed; continuing." >&2
    FAILURES=$((FAILURES + 1))
  fi
}

run_plot "${PLOT_SCRIPT_DIR}/plot_RA_vs_zh.py" "RA_vs_zh.pdf" "$@"
run_plot "${HERMES_DIR}/plot_hermes_fig2.py" "RA_fig2.pdf" --comparison cross-section-profile "$@"
run_plot "${HERMES_DIR}/plot_hermes_2011.py" "RA_vs_nu_binned_zh.pdf" --comparison cross-section-profile "$@"

if [[ "${FAILURES}" -gt 0 ]]; then
  echo "${FAILURES} plot(s) failed in ${BASH_SOURCE[0]##*/}." >&2
  exit 1
fi
