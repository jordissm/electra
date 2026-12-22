#!/usr/bin/env python3
"""EMC charged-hadron R_A(z_h): EMC Fig. 4 / eHIJING Fig. 18, Cu panel."""

import argparse
import csv
import json
import math
import os
from pathlib import Path
import sys

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle

SCRIPT_DIR = Path(__file__).resolve().parent
ANALYSIS_DIR = SCRIPT_DIR.parents[3]
sys.path.insert(0, str(SCRIPT_DIR.parents[1]))
from emc1991 import load_ratio
from plot_inputs import MissingDataError, available_file, optional_data, report_found, report_saved, warn_skip
from plot_watermark import add_preliminary_watermark

from profile_styles import PROFILE_STYLES
from ratio_plot_style import DEFAULT_XLIM, DEFAULT_YLIM, draw_ratio_legend, format_ratio_panel

TARGET = "Cu"
BEAM_MARKERS = {100: "o", 120: "^", 200: "D", 280: "s"}


def measurement_errors(row, y):
    fields = {key for key in ("R_low", "R_high", "error", "stat", "sys")
              if (row.get(key) or "").strip()}
    if fields == {"R_low", "R_high"}:
        # Fig. 4 gives the endpoints of the vertical bar in ratio coordinates.
        low, high = float(row["R_low"]), float(row["R_high"])
        if not (math.isfinite(low) and math.isfinite(high) and low <= y <= high):
            raise ValueError(f"Invalid EMC ratio bounds: {row}")
        return (y - low, high - y), None
    if fields not in ({"error"}, {"stat", "sys"}):
        raise ValueError("Supply exactly one EMC uncertainty format: R_low/R_high, error, or stat/sys")
    errors = {key: float(row[key]) for key in fields}
    if any(not math.isfinite(v) or v < 0 for v in errors.values()):
        raise ValueError(f"Invalid EMC measurement: {row}")
    if "error" in errors:
        return errors["error"], None
    return errors["stat"], errors["sys"]


def load_experiment(filename):
    if not filename.is_file():
        raise FileNotFoundError(f"Missing EMC data: {filename}. Supply the original EMC table as CSV; see analysis/scripts/README.md")
    if filename.stat().st_size == 0:
        raise MissingDataError(f"Empty EMC data: {filename}")
    points = {TARGET: []}
    with filename.open(newline="") as stream:
        reader = csv.DictReader(line for line in stream if not line.startswith("#"))
        if not {"nucleus", "z", "R"}.issubset(reader.fieldnames or []):
            raise ValueError("EMC CSV requires nucleus,z,R columns")
        for row in reader:
            nucleus = row["nucleus"].strip()
            if nucleus in ("C", "Sn"):
                continue
            if nucleus != TARGET:
                raise ValueError(f"Unknown EMC nucleus: {nucleus}")
            z, y = float(row["z"]), float(row["R"])
            if not math.isfinite(z) or not math.isfinite(y):
                raise ValueError(f"Invalid EMC measurement: {row}")
            error, syst = measurement_errors(row, y)
            lo, hi = row.get("z_low", "").strip(), row.get("z_high", "").strip()
            if bool(lo) != bool(hi):
                raise ValueError("Supply both EMC z bin bounds or leave both blank")
            span = (float(lo), float(hi)) if lo else None
            if span and not (math.isfinite(span[0]) and math.isfinite(span[1]) and span[0] < span[1] and span[0] <= z <= span[1]):
                raise ValueError(f"Invalid EMC z interval: {row}")
            beam_text = row.get("beam_energy", "").strip()
            beam = float(beam_text) if beam_text else None
            if beam is not None and beam not in (100, 280):
                raise ValueError("EMC Fig. 4 beam_energy must be 100 or 280 GeV, or blank if unspecified")
            points[nucleus].append((z, span, y, error, syst, beam))
    for nucleus, values in points.items():
        if not values:
            warn_skip(f"No EMC measurements supplied for {nucleus}")
        values.sort(key=lambda p: (p[0], p[5] or 0))
    if not any(points.values()):
        raise MissingDataError(f"No EMC measurements supplied in {filename}")
    report_found(filename)
    return points


