#!/usr/bin/env bash
set -euo pipefail

usage() {
    cat <<EOF
Usage:
  bash slurm-scripts/analysis_submit.sh RUN_ID ANALYSIS_INPUT=FILE.yaml [--skip-indexing] [key=value ...]
  bash slurm-scripts/analysis_submit.sh RUN_ID=<RUN_ID> ANALYSIS_INPUT=FILE.yaml [--skip-indexing] [key=value ...]

Examples:
  bash slurm-scripts/analysis_submit.sh 20 SUBRUN_LABEL=smash ANALYSIS_INPUT="$PWD/utils/analysis-configs/clas_2021_analysis_input.yaml"
  bash slurm-scripts/analysis_submit.sh RUN_ID=6 ANALYSIS_INPUT=/absolute/path/analysis.yaml

Options can also be supplied as environment variables:
  SLURM_CONFIG, PROJECT_ROOT, OUTPUT_HOST, RUNS_DIR, RUN_DIR, ACCOUNT, PARTITION,
  INDEX_TIME_LIMIT, ANALYSIS_TIME_LIMIT, CPUS_PER_TASK, MEMORY, ANALYZER,
  OSCAR_PATTERN, ANALYSIS_INPUT, ANALYSIS_DIR, META_FILE, LOG_DIR, FILE_LIST,
  OUT, SKIP_INDEXING, SUBRUN_LABEL

ANALYSIS_INPUT is required. Cuts, species and histograms come from this YAML.
SMASH profiles receive separate manifests and analysis jobs. ANALYSIS_DIR is
their common parent; custom FILE_LIST, OUT and LOG_DIR must contain {profile}.
Set SKIP_INDEXING=1 to reuse existing nonempty manifests.
EOF
}

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SLURM_CONFIG="${SLURM_CONFIG:-$SCRIPT_DIR/cluster.env}"

if [[ -f "$SLURM_CONFIG" ]]; then
    # shellcheck source=/dev/null
    set +u
    source "$SLURM_CONFIG"
    set -u
fi

# -----------------------------
# Parse positional run id and key=value arguments
# -----------------------------
RUN_ID="${RUN_ID:-}"

for arg in "$@"; do
    case "$arg" in
        -h|--help)
            usage
            exit 0
            ;;
        --skip-indexing)
            export SKIP_INDEXING=1
            ;;
        *=*)
            key="${arg%%=*}"
            val="${arg#*=}"
            export "$key"="$val"
            case "$key" in
                RUN_ID)
                    RUN_ID="$val"
                    ;;
            esac
            ;;
        *)
            if [[ -z "$RUN_ID" ]]; then
                RUN_ID="$arg"
            else
                echo "Warning: ignoring extra positional argument '$arg'" >&2
            fi
            ;;
    esac
done

if [[ -z "$RUN_ID" && -n "${RUN_DIR:-}" ]]; then
    RUN_ID="$(basename "$RUN_DIR")"
fi

if [[ -z "$RUN_ID" ]]; then
    usage >&2
    echo >&2
    echo "Error: provide a run ID." >&2
    exit 1
fi

# -----------------------------
# User-tunable parameters
# -----------------------------
PROJECT_ROOT="${PROJECT_ROOT:-$(cd "$SCRIPT_DIR/.." && pwd)}"
OUTPUT_HOST="${OUTPUT_HOST:-$PROJECT_ROOT/output}"
RUNS_DIR="${RUNS_DIR:-$OUTPUT_HOST/runs}"

JOB_NAME="${JOB_NAME:-${JOB_NAME_PREFIX:-electra}:analysis}"
ACCOUNT="${ACCOUNT:-qgp}"
PARTITION="${PARTITION:-qgp}"
INDEX_TIME_LIMIT="${INDEX_TIME_LIMIT:-01:00:00}"
ANALYSIS_TIME_LIMIT="${ANALYSIS_TIME_LIMIT:-${DEFAULT_TIME_LIMIT:-12:00:00}}"
CPUS_PER_TASK="${CPUS_PER_TASK:-${DEFAULT_CPUS_PER_TASK:-1}}"
MEMORY="${MEMORY:-${DEFAULT_MEMORY:-32G}}"
SKIP_INDEXING="${SKIP_INDEXING:-0}"
INDEX_MEMORY="${INDEX_MEMORY:-2G}"
SUBRUN_LABEL="${SUBRUN_LABEL:-ehijing}"

ANALYZER="${ANALYZER:-$PROJECT_ROOT/utils/analyze_oscar_output}"
OSCAR_PATTERN="${OSCAR_PATTERN:-*.oscar}"
ANALYSIS_INPUT="${ANALYSIS_INPUT:-}"
if [[ -z "$ANALYSIS_INPUT" ]]; then
    echo "Error: ANALYSIS_INPUT is required; set it to an analysis YAML file." >&2
    exit 1
fi
if [[ ! -r "$ANALYSIS_INPUT" || ! -f "$ANALYSIS_INPUT" ]]; then
    echo "Error: analysis YAML not found or unreadable: $ANALYSIS_INPUT" >&2
    exit 1
