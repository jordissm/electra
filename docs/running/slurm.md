# SLURM workflow

The submit scripts read `slurm-scripts/cluster.env`, then accept `KEY=value`
arguments for submission settings. Configure the account, partition, SIF path
and host output directory before submitting jobs.

## Submit generation

```bash
bash slurm-scripts/ehijing_submit.sh \
  EXPERIMENT=hermes_2007 NUCLEUS=Kr84 NEVENTS=1000 CHUNK_SIZE=100 SEED=12345
```

`EXPERIMENT` is required and selects a directory under
`input/ehijing/experiments/`. `CONFIG_PATH`, `HADRONIZATION_CONFIG_PATH` and
`DIS_CUTS_CONFIG_PATH` can override its individual files. The supplied bundles
are `clas`, `hermes_2007`, `hermes_2011`, `hermes_2012`, `emc_Ebeam-100`,
`emc_Ebeam-120`, `emc_Ebeam-200` and `emc_Ebeam-280`. See
[experiment settings and DIS cuts](../configuration.md) for their beam energies
and selections. The former `EXPERIMENT=hermes` must be replaced with a
year-specific bundle name.

The script reserves a numeric run ID, prints the run directory and submits
an array. A postprocessing job runs after the array succeeds and combines
per-event metadata into `ehijing/DISKinematics.meta.jsonl`.
An explicit `RUN_ID` must be unused unless `OVERWRITE_RUN=true` is supplied.
Prefer a new run ID for a new configuration. When reserving a new ID, the script
creates an empty file named `<probe>_<target>-<count>_events-K_<K>-<experiment>`
inside the run directory, for example `e_d-1M_events-K_4-clas`. The probe comes
from `Beams:idB` in the selected hard-process settings (`e` for electrons,
`mu` for muons), and the target is the `NUCLEUS` key. Whole multiples of one
million or one thousand events use `M` or `k`; other counts remain integers.
The marker records the requested total event count and is preserved when an
existing run is reused with `OVERWRITE_RUN=true`.

The script defaults to Generalized Higher Twist (`MED_MODIF_MODE=1`). Set
`MED_MODIF_MODE=0` in `cluster.env`, the environment, or the submission arguments
to select Higher Twist. Submission arguments take precedence over `cluster.env`.
Select the target with `NUCLEUS=d`, `NUCLEUS=C12`, or another YAML key. The
default is `d`; A, Z and geometry parameters are read from
`input/ehijing/woods_saxon.yaml`. `NUCLEUS_DATABASE=/absolute/path/nuclei.yaml`
selects a custom host file, which the script binds read-only into the container.
`NUCLEUS` and `NUCLEUS_DATABASE` can be set in `cluster.env`, the environment,
or submission arguments. The physical-parameter section still assigns `K=4.0`.
Optional shared-target controls are passed through using `NUCLEAR_TARGET`,
`NUCLEON_WIDTH_FM`, `NUCLEAR_RADIUS_FM` and `NUCLEAR_SURFACE_FM`; the geometry
flags override the selected YAML values.

`SEED` is forwarded unchanged to every array task. Its default is `12345` for
eHIJING and `98765` for SMASH. Keep eHIJING chunk starts fixed for replay; SLURM
job IDs and execution order do not enter derivation. See the [seed and resume
contract](local.md#reproducibility-and-resuming).

## Submit transport

Wait for generation to finish. Prepare the profile index and compatible SMASH
configuration as described in the [local workflow](local.md).
Set `RUN_DIR` to the parent of the generated `ehijing` directory:

```bash
bash slurm-scripts/smash_submit.sh \
  RUN_DIR=/absolute/path/to/output/runs/0 \
  CONFIG_FILE=/absolute/path/to/output/runs/0/smash-config.yaml \
  PROFILES=/absolute/path/to/output/runs/0/profiles/profiles.jsonl \
  NEVENTS=1000 CHUNK_SIZE=100 NREPLICAS=1 NPROFILES=1 SEED=98765
```

Replace the absolute paths and run ID with those for your run. Files must be
visible to the container's binds. `RUN_DIR` defaults to run `0`; it does not
automatically select the most recent eHIJING run. The script does not establish
a dependency on the generation job for you. SMASH chunk sizes can differ from
eHIJING chunk sizes; its selected events must already exist.

Array tasks map to event/profile pairs. The CLI's `auto` task mode uses
`SLURM_ARRAY_TASK_ID` when present; see the [CLI reference](../reference/cli.md).

## Analysis

The analysis submission script requires `ANALYSIS_INPUT` for both generator
and transport events. It runs the YAML-enabled analyzer directly on the host:

```bash
bash slurm-scripts/analysis_submit.sh 20 SUBRUN_LABEL=smash \
  ANALYSIS_INPUT="$PWD/utils/analysis-configs/clas_2021_analysis_input.yaml"
```

The example uses the installed config location. In a source checkout, use
`analysis/configs/clas_2021_analysis_input.yaml`. A positional run ID and
`RUN_ID=20` are both supported. `SUBRUN_LABEL` defaults to `ehijing`.
All cuts, species, axes and profiles come from the YAML; the wrapper no longer
selects legacy histograms or forwards `PT_*`, `ZH_*`, `FRAME` or `HERMES_*`.

For eHIJING, one indexing job feeds one analysis job, writing
`ehijing/analysis/event_manifest.txt` and `ehijing/analysis/multiplicities.yoda`.
For SMASH, the script discovers the `profile_*` directories across all events
and shards. One indexing job scans the OSCAR files once and writes a separate
manifest for each profile. One dependent analysis job runs per profile, using
the shared `ehijing/DISKinematics.meta.jsonl` for the original DIS kinematics.
For example:

```text
20/smash/analysis/
  logs/index_<job>.out
  profile_p_000000/
    event_manifest.txt
    multiplicities.yoda
    logs/analysis_<job>.out
  profile_p_000001/
    event_manifest.txt
    multiplicities.yoda
    logs/analysis_<job>.out
```

Profiles are never pooled into a combined manifest or multiplicity output.
Each manifest includes all matching events for that profile, so profiles with
incomplete transport output can have different event coverage.
`--skip-indexing` reuses the existing nonempty manifests. `ANALYSIS_DIR`
changes the common output parent. For SMASH, custom `FILE_LIST`, `OUT` and
`LOG_DIR` paths must include the literal `{profile}` placeholder, expanded to
names such as `profile_p_000000`:

```bash
bash slurm-scripts/analysis_submit.sh 20 SUBRUN_LABEL=smash --skip-indexing \
  ANALYSIS_INPUT="$PWD/analysis/configs/clas_2021_analysis_input.yaml" \
  FILE_LIST="$PWD/manifests/{profile}.txt" OUT="$PWD/results/{profile}.yoda"
```

The wrapper checks that each SMASH manifest contains only its profile's files
before starting the analyzer. See the [YAML analysis guide](../analysis/yaml-oscar.md)
for histogram configuration and the [Rivet guide](../analysis/rivet.md) for
Rivet-specific builds.
