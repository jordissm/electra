"""Check the HERMES 2011 figure and its inputs without simulation events."""

import math
import os
from pathlib import Path
import sys
import tempfile
import unittest

os.environ.setdefault("MPLBACKEND", "Agg")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "analysis/scripts"))
from HERMES import plot_hermes_2011 as plot


class Hermes2011PlotsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def figure(self, points, scenarios):
        fig = plot.create_figure(points, scenarios)
        self.addCleanup(plot.plt.close, fig)
        return fig

    def test_empty_grid(self):
        fig = self.figure({}, [])
        self.assertEqual(len(fig.axes), 18)
        self.assertEqual([ax.get_title() for ax in fig.axes[:3]], ["Ne", "Kr", "Xe"])
        self.assertEqual([ax.texts[0].get_text() for ax in fig.axes[::3]],
                         [r"$\pi^+$", r"$\pi^-$", r"$K^+$", r"$K^-$", r"$p$", r"$\bar{p}$"])
        for ax in fig.axes:
            self.assertEqual(ax.get_xlim(), (4, 23.5))
            self.assertEqual(len(ax.lines), 1)  # Unity reference only.
            self.assertFalse(ax.patches or ax.collections)
        self.assertFalse(fig.texts)
        self.assertEqual(len(fig.axes[0].get_legend().get_texts()), 3)

    def test_measurements_have_bin_width_boxes_and_statistical_bars(self):
        path = self.root / "HERMES_2011.csv"
        path.write_text("particle,nucleus,zh_low,zh_high,nu_low,nu_high,nu,R,stat,sys\n"
                        "pbar,Xe,0.2,0.4,6,8,7.1,0.8,0.04,0.05\n"
                        "pbar,Xe,0.4,0.7,6,8,7.1,0.9,0.04,0.05\n"
                        "pbar,Xe,0.7,,6,8,7.1,1,0.04,0.05\n")
        fig = self.figure(plot.load_experiment(path), [])
        ax = fig.axes[-1]
        self.assertEqual(len(ax.patches), 3)
        self.assertEqual(ax.patches[0].get_bbox().bounds[:3], (6, .75, 2))
        self.assertAlmostEqual(ax.patches[0].get_height(), .1)
        self.assertEqual([(e.lines[0].get_color(), e.lines[0].get_marker()) for e in ax.containers],
                         [("red", "o"), ("green", "s"), ("blue", "^")])
        bar = ax.containers[0].lines[2][0].get_segments()[0]
        self.assertEqual(bar[:, 0].tolist(), [7.1, 7.1])
        self.assertAlmostEqual(bar[1, 1] - bar[0, 1], .08)

    def test_sliced_ratio_and_selection(self):
        for target, value in (("d", 2), ("Ne", 1)):
            (self.root / target).write_text(f"""# YAML | shared analysis
BEGIN YODA_HISTO1D_V2 /HERMES_2011/nu_zh/zh_bin0/multiplicity_pip
Analysis: HERMES_2011
Selection: YAML_V1_nu_zh
Dimensions: 2
Normalization: per_DIS
Uncertainty: EventRatioStandardError
Frame: TRF
Weighting: unit
BeamEnergyGeV: 27.6
BeamMassGeV: 0.000511
BeamDirection: -z
Axis: nu
DensityAxes:
Slice1: zh 0.2 0.4
# xlow xhigh sumw sumw2 sumwx sumwx2 numEntries
6 8 {value} 0.04 0 0 20
END YODA_HISTO1D_V2
""")
        scenario = {"deuterium": self.root / "d", "nuclei": {"Ne": self.root / "Ne"}}
        x, y, errors = plot.load_ratio(scenario, "Ne", "pip", 0)
        self.assertEqual((x, y), ([7], [.5]))
        self.assertAlmostEqual(errors[0], math.hypot(.1, .05))
        self.assertEqual(plot.load_ratio(scenario, "Ne", "pip", 0, [(6, 8, 7.1)])[0], [7.1])
        with self.assertRaisesRegex(ValueError, "nu bins"):
            plot.load_ratio(scenario, "Ne", "pip", 0, [(5, 9, 7.1)])
        path = self.root / "Ne"
        path.write_text(path.read_text().replace("zh 0.2 0.4", "zh 0.2 0.5"))
        with self.assertRaisesRegex(ValueError, "slice"):
            plot.load_ratio(scenario, "Ne", "pip", 0)