fi
ANALYSIS_INPUT="$(cd "$(dirname "$ANALYSIS_INPUT")" && pwd)/$(basename "$ANALYSIS_INPUT")"

if [[ -n "${RUN_DIR:-}" ]]; then
    :
elif [[ "$RUN_ID" = /* || "$RUN_ID" == .* || "$RUN_ID" == */* ]]; then
    RUN_DIR="$RUN_ID"
else
    RUN_DIR="$RUNS_DIR/$RUN_ID"
    LEGACY_RUN_DIR="$PROJECT_ROOT/runs/$RUN_ID"
    if [[ ! -d "$RUN_DIR" && -d "$LEGACY_RUN_DIR" ]]; then
        RUN_DIR="$LEGACY_RUN_DIR"
    fi
fi

if [[ -d "$RUN_DIR" ]]; then
    RUN_DIR="$(cd "$RUN_DIR" && pwd)"
fi
EHIJING_DIR="$RUN_DIR/ehijing"
EVENTS_DIR="$RUN_DIR/$SUBRUN_LABEL/events"
META_FILE="${META_FILE:-$EHIJING_DIR/DISKinematics.meta.jsonl}"
ANALYSIS_DIR="${ANALYSIS_DIR:-$RUN_DIR/$SUBRUN_LABEL/analysis}"

if [[ ! -d "$RUN_DIR" ]]; then
    echo "Error: run directory not found: $RUN_DIR" >&2
    if [[ -n "${LEGACY_RUN_DIR:-}" && "$LEGACY_RUN_DIR" != "$RUN_DIR" ]]; then
        echo "       Also checked: $LEGACY_RUN_DIR" >&2
    fi
    exit 1
fi
if [[ ! -d "$EVENTS_DIR" ]]; then
    echo "Error: events directory not found: $EVENTS_DIR" >&2
    exit 1
fi
if [[ ! -f "$META_FILE" ]]; then
    echo "Error: DIS kinematics metadata not found: $META_FILE" >&2
    exit 1
fi
if [[ ! -x "$ANALYZER" ]]; then
    echo "Error: analyzer executable not found or not executable: $ANALYZER" >&2
    exit 1
fi

# Discover every profile, including profiles absent from the first event/shard.
# Pruning avoids walking profile contents just to obtain the profile names.
PROFILES=()
if [[ "$SUBRUN_LABEL" == "smash" ]]; then
    profile_names=$(find "$EVENTS_DIR" -type d -name 'profile_*' -prune -print |
                    awk -F / '{print $NF}' | LC_ALL=C sort -u)
    if [[ -z "$profile_names" ]]; then
        echo "Error: no SMASH profile directories found under $EVENTS_DIR" >&2
        exit 1
    fi
    while IFS= read -r profile; do
        PROFILES+=("$profile")
    done <<< "$profile_names"
    for option in FILE_LIST OUT LOG_DIR; do
        value="${!option:-}"
        if [[ -n "$value" && "$value" != *'{profile}'* ]]; then
            echo "Error: SMASH $option must contain {profile} to keep profiles separate." >&2
            exit 1
        fi
    done
else
    PROFILES=("")
fi

FILE_LISTS=()
OUTPUTS=()
LOG_DIRS=()
for profile in "${PROFILES[@]}"; do
    profile_dir="$ANALYSIS_DIR${profile:+/$profile}"
    file_list="${FILE_LIST:-$profile_dir/event_manifest.txt}"
    out="${OUT:-$profile_dir/multiplicities.yoda}"
    log_dir="${LOG_DIR:-$profile_dir/logs}"
    FILE_LISTS+=("${file_list//\{profile\}/$profile}")
    OUTPUTS+=("${out//\{profile\}/$profile}")
    LOG_DIRS+=("${log_dir//\{profile\}/$profile}")
done

case "$SKIP_INDEXING" in
    1|true|TRUE|yes|YES)
        for file_list in "${FILE_LISTS[@]}"; do
            if [[ ! -s "$file_list" ]]; then
                echo "Error: SKIP_INDEXING=$SKIP_INDEXING but FILE_LIST is missing or empty: $file_list" >&2
                exit 1
            fi
        done
        ;;
esac

mkdir -p "$ANALYSIS_DIR/logs" "${LOG_DIRS[@]}"
echo "Submitting OSCAR analysis:"
echo "  run id       : $RUN_ID"
echo "  run dir      : $RUN_DIR"
echo "  subrun label : $SUBRUN_LABEL"
echo "  events dir   : $EVENTS_DIR"
echo "  meta file    : $META_FILE"
echo "  analysis YAML: $ANALYSIS_INPUT"
echo "  analyzer     : $ANALYZER"

