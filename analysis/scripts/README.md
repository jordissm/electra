# Plotting scripts

Choose the experiment first, then the comparison and observable:

```text
HERMES/
  hermes2007.py                       YAML and historical Fig. 2 ratio reader
  plot_hermes_fig2.py                 z_h, nu and Q2 comparisons
  plot_hermes_2011.py                 nu in three z_h slices for Ne, Kr and Xe
  cross_section_profile_comparison/
    R_A/                             nuclear multiplicity ratios
    e_d/                             deuterium spectra
  model_comparison/
    R_A/                             nuclear multiplicity ratios
    e_d/                             deuterium spectra
CLAS/
  clas2021.py                         CLAS YAML multiplicity reader
  cross_section_profile_comparison/
    R_A/                             charged-pion ratios versus z_h, inclusive and Q2/nu binned
  model_comparison/
    R_A/                             the same three pion figures, comparing transport models
EMC/
  emc1991.py                         single-energy EMC charged-hadron multiplicity reader
  cross_section_profile_comparison/
    R_A/                             EMC Fig. 4 / eHIJING Fig. 18, Cu
  model_comparison/
    R_A/                             the same charged-hadron figure, comparing transport models
experiment_comparison/
  hadronization_comparison/
    times_vs_zh/                     HERMES, EMC and CLAS time profiles
```

The existing `analysis/run_HERMES_*.sh` and
`analysis/run_hadronization_comparison_times_vs_zh.sh` launchers retain their
names and arguments. Direct Python paths now include the experiment directory.
The time comparison uses multiple experiments, so it lives under
`experiment_comparison/`. Its present HERMES selection is described in the
[time analysis guide](../../docs/analysis/times-vs-zh.md).
Experimental tables live under `analysis/experimental_data/<EXPERIMENT>/`.
Simulation inputs live under `analysis/output/data/<EXPERIMENT>/` and figures
under `analysis/output/plots/<EXPERIMENT>/`. HERMES groups multiplicities and
figures by analysis name before the comparison. Input paths in plot configs resolve relative to the
config file, independently of the working directory.

## Choose an analysis and dataset

The analyzer sets the cuts and bins. Plotting selects existing YODA results by
the analysis YAML's `name` field. Both HERMES comparisons default to
`HERMES_2012` for e+d and the 2007 and 2011 nuclear ratios. To run the
deuterium profiles alone, use

```bash
bash analysis/run_HERMES_plot_scripts.sh --comparison profile --observable e_d
```

Both e+d launchers accept `--analysis NAME`, `--dataset NAME`, `--input-dir DIR`,
`--output-dir DIR` and `--no-exp`. The default paths relative to
`analysis/output/` are

```text
data/HERMES/<analysis>/<comparison>/M_A/d/*.yoda
plots/HERMES/<analysis>/<comparison>/M_d/*.{pdf,png}
```

For a separate run, place the next set of profiles in
`data/HERMES/HERMES_2012/cross_section_profile_comparison/M_A/d/run2/` and
append `--dataset run2` to the command above. This writes figures to
`plots/HERMES/HERMES_2012/cross_section_profile_comparison/M_d/run2/`.
The profile launcher compares `profile_000004.yoda` (mean),
`profile_000005.yoda` (early formation) and `profile_000000.yoda` (late formation).
The inclusive z plot uses green, red and blue for these profiles, respectively.
All four plots follow the CLAS line styles, with solid lines for the mean,
long dashes for early formation and dots for late formation. The sliced plots
use color for the z interval.
The model launcher uses the three model filenames listed below. Its inclusive
z plot follows the CLAS model colors of black, olive and green.
Both HERMES 2012 comparisons use the same y-axis limits, from 2e-4 to 2e1
for inclusive z and 2e-4 to 2e3 for pT, Q² and xB. Ratio panels span -0.25 to 2.25.
An explicit `--input-dir` points directly at the directory of YODA files.

Named datasets never fall back to the default files.
Use `--analysis auto` to infer the analysis from files in the default 2012 directory
or an explicit input directory. Direct Python calls support `--profile-files`
and its older alias `--tau-files`.

All four spectra (`dndptdz`, `dndQ2dz`, `dndxbdz`, `dndz`) belong under
`M_d/`. For historical
`/ELECTRA_MC_2026_*` inputs, select `--analysis legacy`. The corresponding
figures live under `plots/HERMES/legacy/<comparison>/M_d/`. Both HERMES 2012 comparisons omit
figure titles, including when a direct call supplies `--title`. Particle
labels remain inside the panels.

