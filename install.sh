#!/usr/bin/env bash
set -euo pipefail

CONTAINER_IMAGE_DOCKER_DEFAULT="ghcr.io/jordissm/electra:latest"
CONTAINER_IMAGE_APPTAINER_DEFAULT=""
PREFIX_DEFAULT="$PWD"

# Default bind dirs (relative to where install.sh is run)
OUTPUT_DEFAULT="$PWD/output"
INPUT_DEFAULT="$PWD/input"
SLURM_SCRIPTS_DEFAULT="$PWD/slurm-scripts"

PREFIX="$PREFIX_DEFAULT"
IMG_DOCKER="$CONTAINER_IMAGE_DOCKER_DEFAULT"
SIF_PATH="$CONTAINER_IMAGE_APPTAINER_DEFAULT"
TMPDIR_OPT="${TMPDIR:-/tmp}"
OUTPUT_DIR="$OUTPUT_DEFAULT"
INPUT_DIR="$INPUT_DEFAULT"
SLURM_SCRIPTS_DIR="$SLURM_SCRIPTS_DEFAULT"
UTILS_DIR=""
BUILD_ANALYSIS="1"

SIF_DIR_DEFAULT="${SIF_DIR_DEFAULT:-/scratch/$USER/containers}"
SIF_NAME_DEFAULT="electra.sif"
PULL_SIF_DEFAULT="0"

SIF_DIR="$SIF_DIR_DEFAULT"
SIF_NAME="$SIF_NAME_DEFAULT"
PULL_SIF="$PULL_SIF_DEFAULT"

print_help() {
  cat <<EOF
USAGE: ./install.sh [OPTIONS]

OPTIONS:
  -p, --prefix <dir>        Installation prefix (default: $PREFIX_DEFAULT)
  -i, --image <ref>         Container image ref (default: $CONTAINER_IMAGE_DOCKER_DEFAULT)
  -s, --sif <path>          Apptainer/Singularity SIF path (optional)
  -t, --tmpdir <dir>        TMPDIR for apptainer/singularity (default: $TMPDIR_OPT)
      --output <dir>        Default host output directory (default: $OUTPUT_DEFAULT)
      --input <dir>         Default host input directory (optional)
      --utils <dir>         Utility install directory (default: <prefix>/utils)
      --slurm-scripts <dir> SLURM script directory on clusters (default: $SLURM_SCRIPTS_DEFAULT)
      --skip-analysis-build Copy sources without building the host OSCAR analyzer
  (workdir is set at runtime via electra-shell --workdir; default /workspace)
  --pull-sif              Pull/build a local SIF file at install time (apptainer only)
  --sif-dir <dir>         Directory to store the SIF (default: /scratch/$USER/containers)
  --sif-name <name>       SIF filename (default: electra.sif)
  -h, --help                Show help

What it creates:
  <prefix>/electra-shell
  <prefix>/utils/ (or --utils directory; existing sources are preserved)
  <utils-directory>/analyze_oscar_output (built with host CMake and C++17)

The analysis build privately installs yaml-cpp on first use. For offline builds,
set ELECTRA_YAML_CPP_ARCHIVE to the official 0.8.0 archive or
ELECTRA_YAML_CPP_PREFIX to an existing installation.

Missing input, utils (including analysis configs), and cluster SLURM directories
come from the latest main commit at https://github.com/jordissm/electra.git.
Set ELECTRA_INSTALL_REPO to a mirror URL or local Git repository if needed.
Existing directories are skipped entirely, including builds and script patching.

Typical usage:
  ./install.sh
  ./electra-shell -- electra --help
  ./electra-shell -- electra pipeline run --run-dir /output/test --nevents 1
EOF
}

realpath_py() {
  python3 -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "$1"
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    -p|--prefix) PREFIX="$(realpath_py "$2")"; shift 2;;
    -i|--image)  IMG_DOCKER="$2"; shift 2;;
    -s|--sif)    SIF_PATH="$2"; shift 2;;
    -t|--tmpdir) TMPDIR_OPT="$2"; shift 2;;
    --output)    OUTPUT_DIR="$(realpath_py "$2")"; shift 2;;
    --input)     INPUT_DIR="$(realpath_py "$2")"; shift 2;;
    --utils)     UTILS_DIR="$(realpath_py "$2")"; shift 2;;
    --skip-analysis-build) BUILD_ANALYSIS="0"; shift 1;;
    --slurm-scripts) SLURM_SCRIPTS_DIR="$(realpath_py "$2")"; shift 2;;
    --pull-sif)  PULL_SIF="1"; shift 1;;
    --sif-dir)   SIF_DIR="$(realpath_py "$2")"; shift 2;;
    --sif-name)  SIF_NAME="$2"; shift 2;;
    -h|--help)   print_help; exit 0;;
    *) echo "ERROR: unknown arg $1"; echo "Use --help"; exit 1;;
  esac
