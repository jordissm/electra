"""Watermark preliminary analysis figures before export."""


def add_preliminary_watermark(figure):
    width, height = figure.get_size_inches()
    watermark = figure.text(
        .5, .5, "PRELIMINARY", transform=figure.transFigure,
        ha="center", va="center", rotation=25,
        fontsize=min(7 * width, 18 * height), fontfamily="DejaVu Sans",
        fontweight="bold", color="red", alpha=.24, zorder=1000, usetex=False,
    )
    watermark.set_in_layout(False)