The [2012 configuration](../configs/hermes_2012_analysis_input.yaml) normalizes
`zh` and `pt_zh` to the total accepted DIS count. For `Q2_zh` and `xb_zh` the
denominator is the DIS count in each Q² or xB bin times the z width. The
inclusive z plot includes both bins below 0.2. The sliced plots use z edges
0.2, 0.3, 0.4, 0.6 and 0.8. Ratios use matching bin values and event-level
errors at the reported HEPData positions. Empty simulation bins are skipped.

Reanalyze older samples using the updated 2012 YAML with the original OSCAR
files and matching DIS metadata. The old momentum cut removed hadrons that
cannot be recovered from YODA. The launcher skips datasets that use total
DIS normalization for Q² or xB and leaves existing plots untouched. Use a
named dataset to preserve older figures.

### Nuclear ratios

Pass `--config FILE` and optionally `--output-dir DIR` to the ratio launchers.
Set the top-level `analysis` in a plot config to the analyzer's name.
The inclusive HERMES plot defaults to `HERMES_2007`, CLAS to `CLAS_2021`, and EMC can identify
the beam from the standard analysis names or use an explicit `analysis` per
sample. The published panels retain their own axis and species requirements.
HERMES Fig. 2 runs only for 2007. For a custom HERMES profile comparison,
a config can contain

```json
{
  "analysis": "HERMES_2011",
  "profile_directory": "/path/to/run1",
  "nuclei": ["He", "Ne", "Kr", "Xe"],
  "particles": ["pip", "pim", "kp", "km"]
}
```

Place matched filenames under `run1/d/`, `run1/He/`, etc., or supply
`scenarios` with individual paths as in the model config. Use `--no-exp` when
the experimental selection is inapplicable. Both targets must use the same
analysis definition and bin edges. A 2012 deuterium file cannot supply the
denominator for a 2007 nucleus. Keep the 2007 inputs under
`data/HERMES/HERMES_2007/<comparison>/M_A/{d,He,Ne,Kr,Xe}/`.

### HERMES 2011 nuclear ratios

Run `bash analysis/run_HERMES_plot_scripts.sh --observable R_A` for both
comparisons. Each writes `RA_vs_nu_binned_zh.{pdf,png}` under
`plots/HERMES/HERMES_2011/<comparison>/R_A/`. The 2007 figures go under
`plots/HERMES/HERMES_2007/<comparison>/R_A/`. An explicit `--output-dir`
applies to both years. To render just the 2011 grid, use

```bash
python3 analysis/scripts/HERMES/plot_hermes_2011.py --comparison model
python3 analysis/scripts/HERMES/plot_hermes_2011.py --comparison cross-section-profile
```

The grid retains its axes, upper-right particle labels and bin key even without
inputs. The profile comparison always carries the preliminary watermark. The red circles,
green squares and blue triangles represent the 0.2–0.4, 0.4–0.7 and above-0.7
z_h intervals. Line styles distinguish models or profiles with available curves.

- Use [the 2011 analysis](../configs/hermes_2011_analysis_input.yaml) for the
  `nu_zh` multiplicities per DIS event in each ν bin. Place matched YODA files
  in `analysis/output/data/HERMES/HERMES_2011/<comparison>/M_A/{d,Ne,Kr,Xe}/`
  using the same filenames as in 2007. A plot config with
  `analysis: HERMES_2011` can supply explicit scenarios or a profile directory.
  The ν edges are provisional until the measurements are available.
- The optional `analysis/experimental_data/HERMES/R_A/HERMES_2011.csv` uses
  `particle,nucleus,zh_low,zh_high,nu_low,nu_high,nu,R,stat,sys`. Use
  `pip,pim,kp,km,p,pbar` as particle codes and leave `zh_high` empty for
  the last slice. Give the ν limits and mean in GeV. Statistical bars and
  full-bin systematic boxes use absolute uncertainties. The combined charged
  pion tables from 2007 cannot supply these charge-separated measurements.

## Run selected workflows

The experiment wrappers use the same runner as `run_all_plot_scripts.sh`.
From the repository root, run only the HERMES 2012 deuterium profile figures with

```bash
bash analysis/run_HERMES_plot_scripts.sh \
  --comparison profile --observable e_d
```

