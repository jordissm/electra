#!/usr/bin/env python3
"""Plot HERMES Fig. 2 observables using the analyzer's selected DIS samples."""

import argparse
import csv
import math
import os
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.legend_handler import HandlerTuple
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import AutoMinorLocator, LogLocator, MaxNLocator, NullFormatter

from hermes2007 import load_ratio, ratio_base
from plot_inputs import optional_data, warn_skip
from plot_watermark import add_preliminary_watermark
from profile_styles import OPTIONAL_PROFILE_IDS, PROFILE_STYLES
from model_comparison.R_A.plot_RA_vs_zh import load_yaml_config, particle_from_description


ROOT = Path(__file__).resolve().parents[3]
AXES = {"nu": (r"$\nu$ [GeV]", (4, 23.5)),
        "zh": (r"$z_h$", (0.1, 1.3)),
        "Q2": (r"$Q^2$ [GeV$^2$]", (1, 25))}
LABELS = {"pip": r"$\pi^+$", "pim": r"$\pi^-$", "pi0": r"$\pi^0$",
          "kp": r"$K^+$", "km": r"$K^-$", "p": r"$p$", "pbar": r"$\bar p$"}


def experimental_points(data_dir, nucleus, axis, species):
    directory = Path(data_dir) / nucleus / f"function_of_{axis}"
    for path in sorted(directory.glob("Table*.csv")):
        text = path.read_text()
        if not any(particle_from_description(line) == species for line in text.splitlines()):
            continue
        rows = csv.reader(line for line in text.splitlines() if line and not line.startswith("#"))
        next(rows)
        return [tuple(map(float, row[:8])) for row in rows if len(row) >= 8]
    raise FileNotFoundError(f"Missing HERMES table: {nucleus}, {species}, {axis} in {directory}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, help="Existing model/cross-section-profile R_A YAML/JSON config")
    parser.add_argument(
        "--comparison", choices=("model", "cross-section-profile", "formation-time"), default="model",
        help="Comparison type; formation-time is a compatibility alias for cross-section-profile.",
    )
    parser.add_argument("--particles", nargs="+", choices=tuple(LABELS), default=["pip", "kp", "p"])
    parser.add_argument("--data-dir", default=str(ROOT / "analysis/experimental_data/HERMES/R_A"))
    parser.add_argument("--no-exp", action="store_true")
    parser.add_argument("--no-errorbars", action="store_true")
    parser.add_argument("--include-profiles-abc", action="store_true",
                        default=os.environ.get("HERMES_INCLUDE_PROFILES_ABC") == "1",
                        help="Include Profiles A–C in the profile comparison (also HERMES_INCLUDE_PROFILES_ABC=1)")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--output-filename", default="RA_fig2.pdf")
    parser.add_argument("--ylim", nargs=2, type=float, help="Override the ratio range for all panels")
    args = parser.parse_args()
    config_path = Path(args.config).resolve()
    config = load_yaml_config(str(config_path))
    if ratio_base(config) != "/HERMES_2007/zh/multiplicity":
        warn_skip("Fig. 2 requires the HERMES_2007 analysis")
        return
    profile_comparison = args.comparison in ("cross-section-profile", "formation-time")
    ylim = args.ylim or ((-0.08, 1.48) if profile_comparison else (0.3, 1.6))
    if profile_comparison:
        from cross_section_profile_comparison.R_A.plot_RA_vs_zh import scenario_defs_from_config
        scenarios = scenario_defs_from_config(config, str(config_path.parent), profile_styles=PROFILE_STYLES)
        if not args.include_profiles_abc:
            scenarios = [s for s in scenarios if s["profile_id"] not in OPTIONAL_PROFILE_IDS]
        order = {pid: i for i, pid in enumerate(PROFILE_STYLES)}
        scenarios.sort(key=lambda s: order.get(s["profile_id"], len(order)))
    else:
        from model_comparison.R_A.plot_RA_vs_zh import scenario_defs_from_config
        scenarios = scenario_defs_from_config(config, str(config_path.parent))
    nuclei = config.get("nuclei", ["He", "Ne", "Kr", "Xe"])
    colors = {name: f"C{i}" for i, name in enumerate(nuclei)}
    rows = len(args.particles)
    figsize = (15, 3.65 * rows + 2.7) if profile_comparison else (11, 2.6 * rows)
    fig, axes = plt.subplots(rows, 3, squeeze=False, figsize=figsize, sharey=True)
    theory_width = 2.2 if profile_comparison else 1.2
    plotted = 0
    plotted_data = False
    plotted_nuclei = set()
    plotted_scenarios = set()
    for ip, species in enumerate(args.particles):
        for column, axis in enumerate(AXES):
            ax = axes[ip, column]
            label, limits = AXES[axis]
            if profile_comparison and axis == "zh":
                limits = (0.075, 1.05)
                ticks = [0.25, 0.5, 0.75, 1.0]
                ax.set_xticks(ticks, [str(tick) for tick in ticks])
            if axis == "Q2":
                ax.set_xscale("log")
                if profile_comparison:
                    padding_factor = 10**0.05
                    limits = (1 / padding_factor, 10 * padding_factor)
                    ticks = [1, 2, 4, 8, 10]
                else:
                    ticks = [1, 2, 4, 8, 25]
                ax.set_xticks(ticks, [str(tick) for tick in ticks])
            ax.set(xlim=limits, ylim=ylim)
            if profile_comparison:
                ax.axhline(1, color="0.65", linewidth=1.0, zorder=0)
                ax.yaxis.set_major_locator(MaxNLocator(nbins=8, prune="upper"))
                ax.yaxis.set_minor_locator(AutoMinorLocator(2))
                if axis == "Q2":
                    ax.xaxis.set_minor_locator(LogLocator(base=10, subs=[i / 2 for i in range(2, 20)]))
                    ax.xaxis.set_minor_formatter(NullFormatter())
                else:
                    ax.xaxis.set_minor_locator(AutoMinorLocator(5))
                ax.tick_params(which="both", labelsize=20, top=True, left=column == 0,
                               labelbottom=ip == rows - 1)
                if ip == rows - 1:
                    ax.set_xlabel(label, fontsize=24, labelpad=10)
                if column == 0:
                    ax.set_ylabel(r"$R_A^h$", fontsize=24, labelpad=10)
                ax.text(.95, .95, r"$\boldsymbol{" + LABELS[species].strip("$") + "}$",
                        transform=ax.transAxes, ha="right", va="top", fontsize=26)
            else:
                ax.axhline(1, color="0.7", linewidth=0.7)
                ax.set_xlabel(label)
                if column == 0:
                    ax.set_ylabel(r"$R_A^h$" + "  " + LABELS[species])
            if ip == 0:
                cut = {"nu": r"$z_h>0.2$", "zh": r"$\nu>6$ GeV", "Q2": r"$\nu>6$ GeV, $z_h>0.2$"}[axis]
                if profile_comparison:
                    ax.set_title(cut, fontsize=24, fontweight="bold", pad=12)
                else:
                    ax.set_title(cut, fontsize=10)
            for nucleus in nuclei:
                points = [] if args.no_exp else (optional_data(experimental_points, args.data_dir, nucleus, axis, species) or [])
                # Plot a bin average at the paper's quoted mean, including its wide last bin.
                positions = {round((row[1] + row[2]) / 2, 8): row[0] for row in points}
                for scenario in scenarios:
                    nucleus_file = scenario["nuclei"].get(nucleus)
                    if not nucleus_file:
                        warn_skip(f"Scenario {scenario['label']} has no {nucleus} input")
                        continue
                    values = optional_data(load_ratio, nucleus_file, scenario["deuterium"], axis, species)
                    if values is None:
                        continue
                    x, y, error = values
                    x = [positions.get(round(value, 8), value) for value in x]
                    if not x:
                        continue
                    plotted += 1
                    plotted_nuclei.add(nucleus)
                    plotted_scenarios.add(scenario["label"])
                    ax.plot(x, y, color=colors[nucleus], linestyle=scenario["linestyle"], linewidth=theory_width)
                    if not args.no_errorbars:
                        ax.fill_between(x, [v - e for v, e in zip(y, error)],
                                        [v + e for v, e in zip(y, error)], color=colors[nucleus],
                                        alpha=0.25 if profile_comparison else 0.1,
                                        linewidth=0 if profile_comparison else None)
                if points:
                    plotted_data = True
                    plotted += 1
                    plotted_nuclei.add(nucleus)
                    ax.errorbar([r[0] for r in points], [r[3] for r in points],
                                yerr=[max(abs(r[4]), abs(r[5])) for r in points],
                                fmt="o", markersize=6 if profile_comparison else 3, color=colors[nucleus],
                                linewidth=1.5 if profile_comparison else 0.7,
                                zorder=10 if profile_comparison else 2)
                    ax.errorbar([r[0] for r in points], [r[3] for r in points],
                                yerr=[math.hypot(max(abs(r[4]), abs(r[5])), max(abs(r[6]), abs(r[7]))) for r in points],
                                fmt="none", color=colors[nucleus], linewidth=1.0 if profile_comparison else 0.5,
                                capsize=2, zorder=9 if profile_comparison else 2)
    if not plotted:
        warn_skip("No available data for HERMES Fig. 2")
        plt.close(fig)
        return
    nucleus_handles = [Line2D([], [], color=colors[n], label=n) for n in nuclei if n in plotted_nuclei]
    theory_handles = [Line2D([], [], color="black", linestyle=s["linestyle"], label=s["label"])
                      for s in scenarios if s["label"] in plotted_scenarios]
    if profile_comparison:
        ax = axes[0, 0]
        legend_style = dict(ncols=1, fontsize=15, frameon=False)
        for handle in nucleus_handles + theory_handles:
            handle.set_linewidth(theory_width)
        profile_handles = list(theory_handles)
        profile_labels = [handle.get_label() for handle in theory_handles]
        if plotted_data:
            box = Patch(facecolor="0.75", edgecolor="black", alpha=0.35, linewidth=1.0)
            marker = ax.errorbar([], [], yerr=[], fmt="o", color="black", markersize=10,
                                 elinewidth=1.2, capthick=1.2, capsize=3.6)
            profile_handles.insert(0, (box, marker))
            profile_labels.insert(0, "HERMES")
        if nucleus_handles:
            target_legend = ax.legend(handles=nucleus_handles, loc="lower left", **legend_style)
            if profile_handles:
                ax.add_artist(target_legend)
        if profile_handles:
            ax.legend(profile_handles, profile_labels, loc="lower right",
                      handler_map={tuple: HandlerTuple(ndivide=1, pad=0)}, **legend_style)
        fig.subplots_adjust(left=.09, right=.98, top=1 - .65 / figsize[1],
                            bottom=1.05 / figsize[1], wspace=0, hspace=0)
    else:
        handles = nucleus_handles + theory_handles
        fig.legend(handles=handles, loc="lower center", ncol=min(4, len(handles)), fontsize=9)
        fig.tight_layout(rect=(0, 0.10, 1, 1))
    output = Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)
    add_preliminary_watermark(fig)
    for extension in (".pdf", ".png"):
        path = output / (Path(args.output_filename).stem + extension)
        fig.savefig(path, dpi=180)
        print(f"Wrote: {path}")
    plt.close(fig)


if __name__ == "__main__":
    main()
