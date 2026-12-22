#!/usr/bin/env python3
"""HERMES 2011 Fig. 1 multiplicity ratios versus nu in three z_h slices."""

import argparse
import csv
import math
from pathlib import Path
import sys

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from matplotlib.ticker import AutoMinorLocator, MultipleLocator

HERE = Path(__file__).resolve().parent
ANALYSIS = HERE.parents[1]
sys.path.insert(0, str(HERE.parent))
from HERMES.hermes2007 import ratio_from_spectra
from HERMES.paths import COMPARISONS, multiplicity_dir, plot_dir
from HERMES.model_comparison.R_A import plot_RA_vs_zh as models
from HERMES.cross_section_profile_comparison.R_A import plot_RA_vs_zh as profiles
from plot_inputs import available_file, optional_data, report_saved, warn_skip
from plot_watermark import add_preliminary_watermark
from yoda_inputs import multiplicity, read_file

NUCLEI = ("Ne", "Kr", "Xe")
PARTICLES = {"pip": r"$\boldsymbol{\pi^+}$", "pim": r"$\boldsymbol{\pi^-}$",
             "kp": r"$\boldsymbol{K^+}$", "km": r"$\boldsymbol{K^-}$",
             "p": r"$\boldsymbol{p}$", "pbar": r"$\boldsymbol{\bar{p}}$"}
ZH_BINS = ((.2, .4), (.4, .7), (.7, 4.0))
ZH_STYLES = (("red", "o", r"$0.2 < z_h < 0.4$"),
             ("green", "s", r"$0.4 < z_h < 0.7$"),
             ("blue", "^", r"$z_h > 0.7$"))


def load_experiment(path):
    """Read charge-separated measurements only, never the 2007 combined-pion tables."""
    points = {}
    if not available_file(path):
        return points
    with path.open(newline="") as stream:
        for row in csv.DictReader(line for line in stream if not line.startswith("#")):
            species, nucleus = row["particle"], row["nucleus"]
            bounds = float(row["zh_low"]), float(row["zh_high"] or ZH_BINS[-1][1])
            if species not in PARTICLES or nucleus not in NUCLEI or bounds not in ZH_BINS:
                raise ValueError(f"{path}: invalid HERMES 2011 sample: {row}")
            point = tuple(float(row[k]) for k in ("nu_low", "nu_high", "nu", "R", "stat", "sys"))
            lo, hi, x, _, stat, syst = point
            if not all(map(math.isfinite, point)) or not lo <= x < hi or min(stat, syst) < 0:
                raise ValueError(f"{path}: invalid measurement: {row}")
            points.setdefault((species, nucleus, ZH_BINS.index(bounds)), []).append(point)
    for key, rows in points.items():
        rows.sort()
        if any(a[1] > b[0] for a, b in zip(rows, rows[1:])):
            raise ValueError(f"{path}: overlapping nu bins for {key}")
    return points


def spectrum(path, species, index):
    name = f"/HERMES_2011/nu_zh/zh_bin{index}/multiplicity_{species}"
    bins, metadata = multiplicity(path, name)
    histograms, _ = read_file(path)
    meta = histograms[name]["annotations"]
    axis, low, high = meta["Slice1"].split()
    if (meta["Frame"] != "TRF" or meta["Axis"] != "nu" or axis != "zh"
            or (float(low), float(high)) != ZH_BINS[index]
            or meta.get("DISDenominator") == "total_accepted"):
        raise ValueError(f"{path}: expected per-nu DIS normalization and z_h slice {ZH_BINS[index]} at {name}")
    return [(lo, hi, y, math.sqrt(v)) for lo, hi, y, v, *_ in bins], metadata


def load_ratio(scenario, nucleus, species, index, points=()):
    nuclear = spectrum(scenario["nuclei"][nucleus], species, index)
    deuterium = spectrum(scenario["deuterium"], species, index)
    x, y, error = ratio_from_spectra(nuclear, deuterium)
    if points:
        edges = {(lo, hi) for lo, hi, *_ in nuclear[0]}
        if any((lo, hi) not in edges for lo, hi, *_ in points):
            raise ValueError(f"{nucleus} {species}: nu bins differ from HERMES 2011 in slice {index}")
        means = {(lo + hi) / 2: mean for lo, hi, mean, *_ in points}
        x = [means.get(v, v) for v in x]
    return x, y, error


def load_scenarios(comparison, config_path):
    config = models.load_yaml_config(str(config_path))
    reader = models if comparison == "model_comparison" else profiles
    if config.get("analysis") == "HERMES_2011":
        return reader.scenario_defs_from_config(config, str(config_path.parent))

    # Reuse the comparison's styles and filenames, keeping the 2007 inputs separate.
    directory = multiplicity_dir("HERMES_2011", comparison)
    if not (directory / "d").is_dir():
        warn_skip(f"Missing HERMES_2011 deuterium directory {directory / 'd'}")
        return []
    if reader is profiles:
        config = {"profile_directory": str(directory), "nuclei": NUCLEI}
    else:
        config = models.load_yaml_config(str(HERE / comparison / "R_A/RA_vs_zh_inputs.yaml"))
        for scenario in config["scenarios"]:
            filename = Path(scenario["deuterium"]).name
            scenario["deuterium"] = str(directory / "d" / filename)
            scenario["nuclei"] = {n: str(directory / n / filename) for n in NUCLEI}
    return reader.scenario_defs_from_config(config, str(directory))