Append `--dataset run2` to select a named run, or use `--input-dir DIR` to
read an existing directory of deuterium YODA files. For this single workflow
`--output-dir DIR` sets the figure destination. Add `--dry-run` to inspect
the command without writing figures.

The equivalent Python command is

```bash
python3 analysis/run_all_plot_scripts.py --experiment HERMES \
  --comparison profile --observable e_d
```

Omit both filters to run all four HERMES comparisons. For example, preview
2012 e+d profiles alongside the existing models and nuclear ratios with

```bash
bash analysis/run_HERMES_plot_scripts.sh --dry-run
```

When both comparisons run, `--analysis` and `--dataset` apply to e+d profiles.
Use `--model-ed-analysis` and `--model-ed-dataset` for the e+d models. Separate
directory overrides are `--ed-input-dir`, `--ed-output-dir`,
`--model-ed-input-dir` and `--model-ed-output-dir`. Ratio configs use
`--config` for profiles and `--model-config` for models. When only
`--comparison model` is selected, the short options apply to that comparison.
`--no-exp` omits experimental points in the selected HERMES plots.

The global runner accepts `--experiment HERMES|CLAS|EMC`, `--comparison
profile|model` and `--observable e_d|R_A`. Any of these filters omits the
cross-experiment time comparison. CLAS and EMC have only `R_A` workflows.
Their experiment wrappers also accept `--comparison` and `--dry-run` and
continue to forward shared figure options.

## Run every plotting workflow

From the repository root:

```bash
bash analysis/run_all_plot_scripts.sh
```

Rich, installed with the ELECTRA Python package, provides colored output and
a results table. The runner falls back to plain text when Rich is unavailable.
The Bash entry point forwards options to `analysis/run_all_plot_scripts.py`.
It uses `PYTHON` when set, then an active virtual or Conda environment, then
`python3` on PATH.
Each numbered heading identifies the workflow producing the messages below it.
Blue `[info]` lines show the filename and directory of each expected input
found during a workflow. The runner reports each file once per workflow.
HERMES deuterium headings use `M_d (e+d)` for the plots made from `M_A/d/`
inputs. The command-line selector remains `--observable e_d`.

Successful saves appear in green. Yellow warnings identify saves with only
measurements when all requested simulations were missing or skipped. Explicit
`--data-only` runs use the normal green confirmation. A saved grid with no
measurements or simulation curves gets an empty-figure warning and a yellow
entry in the centered **Workflow results** box. Skipped figures do not count
as empty saves. Warnings leave the exit status unchanged. Failures and
tracebacks appear in red.

The runner invokes all four HERMES model/profile workflows (including the
2007 Fig. 2 and 2011 plots), both CLAS workflows with three pion figures each,
both EMC comparisons, and the configured time comparison. Missing or empty
inputs and absent requested histograms produce
warnings; only the affected samples or curves are skipped. Available experimental
points and simulations are still plotted, with legend entries for the curves
that were drawn. Except for the 2011 grid, a figure with no data is skipped successfully
without writing a new figure. Existing figure files are left in place. Invalid
configs, malformed supplied data, and incompatible bins or metadata still fail.
The runner continues after these errors and exits with status 1 if any workflow
fails, listing the failed workflows at the end. Launchers use the same input
and figure defaults as the Python scripts. The time comparison writes one panel
containing production and formation curves for CLAS, HERMES, and EMC to
`analysis/output/plots/experiment_comparison/times_vs_zh/`. Run it on its own
with `bash analysis/run_hadronization_comparison_times_vs_zh.sh`; it uses the
same input and output defaults as the all-plots runner.

Use `--hermes-ed-dataset run2` for a named HERMES 2012 profile dataset.
Override the default with `--hermes-ed-analysis NAME`. The model equivalents are
`--hermes-model-ed-analysis` and `--hermes-model-ed-dataset`. Use
`--hermes-config` and `--hermes-model-config` independently for the ratio inputs. To override HERMES
directories in a full run, use `--hermes-ed-input-dir`, `--hermes-ed-output-dir`
or `--hermes-ra-output-dir` for profiles and replace `--hermes-` with
`--hermes-model-` for models. `--hermes-no-exp` hides HERMES measurements.