done

if [[ -z "$UTILS_DIR" ]]; then
  UTILS_DIR="$PREFIX/utils"
fi

mkdir -p "$PREFIX"
mkdir -p "$OUTPUT_DIR"

PROJECT_HOST="$(realpath_py "$PREFIX")"

ON_CLUSTER="0"
if command -v sbatch >/dev/null 2>&1 || command -v srun >/dev/null 2>&1 || [[ -n "${SLURM_CLUSTER_NAME:-}" || -n "${SLURM_JOB_ID:-}" ]]; then
  ON_CLUSTER="1"
fi

# If requested, materialize a SIF now (so jobs don't hit the registry repeatedly)
if [[ "$PULL_SIF" == "1" ]]; then
  if ! command -v apptainer >/dev/null 2>&1; then
    echo "ERROR: --pull-sif requested but 'apptainer' is not in PATH."
    exit 1
  fi

  mkdir -p "$SIF_DIR"
  # If user didn't explicitly set --sif, choose default path under --sif-dir/--sif-name
  if [[ -z "$SIF_PATH" ]]; then
    SIF_PATH="$SIF_DIR/$SIF_NAME"
  fi

  echo "Pulling SIF to: $SIF_PATH"
  echo "From OCI ref: docker://$IMG_DOCKER"

  # Use the install-time TMPDIR for apptainer scratch
  export TMPDIR="$TMPDIR_OPT"
  export APPTAINER_TMPDIR="$TMPDIR_OPT"
  export SINGULARITY_TMPDIR="$TMPDIR_OPT"

  # Only pull if missing (or empty/zero size)
  if [[ ! -s "$SIF_PATH" ]]; then
    apptainer pull "$SIF_PATH" "docker://$IMG_DOCKER"
  else
    echo "SIF already exists, not re-pulling: $SIF_PATH"
  fi

  echo "SIF ready:"
  ls -lh "$SIF_PATH"
  python3 - "$SIF_PATH" <<'PY'
import hashlib
import sys

digest = hashlib.sha256()
with open(sys.argv[1], "rb") as package:
    for chunk in iter(lambda: package.read(1024 * 1024), b""):
        digest.update(chunk)
print(f"SIF SHA256: {digest.hexdigest()}")
PY
fi

# Fetch one main revision for all missing directories, independent of image caches.
python3 - "$PREFIX" "$INPUT_DIR" "$UTILS_DIR" "$OUTPUT_DIR" "$SLURM_SCRIPTS_DIR" "$ON_CLUSTER" "$BUILD_ANALYSIS" <<'PY'
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile

prefix, inputs, utils, output, slurm = map(Path, sys.argv[1:6])
on_cluster, build_analysis = sys.argv[6:]
targets = {"input": inputs, "utils": utils}
if on_cluster == "1":
    targets["slurm-scripts"] = slurm

missing = {}
for name, path in targets.items():
    if path.is_dir():
        print(f"Preserving existing directory: {path}")
    elif path.exists() or path.is_symlink():
        sys.exit(f"ERROR: expected a directory at {path}")
    else:
        missing[name] = path
if not missing:
    sys.exit(0)


def patch_slurm_scripts(directory):
    # Change only initial defaults, never assignments in generated batch jobs.
    for name in ("ehijing", "smash", "analysis"):
        script = directory / f"{name}_submit.sh"
        if not script.is_file():
            continue
        defaults = {"PROJECT_ROOT": prefix}
        if name == "analysis":
            defaults["OUTPUT_HOST"] = output
            defaults["ANALYZER"] = utils / "analyze_oscar_output"
        replacements = {key: "${" + key + ":-" + shlex.quote(str(value)) + "}"
                        for key, value in defaults.items()}
        if name == "ehijing":
            base = shlex.quote(str(inputs / "ehijing"))
            replacements["NUCLEUS_DATABASE_DEFAULT"] = base + "/woods_saxon.yaml"
            replacements["EXPERIMENT_CONFIG_DIR"] = base + '/experiments/"$EXPERIMENT"'
        lines = script.read_text().splitlines(keepends=True)
        for index, line in enumerate(lines):
            key = line.partition("=")[0]
            if key in replacements:
                lines[index] = key + "=" + replacements.pop(key) + "\n"
        script.write_text("".join(lines))