def load_scenarios(filename):
    if filename is None:
        return []
    filename = Path(filename).resolve()
    try:
        import yaml
    except ModuleNotFoundError:
        config = json.loads(filename.read_text())
    else:
        config = yaml.safe_load(filename.read_text())
    report_found(filename)
    if not isinstance(config, dict):
        raise ValueError("EMC plot config must be a mapping")

    def resolve(value, beam=None):
        if beam is not None:
            value = value.replace("{beam}", str(beam))
        path = Path(os.path.expandvars(value)).expanduser()
        return path if path.is_absolute() else (filename.parent / path).resolve()

    entries = config.get("scenarios")
    if entries is None and "profile_directory" in config:
        template = config["profile_directory"]
        groups = {}
        for beam in BEAM_MARKERS:
            # Older custom configs point to a parent with numeric energy subdirectories.
            directory = resolve(template, beam) if "{beam}" in template else resolve(template) / str(beam)
            for deuterium in sorted((directory / "d").glob("profile_*.yoda")):
                nuclear = directory / TARGET / deuterium.name
                groups.setdefault(deuterium.stem, []).append({
                    "nucleus": TARGET, "nuclear": str(nuclear), "deuterium": str(deuterium),
                    "beam": beam,
                })
        entries = [{"samples": samples} for samples in groups.values()]
        if not entries:
            warn_skip(f"No EMC deuterium profiles found under {resolve(template)}")
    if not isinstance(entries, list):
        raise ValueError("EMC config requires profile_directory or scenarios")
    scenarios = []
    for i, entry in enumerate(entries):
        samples = []
        for sample in entry["samples"]:
            if sample["nucleus"] in ("C", "Sn"):
                continue
            if sample["nucleus"] != TARGET:
                raise ValueError("EMC scenario nucleus must be C, Cu or Sn")
            templated = "{beam}" in sample["nuclear"] or "{beam}" in sample["deuterium"]
            for beam in (BEAM_MARKERS if templated else [sample.get("beam")]):
                nuclear = resolve(sample["nuclear"], beam)
                deuterium = resolve(sample["deuterium"], beam)
                if templated and not (nuclear.parent.is_dir() or deuterium.parent.is_dir()):
                    continue
                if not available_file(nuclear) or not available_file(deuterium):
                    continue
                samples.append({"nucleus": TARGET, "nuclear": nuclear, "deuterium": deuterium,
                                "beam": beam, "analysis": sample.get("analysis", config.get("analysis"))})
        if not samples:
            continue
        pid = samples[0]["nuclear"].stem.removeprefix("profile_")
        label, color, linestyle = PROFILE_STYLES.get(pid, (f"Scenario {i + 1}", f"C{i % 10}", "-"))
        scenarios.append({"samples": samples, "profile_id": pid, "label": entry.get("label", label),
                          "color": entry.get("color", color), "linestyle": entry.get("linestyle", linestyle)})
    return scenarios


