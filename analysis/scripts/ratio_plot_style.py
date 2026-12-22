"""Panel and legend formatting for hadron multiplicity ratios versus z_h."""

import math

from matplotlib.legend_handler import HandlerTuple
from matplotlib.patches import Patch
from matplotlib.ticker import AutoMinorLocator, MaxNLocator, MultipleLocator
from matplotlib.transforms import offset_copy

DEFAULT_XLIM = (-0.05, 1.05)
DEFAULT_YLIM = (-0.08, 1.48)


def format_ratio_panel(ax, particle_label, nucleus, xlim, ylim, frame_linewidth):
    panel = ax.get_subplotspec()
    axis_fontsize = 24
    ax.set(xlim=xlim, ylim=ylim)
    if frame_linewidth is not None:
        for spine in ax.spines.values():
            spine.set_linewidth(frame_linewidth)
        ax.tick_params(which="both", width=frame_linewidth)
    ax.axhline(1, color="0.65", linewidth=1.0, zorder=1)
    # Suppress duplicate labels where the adjoining frames meet.
    ax.xaxis.set_major_locator(MultipleLocator(0.2))
    ax.set_xticks(
        [
            x
            for x in ax.get_xticks()
            if xlim[0] <= x <= xlim[1]
            and (panel.is_first_col() or not math.isclose(x, xlim[0], abs_tol=1e-10))
        ]
    )
    ax.xaxis.set_minor_locator(AutoMinorLocator(2))
    ax.yaxis.set_major_locator(
        MaxNLocator(nbins=8, prune=None if panel.is_first_row() else "upper")
    )
    ax.yaxis.set_minor_locator(AutoMinorLocator(2))
    ax.tick_params(which="both", labelsize=20, top=True)
    if panel.is_first_row():
        ax.set_title(nucleus, fontsize=axis_fontsize, fontweight="bold", pad=5)
    if panel.is_last_row():
        ax.set_xlabel(r"$z_h$", fontsize=axis_fontsize)
        if not panel.is_first_col() and ax.get_xticks().size:
            # Keep the first label clear of the preceding panel's last label.
            ax.get_xticklabels()[0].set_ha("left")
    else:
        ax.tick_params(labelbottom=False)
    if panel.is_first_col():
        ax.set_ylabel(r"$R^h_A$", fontsize=axis_fontsize)
    else:
        ax.tick_params(axis="y", which="both", left=False, labelleft=False)
    ax.text(
        0.95,
        0.95,
        particle_label,
        transform=ax.transAxes,
        ha="right",
        va="top",
        fontsize=26,
    )


def measurement_legend_handle(ax, systematic_alpha=0.35):
    """Overlay the point and its statistical error bar on the systematic box."""
    box = Patch(facecolor="0.75", edgecolor="black", alpha=systematic_alpha, linewidth=1.0)
    marker = ax.errorbar([], [], yerr=[], fmt="o", color="black", markersize=10,
                         elinewidth=1.2, capthick=1.2, capsize=3.6)
    return box, marker


def draw_ratio_legend(ax, handles, labels, *, profile_comparison, data_handle, experiment_label):
    fig = ax.figure
    legend_options = dict(
        loc="lower left", bbox_to_anchor=(0.02, 0.02), frameon=False, fontsize=15,
        borderaxespad=0, handler_map={tuple: HandlerTuple(ndivide=1, pad=0)},
    )
    if handles and profile_comparison:
        theory_legend = ax.legend(handles, labels, ncols=2, **legend_options)
        if data_handle is not None:
            ax.add_artist(theory_legend)
            # Anchor the experiment label above the actual number of theory rows, even with missing profiles.
            height_inches = theory_legend.get_window_extent().height / fig.dpi
            legend_options["bbox_transform"] = offset_copy(
                ax.transAxes, fig=fig, y=height_inches, units="inches"
            )
        handles, labels = [], []
    if data_handle is not None:
        handles.insert(0, data_handle)
        labels.insert(0, experiment_label)
    if handles:
        ax.legend(handles, labels, **legend_options)