repo = os.environ.get("ELECTRA_INSTALL_REPO") or "https://github.com/jordissm/electra.git"
filters = ["--filter=blob:none"]
if Path(repo).is_dir():
    repo = str(Path(repo).resolve())
    filters = []

with tempfile.TemporaryDirectory(prefix="electra-install-") as tmp:
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=tmp, text=True).strip()

    paths = list(missing)
    if "utils" in missing:
        paths.append("analysis/configs")
    try:
        git("init", "-q")
        git("remote", "add", "origin", repo)
        git("fetch", "--quiet", "--no-tags", "--depth=1", *filters, "origin", "refs/heads/main")
        commit = git("rev-parse", "FETCH_HEAD")
        git("checkout", "-q", commit, "--", *paths)
    except (OSError, subprocess.CalledProcessError) as exc:
        sys.exit(f"ERROR: could not fetch {', '.join(paths)} from main. Check Git and ELECTRA_INSTALL_REPO. {exc}")

    print(f"Installing from main commit {commit}", flush=True)
    if "utils" in missing:
        (Path(tmp) / "analysis/configs").rename(Path(tmp) / "utils/analysis-configs")
    if "slurm-scripts" in missing:
        patch_slurm_scripts(Path(tmp) / "slurm-scripts")

    for name, target in missing.items():
        # Stage beside the destination so an interrupted copy can be retried.
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=target.parent) as stage:
            tree = shutil.copytree(Path(tmp) / name, Path(stage) / name, symlinks=True)
            if target.exists() or target.is_symlink():
                sys.exit(f"ERROR: destination appeared during installation: {target}")
            tree.rename(target)
        print(f"Installed {target}", flush=True)

if "utils" in missing and build_analysis == "1":
    script = utils / "build_analysis.sh"
    if not script.is_file():
        sys.exit(f"ERROR: analysis build script not found: {script}. Use --skip-analysis-build to defer.")
    if subprocess.run(["bash", str(script)]).returncode:
        sys.exit(f"ERROR: build failed. Retry with bash {shlex.quote(str(script))}")
PY

cat > "$PREFIX/electra-shell" <<EOF
#!/usr/bin/env bash
set -euo pipefail

# --- captured config ---
IMG_DOCKER="$IMG_DOCKER"
SIF_PATH="$SIF_PATH"
TMPDIR_OPT="$TMPDIR_OPT"
OUTPUT_DIR="$OUTPUT_DIR"
INPUT_DIR="$INPUT_DIR"
PROJECT_HOST="$PROJECT_HOST"

print_help() {
  cat <<'HLP'
USAGE: ./electra-shell [OPTIONS] [--] [COMMAND...]

OPTIONS:
  --output <dir>    Host directory bound to /output (default captured at install time)
  --input <dir>     Host directory bound to /input (optional)
  --workdir <path>  Container working directory (default: /workspace)
  -h, --help        Show help

Examples:
  ./electra-shell -- electra --help
  ./electra-shell -- electra pipeline run --run-dir /output/run1 --nevents 1
HLP
}

if [[ "\${1:-}" == "-h" || "\${1:-}" == "--help" ]]; then
  print_help
  exit 0
fi

# Parse launcher options
OUTPUT="\$OUTPUT_DIR"
INPUT="\$INPUT_DIR"
WORKDIR="/workspace"

while [[ \$# -gt 0 ]]; do
  case "\$1" in
    --output) OUTPUT="\$2"; shift 2;;
    --input)  INPUT="\$2"; shift 2;;
    --workdir) WORKDIR="\$2"; shift 2;;
    --) shift; break;;
    *) break;;
  esac
done

CMD=( "\$@" )

ENGINE=""
if command -v apptainer >/dev/null 2>&1; then
  ENGINE="apptainer"
elif command -v singularity >/dev/null 2>&1; then
  ENGINE="singularity"