def create_figure(experiment, scenarios, args, *, profile_comparison=True):
    fig, ax = plt.subplots(figsize=args.figsize)
    format_ratio_panel(ax, r"$\boldsymbol{h^\pm}$", TARGET, args.xlim, args.ylim, args.frame_linewidth)
    data_handle = None
    has_boxes = False
    has_systematic = False
    beams = set()
    simulation_lines = []
    plotted_scenarios = set()
    for scenario in scenarios:
        seen_beams = set()
        for sample in scenario["samples"]:
            values = optional_data(load_ratio, sample["nuclear"], sample["deuterium"], sample.get("analysis"))
            if values is None or not values[1]:
                continue
            beam, x, y, error = values
            if sample.get("beam") is not None and beam != sample["beam"]:
                warn_skip(f"{sample['nuclear']} and {sample['deuterium']} contain {beam} GeV "
                          f"multiplicities, expected {sample['beam']} GeV")
                continue
            plotted_scenarios.add(scenario["label"])
            if beam in seen_beams:
                raise ValueError(f"Duplicate {beam} GeV {TARGET} sample in {scenario['label']}; beam/run merging requires explicit normalization")
            seen_beams.add(beam)
            beams.add(beam)
            if not args.no_errorbars:
                ax.fill_between(x, [v - e for v, e in zip(y, error)], [v + e for v, e in zip(y, error)],
                                color=scenario["color"], alpha=.25, linewidth=0, zorder=2)
            line, = ax.plot(x, y, color=scenario["color"], linestyle=scenario["linestyle"],
                            linewidth=2.2, markersize=4, markerfacecolor="white", zorder=3)
            simulation_lines.append((line, beam))
    for z, span, y, error, syst, beam in experiment.get(TARGET, []):
        if beam is not None:
            beams.add(beam)
        if syst is not None:
            has_systematic = True
            if span:
                has_boxes = True
                ax.add_patch(Rectangle((span[0], y - syst), span[1] - span[0], 2 * syst,
                                       facecolor="0.75", edgecolor="black", alpha=.35, linewidth=1.0, zorder=8))
            else:
                ax.errorbar([z], [y], yerr=[syst], fmt="none", color="0.65", elinewidth=3, alpha=.6, zorder=8)
        yerr = [[error[0]], [error[1]]] if isinstance(error, tuple) else [error]
        data_handle = ax.errorbar([z], [y], yerr=yerr, fmt=BEAM_MARKERS.get(beam, "o"),
                                 linestyle="none", color="black", capsize=2, markersize=6, zorder=10)
    if data_handle is None and not plotted_scenarios:
        warn_skip("No available data for EMC R_A figure")
        plt.close(fig)
        return None
    scenarios = [s for s in scenarios if s["label"] in plotted_scenarios]
    if profile_comparison:
        order = {pid: i for i, pid in enumerate(PROFILE_STYLES)}
        scenarios.sort(key=lambda s: order.get(s["profile_id"], len(order)))
    handles = [Line2D([], [], color=s["color"], linestyle=s["linestyle"], linewidth=2.2) for s in scenarios]
    labels = [s["label"] for s in scenarios]
    if data_handle is not None:
        marker = ax.errorbar([], [], yerr=[], fmt="o", color="black", markersize=10,
                             elinewidth=1.2, capthick=1.2, capsize=3.6)
        if has_systematic:
            systematic_handle = (Patch(facecolor="0.75", edgecolor="black", alpha=.35, linewidth=1)
                                 if has_boxes else Line2D([], [], color="0.65", linewidth=3, alpha=.6))
            data_handle = (systematic_handle, marker)
        else:
            data_handle = marker
    if len(beams) > 1:
        for line, beam in simulation_lines:
            line.set_marker(BEAM_MARKERS[beam])
        beam_handles = [Line2D([], [], color="black", marker=BEAM_MARKERS[beam], linestyle="none",
                               label=rf"$E_\mu={beam}$ GeV") for beam in sorted(beams)]
        ax.add_artist(ax.legend(handles=beam_handles, loc="upper left", frameon=False, fontsize=12))
    draw_ratio_legend(ax, handles, labels, profile_comparison=profile_comparison,
                      data_handle=data_handle, experiment_label="EMC")
    if args.title:
        fig.suptitle(args.title, fontsize=24)
    fig.subplots_adjust(left=.17, right=.97, bottom=.19, top=.81 if args.title else .90)
    fig.has_simulation = bool(plotted_scenarios)
    return fig


def main(*, comparison="cross_section_profile_comparison", default_config=SCRIPT_DIR / "RA_vs_zh_inputs.yaml",
         description=None):
    parser = argparse.ArgumentParser(description=description or __doc__)
    parser.add_argument("--config", default=default_config, help="YAML/JSON profile_directory or scenarios config; --data-only omits simulations")
    parser.add_argument("--data-file", type=Path, default=ANALYSIS_DIR / "experimental_data/EMC/R_A/Fig4.csv")
    parser.add_argument("--output-dir", type=Path, default=ANALYSIS_DIR / f"output/plots/EMC/{comparison}/R_A")
    parser.add_argument("--output-filename", default="RA_vs_zh.pdf")
    data_options = parser.add_mutually_exclusive_group()
    data_options.add_argument("--no-exp", action="store_true", help="Plot simulation alone")
    data_options.add_argument("--data-only", action="store_true", help="Plot experimental data without simulation inputs")
    parser.add_argument("--no-errorbars", action="store_true", help="Disable simulation bands")
    parser.add_argument("--xlim", nargs=2, type=float, default=DEFAULT_XLIM)
    parser.add_argument("--ylim", nargs=2, type=float, default=DEFAULT_YLIM)
    parser.add_argument("--figsize", nargs=2, type=float, default=(6.6, 5.4))
    parser.add_argument("--frame-linewidth", type=float, default=None)
    parser.add_argument("--title", default="")
    args = parser.parse_args()
    experiment = {} if args.no_exp else (optional_data(load_experiment, args.data_file) or {})
    scenarios = load_scenarios(None if args.data_only else args.config)
    fig = create_figure(experiment, scenarios, args, profile_comparison=comparison != "model_comparison")
    if fig is None:
        return
    args.output_dir.mkdir(parents=True, exist_ok=True)
    add_preliminary_watermark(fig)
    for extension in (".pdf", ".png"):
        path = args.output_dir / (Path(args.output_filename).stem + extension)
        fig.savefig(path, dpi=200)
        report_saved(path, missing_simulation=not args.data_only and not fig.has_simulation)
    plt.close(fig)


if __name__ == "__main__":
    main()
