#!/usr/bin/env python3
"""CLAS Fig. 1 pion multiplicity ratios in the HERMES profile-comparison style."""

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

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from clas2021 import load_ratio
from plot_inputs import available_file, optional_data, warn_skip
from profile_styles import PROFILE_STYLES
from ratio_plot_style import DEFAULT_XLIM, DEFAULT_YLIM, draw_ratio_legend, format_ratio_panel

SCRIPT_DIR = Path(__file__).resolve().parent
ANALYSIS_DIR = SCRIPT_DIR.parents[3]
NUCLEI = ("C", "Fe", "Pb")
PARTICLES = ("pip", "pim")
LABELS = {"pip": r"$\boldsymbol{\pi^+}$", "pim": r"$\boldsymbol{\pi^-}$"}


def load_experiment(filename):
    points = {(particle, nucleus): [] for particle in PARTICLES for nucleus in NUCLEI}
    with open(filename, newline="") as stream:
        rows = csv.DictReader(line for line in stream if not line.startswith("#"))
        for row in rows:
            key = row["particle"], row["nucleus"]
            lo, hi, value, stat, syst = (
                float(row[k]) for k in ("z_low", "z_high", "R", "stat", "sys")
            )
            if (
                not all(math.isfinite(v) for v in (lo, hi, value, stat, syst))
                or lo >= hi
                or min(stat, syst) < 0
            ):
                raise ValueError(f"Invalid CLAS experimental row: {row}")
            points[key].append((lo, hi, value, stat, syst))
    for key, values in points.items():
        values.sort()
        if not values:
            warn_skip(f"No CLAS measurements for {key} in {filename}")
        if any(a[1] > b[0] for a, b in zip(values, values[1:])):
            raise ValueError(f"Missing or overlapping CLAS bins for {key}")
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
    if not isinstance(config, dict):
        raise ValueError("CLAS plot config must be a mapping")
    if config.get("nuclei", list(NUCLEI)) != list(NUCLEI) or config.get(
        "particles", list(PARTICLES)
    ) != list(PARTICLES):
        raise ValueError(
            "CLAS pion plots require nuclei [C, Fe, Pb] and particles [pip, pim]"
        )

    def resolve(value):
        path = Path(os.path.expandvars(value)).expanduser()
        return path if path.is_absolute() else filename.parent / path

    entries = config.get("scenarios")
    if entries is None and "profile_directory" in config:
        directory = resolve(config["profile_directory"])
        paths = sorted((directory / "d").glob("profile_*.yoda"))
        paths = [p for p in paths if p.stat().st_size > 0]
        if not paths:
            warn_skip(f"No nonempty profile_*.yoda files in {directory / 'd'}")
        entries = [
            {
                "deuterium": str(p.resolve()),
                "nuclei": {n: str((directory / n / p.name).resolve()) for n in NUCLEI},
            }
            for p in paths
        ]
    if not isinstance(entries, list):
        raise ValueError("Config must define a profile_directory or scenarios list")
    scenarios = []
    for i, entry in enumerate(entries):
        deuterium = resolve(entry["deuterium"])
        pid = deuterium.stem.removeprefix("profile_").removeprefix("p_")
        label, color, linestyle = PROFILE_STYLES.get(
            pid, (deuterium.stem, f"C{i % 10}", "-")
        )
        if not available_file(deuterium):
            continue
        nuclei = {}
        for nucleus in NUCLEI:
            value = entry["nuclei"].get(nucleus)
            if value is None:
                warn_skip(f"Scenario {label} has no {nucleus} input")
                continue
            nuclear = resolve(value)
            if available_file(nuclear):
                nuclei[nucleus] = nuclear
        if not nuclei:
            continue
        scenarios.append(
            {
                "deuterium": deuterium,
                "profile_id": pid,
                "analysis": config.get("analysis", "CLAS_2021"),
                "nuclei": nuclei,
                "label": entry.get("label", label),
                "color": entry.get("color", color),
                "linestyle": entry.get("linestyle", linestyle),
            }
        )
    return scenarios


def format_panel(ax, particle, nucleus, xlim, ylim, frame_linewidth):
    format_ratio_panel(ax, LABELS[particle], nucleus, xlim, ylim, frame_linewidth)