def draw_points(ax, points, color, marker):
    for lo, hi, _, y, _, syst in points:
        ax.add_patch(Rectangle((lo, y - syst), hi - lo, 2 * syst, facecolor=color,
                               edgecolor=color, alpha=.25, linewidth=.55, zorder=8))
    ax.errorbar([p[2] for p in points], [p[3] for p in points], yerr=[p[4] for p in points],
                fmt=marker, color=color, markersize=2.8, markeredgewidth=.45,
                elinewidth=.45, capsize=1.2, capthick=.45, zorder=10)


def create_figure(experiment, scenarios, *, ylim=(-.2, 1.7), no_errorbars=False, profile_comparison=False):
    fig, axes = plt.subplots(len(PARTICLES), len(NUCLEI), sharex=True, sharey=True,
                             figsize=(7.2, 9.1), gridspec_kw={"wspace": 0, "hspace": 0})
    axes[0, 0].set(xlim=(4, 23.5), ylim=ylim)
    axes[0, 0].xaxis.set_major_locator(MultipleLocator(5))
    axes[0, 0].xaxis.set_minor_locator(AutoMinorLocator(5))
    axes[0, 0].yaxis.set_minor_locator(AutoMinorLocator(2))
    plotted = set()
    for row, (species, label) in enumerate(PARTICLES.items()):
        for column, nucleus in enumerate(NUCLEI):
            ax = axes[row, column]
            for spine in ax.spines.values():
                spine.set_linewidth(.3)
            ax.tick_params(which="both", top=True, left=column == 0, labelsize=8, width=.3)
            ax.axhline(1, color="0.65", linewidth=.8, zorder=1)
            if row == 0:
                ax.set_title(nucleus, fontsize=14, fontweight="bold", pad=5)
            if row == len(PARTICLES) - 1:
                ax.set_xlabel(r"$\nu$ [GeV]", fontsize=14)
            if column == 0:
                ax.set_ylabel(r"$R^h_A$", fontsize=14)
            ax.text(.95, .95, label, transform=ax.transAxes, ha="right", va="top",
                    fontsize=12, fontweight="bold", zorder=11,
                    bbox=dict(facecolor="white", edgecolor="none", alpha=.8, pad=.5))

            for index, (color, marker, _) in enumerate(ZH_STYLES):
                points = experiment.get((species, nucleus, index), [])
                for i, scenario in enumerate(scenarios):
                    if nucleus not in scenario["nuclei"]:
                        continue
                    values = optional_data(load_ratio, scenario, nucleus, species, index, points)
                    if not values or not values[0]:
                        continue
                    x, y, error = values
                    if not no_errorbars:
                        ax.fill_between(x, [v - e for v, e in zip(y, error)],
                                        [v + e for v, e in zip(y, error)],
                                        color=color, alpha=.08, linewidth=0, zorder=2)
                    ax.plot(x, y, color=color, linestyle=scenario["linestyle"], linewidth=1.1, zorder=3)
                    plotted.add(i)
                if points:
                    draw_points(ax, points, color, marker)

    style = dict(loc="lower left", frameon=False, borderaxespad=.3)
    bins = [Line2D([], [], color=color, marker=marker, linestyle="none", markersize=4, label=label)
            for color, marker, label in ZH_STYLES]
    axes[0, 0].legend(handles=bins, fontsize=8, **style)
    lines = [Line2D([], [], color="black", linestyle=s["linestyle"], linewidth=1.1, label=s["label"])
             for i, s in enumerate(scenarios) if i in plotted]
    for ax, group in zip(axes[0, 1:], (lines[:3], lines[3:])):
        if group:
            ax.legend(handles=group, fontsize=7, **style)
    fig.subplots_adjust(left=.095, right=.985, top=.96, bottom=.065)
    if profile_comparison or plotted or experiment:
        add_preliminary_watermark(fig)
    fig.has_simulation = bool(plotted)
    return fig


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comparison", choices=COMPARISONS, default="model")
    parser.add_argument("--config", type=Path)
    parser.add_argument("--data-dir", type=Path, default=ANALYSIS / "experimental_data/HERMES/R_A")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--output-filename", default="RA_vs_nu_binned_zh.pdf")
    parser.add_argument("--no-exp", action="store_true")
    parser.add_argument("--no-errorbars", action="store_true", help="Disable simulation bands")
    parser.add_argument("--ylim", nargs=2, type=float, default=(-.2, 1.7))
    args = parser.parse_args()
    comparison = COMPARISONS[args.comparison]
    config = args.config or HERE / comparison / "R_A/RA_vs_zh_inputs.yaml"
    scenarios = load_scenarios(comparison, config.resolve())
    points = {} if args.no_exp else load_experiment(args.data_dir / "HERMES_2011.csv")
    fig = create_figure(points, scenarios, ylim=args.ylim, no_errorbars=args.no_errorbars,
                        profile_comparison=args.comparison == "cross-section-profile")
    output = args.output_dir or plot_dir("HERMES_2011", comparison, "R_A")
    output.mkdir(parents=True, exist_ok=True)
    for extension in (".pdf", ".png"):
        path = output / (Path(args.output_filename).stem + extension)
        fig.savefig(path, dpi=200)
        report_saved(path, empty=not points and not fig.has_simulation, missing_simulation=not fig.has_simulation)
    plt.close(fig)


if __name__ == "__main__":
    main()