# Emit shell-quoted values so paths survive submission, including spaces and
# shell metacharacters. Resource/path options are passed directly to sbatch.
write_index_script() {
    echo '#!/bin/bash'
    echo 'set -euo pipefail'
    printf 'EVENTS_DIR=%q\nOSCAR_PATTERN=%q\nSUBRUN_LABEL=%q\n' "$EVENTS_DIR" "$OSCAR_PATTERN" "$SUBRUN_LABEL"
    declare -p PROFILES FILE_LISTS
    cat <<'EOF'
for file_list in "${FILE_LISTS[@]}"; do
    mkdir -p "$(dirname "$file_list")"
    : > "$file_list"
done
if [[ "$SUBRUN_LABEL" == "smash" ]]; then
    routing=$(mktemp)
    trap 'rm -f "$routing"' EXIT
    for i in "${!PROFILES[@]}"; do
        printf '%s\t%s\n' "${PROFILES[$i]}" "${FILE_LISTS[$i]}"
    done > "$routing"
    # Group by parent profile and sort once. Keep only one output open even
    # when a scan covers more profiles than the node's file-descriptor limit.
    LC_ALL=C find "$EVENTS_DIR" -type f -name "$OSCAR_PATTERN" |
        awk '{n = split($0, parts, "/"); print parts[n-1] "\t" $0}' | LC_ALL=C sort |
        awk -F '\t' 'NR == FNR {manifests[$1] = substr($0, index($0, "\t") + 1); next}
             $1 in manifests {
                 if (previous != "" && previous != $1) close(manifests[previous])
                 print substr($0, index($0, "\t") + 1) >> manifests[$1]
                 previous = $1
             }' "$routing" -
else
    LC_ALL=C find "$EVENTS_DIR" -type f -name "$OSCAR_PATTERN" | LC_ALL=C sort > "${FILE_LISTS[0]}"
fi
for file_list in "${FILE_LISTS[@]}"; do
    nfiles=$(wc -l < "$file_list")
    echo "Indexed $nfiles OSCAR files into $file_list"
    if [[ "$nfiles" -eq 0 ]]; then
        echo "Error: no OSCAR files matching '$OSCAR_PATTERN' for $file_list" >&2
        exit 1
    fi
done
EOF
}

SBATCH_COMMON=(-A "$ACCOUNT" -p "$PARTITION")
INDEX_JOB_ID=""
case "$SKIP_INDEXING" in
    1|true|TRUE|yes|YES) ;;
    *)
        INDEX_JOB_ID=$(write_index_script | sbatch --parsable "${SBATCH_COMMON[@]}" \
            -J "${JOB_NAME}:index" -t "$INDEX_TIME_LIMIT" --cpus-per-task=1 --mem="$INDEX_MEMORY" \
            -o "$ANALYSIS_DIR/logs/index_%j.out" -e "$ANALYSIS_DIR/logs/index_%j.err")
        # --parsable can include a cluster suffix, which is not part of a job ID.
        INDEX_JOB_ID="${INDEX_JOB_ID%%;*}"
        echo "Submitted index job: $INDEX_JOB_ID"
        ;;
esac

SBATCH_ARGS=(--parsable "${SBATCH_COMMON[@]}" -t "$ANALYSIS_TIME_LIMIT"
             --cpus-per-task="$CPUS_PER_TASK" --mem="$MEMORY")
if [[ -n "$INDEX_JOB_ID" ]]; then
    SBATCH_ARGS+=(--dependency="afterok:$INDEX_JOB_ID")
fi
for i in "${!PROFILES[@]}"; do
    profile="${PROFILES[$i]}"
    ANALYSIS_JOB_ID=$(
        {
            echo '#!/bin/bash'
            echo 'set -euo pipefail'
            printf 'ANALYZER=%q\nMETA_FILE=%q\nANALYSIS_INPUT=%q\nFILE_LIST=%q\nOUT=%q\nPROFILE=%q\n' \
                "$ANALYZER" "$META_FILE" "$ANALYSIS_INPUT" "${FILE_LISTS[$i]}" "${OUTPUTS[$i]}" "$profile"
            cat <<'EOF'
if [[ -n "$PROFILE" ]]; then
    awk -F / -v profile="$PROFILE" '
        NF < 2 || $(NF-1) != profile {
            print "Error: manifest contains a file outside " profile ": " $0 > "/dev/stderr"
            exit 1
        }' "$FILE_LIST"
fi
mkdir -p "$(dirname "$OUT")"
"$ANALYZER" --meta "$META_FILE" --file-list "$FILE_LIST" --out "$OUT" --analysis "$ANALYSIS_INPUT"
EOF
        } | sbatch "${SBATCH_ARGS[@]}" -J "${JOB_NAME}${profile:+:$profile}:run" \
            -o "${LOG_DIRS[$i]}/analysis_%j.out" -e "${LOG_DIRS[$i]}/analysis_%j.err"
    )
    echo "Submitted analysis job: $ANALYSIS_JOB_ID${profile:+ ($profile)}"
    echo "  file list: ${FILE_LISTS[$i]}"
    echo "  output   : ${OUTPUTS[$i]}"
done
