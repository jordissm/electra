"""Common legends for the HERMES deuterium profile comparisons."""

from matplotlib.legend_handler import HandlerTuple

from ratio_plot_style import measurement_legend_handle


def draw_legend(ax, handles, *, show_data=False, loc="lower left"):
    labels = [handle.get_label() for handle in handles]
    if show_data:
        handles = [measurement_legend_handle(ax), *handles]
        labels.insert(0, "HERMES")
    return ax.legend(
        handles=handles, labels=labels, loc=loc, bbox_to_anchor=(0.02, 0.02),
        handler_map={tuple: HandlerTuple(ndivide=1, pad=0)},
        frameon=False, fontsize=15, borderaxespad=0.0,
    )
