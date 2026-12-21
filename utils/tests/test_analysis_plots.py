"""Analysis routing checks with small synthetic YODA histograms."""

import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "analysis/scripts"))
from HERMES.hermes2007 import load_ratio
from HERMES.spectra import FORMATION, matching_histograms, ratio_points_with_errors, spectrum
from CLAS import clas2021
from EMC import emc1991
from plot_inputs import MissingDataError
from yoda_inputs import select_analysis


class AnalysisPlotsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.args = SimpleNamespace(analysis="HERMES_2012", axis="zh", hist_base=None)

    def sample(self, filename, analysis="HERMES_2012", *, source="cuts", value=2,
               edge=.2, species="pip", **annotations):
        path = self.root / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        metadata = dict(Analysis=analysis, Selection="YAML_V1_zh", Frame="TRF", Weighting="unit",
                        Axis="zh", Dimensions=1, BeamDirection="-z", BeamEnergyGeV=27.6,
                        BeamMassGeV=.000511, TargetA=2, TargetZ=1, DensityAxes="zh",
                        Normalization="per_DIS", Uncertainty="EventRatioStandardError")
        metadata.update(annotations)
        lines = [f"# YAML | {source}", f"BEGIN YODA_HISTO1D_V2 /{analysis}/zh/multiplicity_{species}"]
        lines.extend(f"{k}: {v}" for k, v in metadata.items())
        lines.extend(["# xlow xhigh sumw sumw2 sumwx sumwx2 numEntries",
                      f"0.1 {edge} {value} 0.04 0 0 20", "0.2 0.3 1 0.01 0 0 20",
                      "END YODA_HISTO1D_V2"])
        path.write_text("\n".join(lines) + "\n")
        return path

    def test_normalized_values_event_errors_and_target(self):
        path = self.sample("d.yoda")
        self.assertEqual(select_analysis([path]), "HERMES_2012")
        _, values, errors = spectrum(path, self.args, "pip", None)
        self.assertEqual(values, [2, 1])
        self.assertEqual(errors, [.2, .1])
        for key, value in [("TargetA", 4), ("Normalization", "raw_hadrons"), ("DensityAxes", "")]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                spectrum(self.sample(key, **{key: value}), self.args, "pip", None)
        self.assertEqual(FORMATION["000000"][0], "Late formation")
        self.assertEqual(FORMATION["000005"][0], "Early formation")

    def test_mixed_analyses_and_bin_validation(self):
        d = self.sample("d.yoda")
        n = self.sample("n.yoda", value=1, TargetA=4)
        with self.assertRaises(MissingDataError):
            load_ratio(n, d, "zh", "pip")
        _, ratio, errors = load_ratio(n, d, "zh", "pip", "HERMES_2012")
        self.assertEqual(ratio, [.5, 1])
        self.assertAlmostEqual(errors[0], math.hypot(.1, .05))
        with self.assertRaisesRegex(ValueError, "bin edges"):
            load_ratio(self.sample("other", edge=.19), d, "zh", "pip", "HERMES_2012")
        for other in (self.sample("cuts", source="different"), self.sample("year", "HERMES_2011")):
            with self.assertRaises(ValueError):
                select_analysis([d, other])
            with self.assertRaises(ValueError):
                load_ratio(other, d, "zh", "pip", "HERMES_2012")

    def test_distinct_pt_and_pt_squared(self):
        path = self.sample("pt2", Axis="pT2", Dimensions=3, Slice1="zh 0.2 0.4", Slice2="xB 0.1 0.2")
        self.assertFalse(list(matching_histograms(path, "HERMES_2012", "pT")))

    def test_hermes_2012_event_axes_require_bin_dis_and_z_density_only(self):
        for axis in ("Q2", "xB"):
            self.args.axis = axis
            for total, density in [(False, "zh"), (True, "zh"), (False, f"{axis} zh"), (True, f"{axis} zh")]:
                meta = {"DISDenominator": "total_accepted"} if total else {}
                path = self.sample(f"{axis}-{total}-{density}", Axis=axis, Dimensions=2, Slice1="zh 0.2 0.3",
                                   DensityAxes=density, Selection=f"YAML_V1_{axis}_zh", **meta)
                path.write_text(path.read_text().replace("/zh/", f"/{axis}_zh/zh_bin0/"))
                with self.subTest(axis=axis, total=total, density=density):
                    if not total and density == "zh":
                        _, values, errors = spectrum(path, self.args, "pip", None, (.2, .3))
                        self.assertEqual((values, errors), ([2, 1], [.2, .1]))
                    else:
                        with self.assertRaisesRegex(ValueError, "per_dis"):
                            spectrum(path, self.args, "pip", None, (.2, .3))

    def test_hermes_2012_uses_matching_bins_including_low_z(self):
        self.args.zh_bin_edges = [.1, .15, .2]
        with self.assertRaisesRegex(ValueError, "bin edges"):
            spectrum(self.sample("old"), self.args, "pip", None)
        data = ([.131, .179, .228], [2, 1, 1], [0]*3, [0]*3, [(.1, .15), (.15, .2), (.2, .25)])
        # No positive simulated point in the middle bin. Do not interpolate over it.
        xs, ratios, errors = ratio_points_with_errors([.125, .225], [4, 1], [.2, .1], data, self.args.analysis)
        self.assertEqual(xs, [.131, .228])
        self.assertEqual(ratios, [2, 1])
        self.assertEqual(errors, [.1, .1])

    def test_named_experiment_inputs(self):
        p = self.sample("clas", "CLAS_trial")
        self.assertEqual(clas2021.load_ratio(p, p, "pip", analysis="CLAS_trial")[1], [1, 1])
        p = self.sample("emc", "EMC_trial", BeamEnergyGeV=120, BeamMassGeV=.1056583755, species="charged")
        self.assertEqual(emc1991.load_ratio(p, p, analysis="EMC_trial")[0], 120)

    def test_launcher_keeps_named_datasets_separate(self):
        analysis = self.root / "analysis"
        comparison = "cross_section_profile_comparison"
        shutil.copytree(ROOT / "analysis/scripts", analysis / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        launcher = f"run_HERMES_{comparison}_plot_scripts_e_d.sh"
        shutil.copy2(ROOT / "analysis" / launcher, analysis)
        base = Path("HERMES") / comparison / "e_d/HERMES_2012"
        for dataset in ("first", "second"):
            profile = self.sample(analysis / "output/data" / base / dataset / "profile_000000.yoda")
            # A three-dimensional histogram in the file must not create extra figures.
            sliced = self.sample("slices", Axis="pT2", Dimensions=3, DensityAxes="pT2 zh",
                                 Slice1="zh 0.2 0.4", Slice2="xB 0.1 0.2", Selection="YAML_V1_pt2_zh_xb")
            block = sliced.read_text().split("\n", 1)[1].replace("/zh/", "/pt2_zh_xb/zh_bin0/xB_bin0/")
            profile.write_text(profile.read_text() + block)
            result = subprocess.run(["bash", analysis / launcher, "--dataset", dataset, "--no-exp"],
                                    cwd=self.root, text=True,
                                    capture_output=True, env=dict(os.environ, PYTHON=sys.executable, MPLBACKEND="Agg"))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("no matching dndptdz", result.stderr)
        for dataset in ("first", "second"):
            directory = analysis / "output/plots" / base / dataset
            self.assertEqual(sorted(p.name for p in directory.iterdir()), ["dndz.pdf", "dndz.png"])

    def test_legacy_spectra_do_not_write_to_ratio_directory(self):
        analysis = self.root / "analysis"
        comparison = "cross_section_profile_comparison"
        shutil.copytree(ROOT / "analysis/scripts", analysis / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        script = analysis / "scripts/HERMES" / comparison / "e_d/plot_dndz.py"
        path = self.root / "profile_000000.yoda"
        path.write_text("BEGIN YODA_HISTO1D_V2 /ELECTRA_MC_2026_DNDZ/dN_dz_pip\n"
                        "# xlow xhigh sumw sumw2 sumwx sumwx2 numEntries\n"
                        "0.1 0.2 1 0.01 0 0 20\n0.2 0.3 2 0.04 0 0 20\nEND YODA_HISTO1D_V2\n")
        subprocess.run([sys.executable, script, "--analysis", "legacy", "--profile-files", path, "--no-exp"],
                       cwd=self.root, capture_output=True, check=True, env=dict(os.environ, MPLBACKEND="Agg"))
        plots = analysis / "output/plots/HERMES" / comparison
        self.assertTrue((plots / "e_d/legacy/default/dndz.pdf").is_file())
        self.assertFalse((plots / "R_A").exists())