The CLAS workflows use their supplied `RA_vs_zh_inputs.yaml` by default and plot
the published data when simulation inputs are unavailable. Use `--clas-data-only`
to omit simulation overlays from both comparisons, `--clas-config FILE` to select
another profile config, or `--clas-model-config FILE` to select another model
config. The time comparison uses the local
`times_vs_zh_inputs.json` if present, otherwise the three-experiment example;
`--times-config FILE` selects a different set of samples and
`--times-output-dir DIR` changes its figure destination. Paths provided on
the command line resolve relative to your working directory.

Use `--dry-run` to inspect all nine commands without creating figures or
`--help` for the options. By default the plots use the runner’s interpreter.
Set `PYTHON=/path/to/python` to select a plot interpreter with Matplotlib.
The Bash entry point also uses `PYTHON` to start the runner.
The runner reads existing analysis outputs; it does not
generate simulation events.

The EMC workflow reads `analysis/experimental_data/EMC/R_A/Fig4.csv` by
default. Use `--emc-data-file FILE` to
select another CSV, `--emc-config FILE` to select simulation profiles,
`--emc-model-config FILE` to select model inputs, or `--emc-data-only` to omit
simulation overlays from both comparisons. Missing measurements are skipped;
available simulation curves are still plotted. If neither source is available,
the EMC figure is skipped without failing the runner.

## CLAS and EMC model comparisons

Run either model workflow from any working directory using its launcher path:

```bash
bash analysis/run_CLAS_model_comparison_plot_scripts_R_A.sh
bash analysis/run_EMC_model_comparison_plot_scripts_R_A.sh
```

The CLAS launcher produces the inclusive pion figure and both Q2/nu-binned pion
figures. The EMC launcher produces the Cu charged-hadron figure. The model
entry points reuse the profile plotters' layouts, experimental tables, ratio
readers, uncertainty handling, and missing-input behavior. Each model directory
contains its own `RA_vs_zh_inputs.yaml`, loaded by default by both the launcher
and direct Python entry points. Use `--config FILE` to override it, `--data-only`
to omit simulations, or `--no-exp` to omit experimental points. Other figure
options are shared with the corresponding profile plotter.

CLAS reads model inputs from `analysis/output/data/CLAS/model_comparison/R_A/{d,<TARGET>}/`.
EMC reads `analysis/output/data/EMC/Ebeam_<GeV>/model_comparison/M_A/{d,Cu}/`.
Both write figures to `analysis/output/plots/<EXPERIMENT>/model_comparison/R_A/`.
The supplied configs compare `ehijing-decays.yoda`, `ehijing-smash-decays-only.yoda`,
and `ehijing-smash-decays-collisions.yoda` using black dotted, dash-dot, and solid
lines, respectively. Edit the explicit paths and labels if your sample uses
another filename or decay treatment; the scripts do not infer that treatment
from the baseline.

CLAS config entries use `deuterium` and a `nuclei` mapping, like HERMES. EMC
entries use the `samples` format documented below: each target/deuterium pair
must have matching beam energy and analysis definitions. The default EMC
paths use `Ebeam_{beam}` to select the available energies independently.

Use `bash analysis/run_CLAS_plot_scripts.sh` or
`bash analysis/run_EMC_plot_scripts.sh` to run both comparisons for one
experiment. These aggregate launchers select the corresponding config for each
comparison and forward any additional plotting options to both workflows.

## CLAS Fig. 1

With Python 3.10+ and Matplotlib, run from the repository root:

```bash
bash analysis/run_CLAS_cross_section_profile_comparison_plot_scripts_R_A.sh
```