def main(
    *,
    comparison="cross_section_profile_comparison",
    default_config=None,
    description=None,
):
    model_comparison = comparison == "model_comparison"
    parser = argparse.ArgumentParser(description=description or __doc__)
    parser.add_argument(
        "--config",
        default=default_config,
        help="YAML/JSON profile_directory or scenarios config; --data-only omits simulations",
    )
    parser.add_argument(
        "--data-dir", type=Path, default=ANALYSIS_DIR / "experimental_data/CLAS/R_A"
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ANALYSIS_DIR / f"output/plots/CLAS/{comparison}/R_A",
    )
    parser.add_argument(
        "--output-filename",
        default="RA_vs_zh.pdf",
        help="Both PDF and PNG are written using this stem",
    )
    data_options = parser.add_mutually_exclusive_group()
    data_options.add_argument(
        "--no-exp", action="store_true", help="Plot simulation only (requires --config)"
    )
    data_options.add_argument(
        "--data-only",
        action="store_true",
        help="Plot experimental data without simulation inputs",
    )
    parser.add_argument(
        "--no-errorbars",
        action="store_true",
        help="Disable simulation uncertainty bands",
    )
    parser.add_argument(
        "--xlim", nargs=2, type=float, default=DEFAULT_XLIM
    )
    parser.add_argument(
        "--ylim", nargs=2, type=float, default=DEFAULT_YLIM
    )
    parser.add_argument(
        "--figsize", nargs=2, type=float,
        default=(15, 9),
    )
    parser.add_argument(
        "--frame-linewidth", type=float, default=None,
        help="Override the width of the panel frames and ticks (points)",
    )
    parser.add_argument("--title", default="")
    args = parser.parse_args()
    if args.no_exp and not args.config:
        parser.error("--no-exp requires --config")
    scenarios = load_scenarios(None if args.data_only else args.config)
    experiment = (
        {}
        if args.no_exp
        else (optional_data(load_experiment, args.data_dir / "TableII.csv") or {})
    )

    fig, axes = plt.subplots(
        2,
        3,
        squeeze=False,
        figsize=args.figsize,
        gridspec_kw={"wspace": 0, "hspace": 0},
    )
    data_handle = None
    plotted_scenarios = set()
    theory_linewidth = 2.2
    systematic_alpha = 0.35
    for row, particle in enumerate(PARTICLES):
        for column, nucleus in enumerate(NUCLEI):
            ax = axes[row, column]
            format_panel(ax, particle, nucleus, args.xlim, args.ylim, args.frame_linewidth)
            for scenario in scenarios:
                if nucleus not in scenario["nuclei"]:
                    continue
                values = optional_data(
                    load_ratio,
                    scenario["nuclei"][nucleus],
                    scenario["deuterium"],
                    particle,
                    analysis=scenario["analysis"],
                )
                if values is None or not values[0]:
                    continue
                x, y, error = values
                plotted_scenarios.add(scenario["label"])
                if not args.no_errorbars:
                    ax.fill_between(
                        x,
                        [v - e for v, e in zip(y, error)],
                        [v + e for v, e in zip(y, error)],
                        color=scenario["color"],
                        alpha=0.25,
                        linewidth=0,
                        zorder=2,
                    )
                ax.plot(
                    x,
                    y,
                    color=scenario["color"],
                    linestyle=scenario["linestyle"],
                    linewidth=theory_linewidth,
                    zorder=3,
                )
            points = experiment.get((particle, nucleus), [])
            for lo, hi, value, stat, syst in points:
                ax.add_patch(
                    Rectangle(
                        (lo, value - syst),
                        hi - lo,
                        2 * syst,
                        facecolor="0.75",
                        edgecolor="black",
                        alpha=systematic_alpha,
                        linewidth=1.0,
                        zorder=8,
                    )
                )
            if points:
                data_handle = ax.errorbar(
                    [(p[0] + p[1]) / 2 for p in points],
                    [p[2] for p in points],
                    yerr=[p[3] for p in points],
                    fmt="o",
                    linestyle="none",
                    color="black",
                    zorder=10,
                    capsize=2,
                    markersize=6,
                )

    if data_handle is None and not plotted_scenarios:
        warn_skip("No available data for CLAS R_A figure")
        plt.close(fig)
        return
    scenarios = [s for s in scenarios if s["label"] in plotted_scenarios]
    if not model_comparison:
        order = {pid: i for i, pid in enumerate(PROFILE_STYLES)}
        scenarios.sort(key=lambda s: order.get(s["profile_id"], len(order)))
    handles = [
        Line2D(
            [],
            [],
            color=s["color"],
            linestyle=s["linestyle"],
            linewidth=theory_linewidth,
            label=s["label"],
        )
        for s in scenarios
    ]
    ax = axes[0, 0]
    if data_handle is not None:
        legend_box = Patch(facecolor="0.75", edgecolor="black", alpha=systematic_alpha, linewidth=1.0)
        # HERMES uses a separate data glyph with heavier caps in the legend.
        data_handle = ax.errorbar(
            [], [], yerr=[], fmt="o", color="black", markersize=10,
            elinewidth=1.2, capthick=1.2, capsize=3.6,
        )
        data_handle = (legend_box, data_handle)
    draw_ratio_legend(ax, handles, [s["label"] for s in scenarios],
                      profile_comparison=not model_comparison, data_handle=data_handle,
                      experiment_label="CLAS")
    if args.title:
        fig.suptitle(args.title, fontsize=24)
    fig.subplots_adjust(
        left=0.09, right=0.98, bottom=0.13, top=0.89 if args.title else 0.94
    )
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for extension in (".pdf", ".png"):
        path = args.output_dir / (Path(args.output_filename).stem + extension)
        fig.savefig(path, dpi=200)
        print(f"Wrote: {path}")
    plt.close(fig)


if __name__ == "__main__":
    main(default_config=SCRIPT_DIR / "RA_vs_zh_inputs.yaml")