elif command -v docker >/dev/null 2>&1; then
  ENGINE="docker"
else
  echo "ERROR: Need apptainer/singularity or docker in PATH."
  exit 1
fi

export TMPDIR="\$TMPDIR_OPT"
export SINGULARITY_TMPDIR="\$TMPDIR_OPT"
export APPTAINER_TMPDIR="\$TMPDIR_OPT"

BIND_OUTPUT="\$OUTPUT:/workspace/output"
BIND_INPUT="\$INPUT:/workspace/input"

if [[ "\$ENGINE" == "docker" ]]; then

  DOCKER_CTX="\$(docker context show 2>/dev/null || true)"
  [[ -z "\$DOCKER_CTX" ]] && DOCKER_CTX="default"

  if ! docker image inspect "\$IMG_DOCKER" >/dev/null 2>&1; then
    if docker --context desktop-linux image inspect "\$IMG_DOCKER" >/dev/null 2>&1; then
      DOCKER_CTX="desktop-linux"
    fi
  fi

  DOCKER=(docker --context "\$DOCKER_CTX")

  PULL_FLAG="--pull=missing"
  [[ "\$IMG_DOCKER" != *"/"* ]] && PULL_FLAG="--pull=never"

  PLATFORM_FLAG=""

  if [[ "\${#CMD[@]}" -eq 0 ]]; then
    "\${DOCKER[@]}" run \$PULL_FLAG \${PLATFORM_FLAG:-} -it --rm \\
      -v "\$BIND_OUTPUT" \\
      \$( [[ -n "\$BIND_INPUT" ]] && echo -v "\$BIND_INPUT" ) \\
      -w "\$WORKDIR" \\
      "\$IMG_DOCKER" \\
      /bin/bash
  else
    "\${DOCKER[@]}" run \$PULL_FLAG \${PLATFORM_FLAG:-} -it --rm \\
      -v "\$BIND_OUTPUT" \\
      \$( [[ -n "\$BIND_INPUT" ]] && echo -v "\$BIND_INPUT" ) \\
      -w "\$WORKDIR" \\
      "\$IMG_DOCKER" \\
      "\${CMD[@]}"
  fi
  exit 0
fi

# Apptainer/Singularity
SIF="\$SIF_PATH"
[[ -z "\$SIF" ]] && SIF="docker://\$IMG_DOCKER"

BIND_ARGS=(
  "--bind" "\$PROJECT_HOST:\$PROJECT_HOST"
  "--bind" "\$OUTPUT:\$OUTPUT"
  "--bind" "\$BIND_OUTPUT" 
)

if [[ -n "\$INPUT" ]]; then
  BIND_ARGS+=(
    "--bind" "\$INPUT:\$INPUT"
    "--bind" "\$BIND_INPUT"
  )
fi

if [[ "\${#CMD[@]}" -eq 0 ]]; then
  "\$ENGINE" exec --pwd "\$WORKDIR" "\${BIND_ARGS[@]}" "\$SIF" \
  /usr/local/bin/entrypoint.sh \
  /bin/bash --noprofile --norc -lc "cd \"\$WORKDIR\" && exec /bin/bash --noprofile --norc"
else
  # Quote CMD safely into a shell command for bash -lc
  printf -v _cmd '%q ' "\${CMD[@]}"
  "\$ENGINE" exec --pwd "\$WORKDIR""\${BIND_ARGS[@]}" "\$SIF" \
  /usr/local/bin/entrypoint.sh \
  /bin/bash --noprofile --norc -lc "cd \"\$WORKDIR\" && exec \$_cmd"
fi
EOF

chmod +x "$PREFIX/electra-shell"

echo "Environment setup successful."
echo "Launcher created at: $PREFIX/electra-shell"
echo "Default output dir: $OUTPUT_DIR"
echo "Default input dir:  $INPUT_DIR"
echo "Utility directory:  $UTILS_DIR"
if [[ -x "$UTILS_DIR/analyze_oscar_output" ]]; then
  echo "OSCAR analyzer:     $UTILS_DIR/analyze_oscar_output"
fi
if [[ -f "$UTILS_DIR/build_analysis.sh" ]]; then
  echo "Build analysis:     bash $UTILS_DIR/build_analysis.sh"
fi
echo "Run: $PREFIX/electra-shell -- electra --help"