The CLAS launcher writes `RA_vs_zh.pdf` and `RA_vs_zh.png` plus the two binned
figures described below to
`analysis/output/plots/CLAS/cross_section_profile_comparison/R_A/`. Use `--output-dir`
and `--output-filename` to choose another destination. The experimental points
come from [Table II of arXiv:2109.09951v2](https://arxiv.org/abs/2109.09951v2),
stored in `analysis/experimental_data/CLAS/R_A/TableII.csv`. There are ten
positive-pion and eight negative-pion bins for each of C, Fe and Pb. Positions
are bin midpoints because the table supplies bin bounds rather than mean z.

The figure uses the HERMES script's two-row layout (pi+ above pi-), with C, Fe,
and Pb in columns, thin adjoining frames, black markers, statistical error
bars, and gray systematic-error boxes spanning each bin. The paper overlays
both charges in three panels and adds statistical and systematic errors in
quadrature; this script separates them to match the HERMES style.
The legend sits in the pi+/C panel and combines the marker, statistical bar,
and systematic box into one CLAS symbol.

To overlay simulated cross-section profiles:

```bash
bash analysis/run_CLAS_cross_section_profile_comparison_plot_scripts_R_A.sh \
  --config analysis/scripts/CLAS/cross_section_profile_comparison/R_A/RA_vs_zh_inputs.yaml
```

The supplied config matches `profile_XXXXXX.yoda` under
`analysis/output/data/CLAS/cross_section_profile_comparison/R_A/{d,C,Fe,Pb}/`.
Alternatively, replace `profile_directory` with explicit scenarios:

```json
{
  "scenarios": [
    {
      "label": "My profile",
      "color": "green",
      "linestyle": "-",
      "deuterium": "/path/to/d/profile.yoda",
      "nuclei": {
        "C": "/path/to/C/profile.yoda",
        "Fe": "/path/to/Fe/profile.yoda",
        "Pb": "/path/to/Pb/profile.yoda"
      }
    }
  ]
}
```

JSON configs work without PyYAML; other YAML syntax requires PyYAML.
Profile IDs use the same colors, labels and line styles as the HERMES profile
plot. `--no-errorbars` suppresses simulation bands; `--no-exp` plots only
simulation and requires `--config`. Missing/empty configured inputs and absent
histograms are skipped with warnings.
Incompatible supplied histograms remain errors.

Use the [configurable analyzer](../../docs/analysis/yaml-oscar.md) to obtain
`/CLAS_2021/zh/multiplicity_pip` and `multiplicity_pim`. The reader divides
normalized, matching target/deuterium bins and propagates their independent
event-level standard errors. It preserves zero nuclear yields, omits undefined
ratios, and rejects different bin edges, beam/frame metadata, or embedded YAML
definitions. It does not interpolate or rebin inputs. Never sum already
normalized multiplicities to merge runs; see the analyzer guide.

The plotter does not apply event cuts or certify that inputs reproduce the
publication. Fig. 1 integrates over 2.20 < nu < 4.25 GeV, 1.0 < Q2 < 4.0 GeV^2,
and pT^2 < 1.5 GeV^2. The existing
`analysis/configs/clas_2021_analysis_input.yaml` is explicitly illustrative:
it uses Q2 < 4.1 GeV^2, uniform z bins, and no angular acceptance. Supply
an analysis definition appropriate to your comparison before interpreting
simulation overlays as a reproduction. This change does not alter those
physics selections or generate events.

## CLAS Figs. 2 and 3: Q2 and nu bins

To generate only the new figures, run:

```bash
python3 analysis/scripts/CLAS/cross_section_profile_comparison/R_A/plot_RA_vs_zh_binned_Q2_nu.py
```

The script writes `RA_vs_zh_binned_Q2_nu_pip.pdf` (Fig. 2, pi+) and
`RA_vs_zh_binned_Q2_nu_pim.pdf` (Fig. 3, pi-), plus PNG copies, alongside the
inclusive plot. It is also included in the CLAS launcher and all-plots runner.
Add `--particles pip` or `--particles pim` when invoking the Python script to
produce one figure. Other shared options such as `--output-dir`, `--no-exp`,
`--no-errorbars`, `--config`, and `--figsize` work as for the inclusive plot.
`--output-filename` sets a prefix with `_pip`/`_pim` appended.

Each figure has C, Fe, and Pb columns and three nu rows: 2.2–3.2, 3.2–3.7,
and 3.7–4.2 GeV. The pion label appears inside the leftmost panel of each row.
Colors/markers identify Q2 intervals 1.0–1.3, 1.3–1.8,
and 1.8–4.1 GeV^2. The top-left panel contains the combined statistical-bar,
systematic-box and marker legend. The data are extracted from Tables III–VIII
of [arXiv:2109.09951v2](https://arxiv.org/abs/2109.09951v2) and stored in
`analysis/experimental_data/CLAS/R_A/TablesIII_VIII.csv`. Blank source entries
remain absent measurements. Points use bin midpoints without horizontal shifts.
Automatic y limits are shared within each row and include the large pi-
high-z uncertainties; `--ylim LOW HIGH` applies fixed limits to every panel.

Simulation overlays use the same profile inputs as the inclusive plot.
Q2 colors distinguish the slices and profile line styles distinguish scenarios;
profile colors are reserved for the inclusive figure. The analyzer config now
includes `zh_Q2_nu` with the exact published edges. Regenerate existing CLAS
YODA files with that config before requesting the new overlays. Required paths
have the form:

```text
/CLAS_2021/zh_Q2_nu/Q2_bin0/nu_bin0/multiplicity_pip
/CLAS_2021/zh_Q2_nu/Q2_bin0/nu_bin0/multiplicity_pim
```

Both indices run from 0 to 2. The reader checks the physical `Slice1`/`Slice2`
bounds as well as matching nuclear/deuterium provenance and z edges. The global
cuts and existing histograms in the analyzer config remain as before; these
new slices end at nu = 4.2 GeV as printed in Tables III–VIII. No angular
acceptance or additional model is introduced.

## EMC Fig. 4 / eHIJING Fig. 18

The EMC plot shows Cu relative to deuterium. It uses the CLAS axis ranges,
profile colors and line styles, upper-right particle label, and lower-left legend.
The references are [the EMC publication](https://doi.org/10.1007/BF01412322)
and [eHIJING Fig. 18](https://arxiv.org/abs/2304.10779). Both comparisons
read the eight Cu measurements in `analysis/experimental_data/EMC/R_A/Fig4.csv`.
Each marker sits at `(z, R)` with a vertical bar from `R_low` to `R_high`.
The table does not specify a beam energy or separate uncertainty components.

Run both comparisons with

```bash
bash analysis/run_EMC_plot_scripts.sh
```

Use `--data-file FILE` to supply another CSV. Each row requires `nucleus,z,R`
and one uncertainty format. The default uses absolute endpoints
`R_low,R_high` bracketing `R`. A single absolute `error` or separate absolute
`stat,sys` values are also supported. Optional `z_low,z_high` specify bin bounds and
optional `beam_energy` identifies a 100 or 280 GeV sample. Do not infer missing
experimental beam assignments, bin edges, or an uncertainty decomposition.
The script uses quoted z positions directly. It draws systematic boxes when
bin bounds exist and gray vertical systematic bars otherwise. A single quoted
error is shown as one error bar. Statistical and systematic representations
share one EMC legend symbol when both are supplied.

Both EMC scripts and their launchers use the adjacent `RA_vs_zh_inputs.yaml`
by default. For example, the 100 and 280 GeV inputs live under these paths
relative to `analysis/output/data/EMC/`.

```text
Ebeam_100/cross_section_profile_comparison/M_A/{d,Cu}/profile_XXXXXX.yoda
Ebeam_100/model_comparison/M_A/{d,Cu}/ehijing-*.yoda
Ebeam_280/cross_section_profile_comparison/M_A/{d,Cu}/profile_XXXXXX.yoda
Ebeam_280/model_comparison/M_A/{d,Cu}/ehijing-*.yoda
```

The plotter expands `{beam}` in `profile_directory`, `nuclear` and `deuterium`
paths for 100, 120, 200 and 280 GeV. It pairs files within each energy,
skips missing or empty pairs and warns if a pair's beam metadata disagrees
with the directory. Each comparison writes one PDF and PNG under
`analysis/output/plots/EMC/<comparison>/R_A/`.

Use `--config FILE` for custom inputs. A `profile_directory` without
`{beam}` retains the older `<profile_directory>/<GeV>/{d,Cu}/` layout.
Explicit scenarios can also specify a single pair directly.

```json
{
  "scenarios": [
    {
      "label": "My profile",
      "color": "green",
      "linestyle": "-",
      "samples": [
        {
          "nucleus": "Cu",
          "nuclear": "/path/to/Cu/profile.yoda",
          "deuterium": "/path/to/d/profile.yoda"
        }
      ]
    }
  ]
}
```

The EMC reader recognizes `/EMC_<energy>/zh/multiplicity_charged` at
100, 120, 200 and 280 GeV.
The reader requires matching provenance, bins, beam energy, and a muon beam,
and propagates the analyzer's event-level errors. Each target/deuterium pair
uses one beam energy; 100 and 280 GeV curves are shown separately with circle
and square markers. The plotter does not average energies, choose luminosity
weights, or merge normalized files. The supplied analyzer configurations still
have illustrative binning and omit angular acceptance; match the original
table's selections before interpreting overlays quantitatively. Use `--no-exp`
for simulation-only plots and `--no-errorbars` to hide
simulation bands. Existing research data and analyzer selections are unchanged.
