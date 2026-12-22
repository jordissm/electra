"""Exercise model configs, output routing, launchers and missing-input behavior."""

import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]


class ModelComparisonPlotsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="electra-model-plots-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.analysis = self.root / "analysis"
        shutil.copytree(ROOT / "analysis/scripts", self.analysis / "scripts",
                        ignore=shutil.ignore_patterns("__pycache__"))
        for path in (ROOT / "analysis").glob("*.sh"):
            shutil.copy2(path, self.analysis / path.name)
        shutil.copy2(ROOT / "analysis/run_all_plot_scripts.py", self.analysis)
        self.env = dict(os.environ, PYTHON=sys.executable, MPLBACKEND="Agg")

    def execute(self, launcher, *args):
        result = subprocess.run(["bash", str(self.analysis / launcher), *map(str, args)],
                                cwd=self.root, env=self.env, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def populate_models(self, experiment):
        config = self.analysis / f"scripts/{experiment}/model_comparison/R_A/RA_vs_zh_inputs.yaml"
        entries = json.loads(config.read_text())["scenarios"]
        paths = set()
        for entry in entries:
            if experiment == "CLAS":
                paths.update([entry["deuterium"], *entry["nuclei"].values()])
            else:
                for sample in entry["samples"]:
                    paths.update((sample["deuterium"], sample["nuclear"]))
        for value in paths:
            path = (config.parent / value.replace("{beam}", "100")).resolve()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(self.yoda(experiment))

    @staticmethod
    def yoda(experiment):
        blocks = ["# YAML | synthetic shared model test selection"]
        histograms = [("zh", None, None)]
        if experiment == "CLAS":
            histograms += [("zh_Q2_nu", iq, inu) for iq in range(3) for inu in range(3)]
        q2_edges = (1.0, 1.3, 1.8, 4.1)
        nu_edges = (2.2, 3.2, 3.7, 4.2)
        for name, iq, inu in histograms:
            for species in (("pip", "pim") if experiment == "CLAS" else ("charged",)):
                analysis = "CLAS_2021" if experiment == "CLAS" else "EMC_100"
                base = f"/{analysis}/{name}"
                if iq is not None:
                    base += f"/Q2_bin{iq}/nu_bin{inu}"
                blocks += [
                    f"BEGIN YODA_HISTO1D_V2 {base}/multiplicity_{species}",
                    f"Analysis: {analysis}", f"Selection: YAML_V1_{name}", "Axis: zh",
                    f"Dimensions: {3 if iq is not None else 1}", "Normalization: per_DIS",
                    "Uncertainty: EventRatioStandardError", "Frame: TRF", "Weighting: unit",
                    f"BeamEnergyGeV: {5.014 if experiment == 'CLAS' else 100}",
                    f"BeamMassGeV: {0.000511 if experiment == 'CLAS' else 0.1056583755}",
                    "BeamDirection: -z", "DensityAxes: zh",
                ]
                if iq is not None:
                    blocks += [f"Slice1: Q2 {q2_edges[iq]} {q2_edges[iq + 1]}",
                               f"Slice2: nu {nu_edges[inu]} {nu_edges[inu + 1]}"]
                blocks += ["# xlow xhigh sumw sumw2 sumwx sumwx2 numEntries",
                           "0.2 0.3 1 0.01 0 0 10", "END YODA_HISTO1D_V2"]
        return "\n".join(blocks) + "\n"

    def test_clas_launcher_uses_model_defaults_for_all_three_figures(self):
        self.populate_models("CLAS")
        self.execute("run_CLAS_model_comparison_plot_scripts_R_A.sh", "--no-exp")
        output = self.analysis / "output/plots/CLAS/model_comparison/R_A"
        for name in ("RA_vs_zh", "RA_vs_zh_binned_Q2_nu_pip", "RA_vs_zh_binned_Q2_nu_pim"):
            for extension in ("pdf", "png"):
                self.assertGreater((output / f"{name}.{extension}").stat().st_size, 1000)
        self.assertFalse((self.analysis / "output/plots/CLAS/cross_section_profile_comparison").exists())

    def test_emc_launcher_uses_model_defaults_and_skips_missing_experiment(self):
        self.populate_models("EMC")
        result = self.execute("run_EMC_model_comparison_plot_scripts_R_A.sh")
        self.assertIn("Missing EMC data", result.stderr)
        output = self.analysis / "output/plots/EMC/model_comparison/R_A"
        self.assertTrue((output / "RA_vs_zh.pdf").read_bytes().startswith(b"%PDF"))
        self.assertTrue((output / "RA_vs_zh.png").read_bytes().startswith(b"\x89PNG"))

    def test_absent_model_inputs_skip_successfully(self):
        for experiment in ("CLAS", "EMC"):
            with self.subTest(experiment=experiment):
                result = self.execute(f"run_{experiment}_model_comparison_plot_scripts_R_A.sh", "--no-exp")
                self.assertIn("No available data", result.stderr)
                output = self.analysis / f"output/plots/{experiment}/model_comparison/R_A"
                self.assertFalse(list(output.glob("*.png")))

    def test_emc_aggregate_keeps_data_only_figures_in_each_comparison(self):
        data = self.root / "experiment.csv"
        data.write_text("nucleus,z,R,error\nCu,0.25,0.9,0.1\n")
        result = self.execute("run_EMC_plot_scripts.sh", "--data-only", "--data-file", data)
        self.assertIn(f"[info] Expected file experiment.csv found in {data.resolve().parent}", result.stdout)
        self.assertNotIn("[warn] Wrote", result.stdout)
        for comparison in ("model_comparison", "cross_section_profile_comparison"):
            self.assertTrue((self.analysis / f"output/plots/EMC/{comparison}/R_A/RA_vs_zh.pdf").is_file())

    def test_all_runner_dispatches_nine_workflows_and_model_overrides(self):
        result = self.execute("run_all_plot_scripts.sh", "--dry-run",
                              "--clas-model-config", "custom-clas.json",
                              "--emc-model-config", "custom-emc.json")
        self.assertEqual(len([line for line in result.stdout.splitlines() if line.startswith("bash ")]), 9)
        self.assertIn("run_CLAS_model_comparison_plot_scripts_R_A.sh --config custom-clas.json", result.stdout)
        self.assertIn("run_EMC_model_comparison_plot_scripts_R_A.sh --config custom-emc.json", result.stdout)
        result = self.execute("run_all_plot_scripts.sh", "--dry-run", "--clas-data-only", "--emc-data-only")
        self.assertIn("run_CLAS_model_comparison_plot_scripts_R_A.sh --data-only", result.stdout)
        self.assertIn("run_CLAS_cross_section_profile_comparison_plot_scripts_R_A.sh --data-only", result.stdout)
        self.assertIn("run_EMC_model_comparison_plot_scripts_R_A.sh --data-only", result.stdout)
        self.assertIn("run_EMC_cross_section_profile_comparison_plot_scripts_R_A.sh --data-only", result.stdout)

    def test_hermes_defaults_in_full_runner(self):
        result = self.execute("run_all_plot_scripts.sh", "--dry-run")
        commands = [shlex.split(line) for line in result.stdout.splitlines() if line.startswith("bash ")]
        for comparison in ("model_comparison", "cross_section_profile_comparison"):
            stem = f"run_HERMES_{comparison}_plot_scripts"
            args = {Path(c[1]).name: c[2:] for c in commands}
            self.assertEqual(args[stem + "_e_d.sh"], ["--analysis", "HERMES_2012"])
            self.assertEqual(args[stem + "_R_A.sh"], [])
            config = self.analysis / "scripts/HERMES" / comparison / "R_A/RA_vs_zh_inputs.yaml"
            self.assertEqual(json.loads(config.read_text())["analysis"], "HERMES_2007")

    def test_hermes_ratio_wrappers_write_empty_2011_grids(self):
        result = self.execute("run_HERMES_plot_scripts.sh", "--observable", "R_A", "--no-exp")
        self.assertEqual(result.stdout.count("[warn] Wrote empty figure (all datasets were missing or skipped)"), 4)
        self.assertEqual(result.stdout.count("Warning: empty plot"), 2)
        self.assertIn("2 completed, 0 failed", result.stdout)
        for comparison in ("model_comparison", "cross_section_profile_comparison"):
            output = self.analysis / "output/plots/HERMES/HERMES_2011" / comparison / "R_A"
            for extension in ("pdf", "png"):
                self.assertGreater((output / f"RA_vs_nu_binned_zh.{extension}").stat().st_size, 0)

    def test_summary_centers_and_distinguishes_empty_from_skipped(self):
        for comparison in ("model_comparison", "cross_section_profile_comparison"):
            launcher = self.analysis / f"run_HERMES_{comparison}_plot_scripts_R_A.sh"
            launcher.write_text("echo '[warn] No available data for R_A figure; skipping.' >&2\n")
        with (self.analysis / "run_HERMES_model_comparison_plot_scripts_R_A.sh").open("a") as script:
            script.write("echo 'Wrote: populated.pdf'\n"
                         "echo '[warn] Wrote empty figure (all datasets were missing or skipped): empty.pdf'\n")
        for flags in ([], ["-S"]):  # Also exercise the standalone runner without Rich.
            with self.subTest(flags=flags):
                result = subprocess.run(
                    [sys.executable, *flags, self.analysis / "run_all_plot_scripts.py",
                     "--experiment", "HERMES", "--observable", "R_A"],
                    env=dict(self.env, COLUMNS="110", NO_COLOR="1"), text=True,
                    cwd=self.root, capture_output=True, check=True,
                )
                title = next(line for line in result.stdout.splitlines() if "Workflow results" in line)
                self.assertLessEqual(abs(title.index("Workflow results") + len("Workflow results") / 2 - 55), 1)
                self.assertEqual(result.stdout.count("Warning: empty plot"), 1)
                self.assertIn("Completed", result.stdout)

    def test_independent_hermes_workflows(self):
        result = self.execute("run_all_plot_scripts.sh", "--dry-run", "--hermes-ed-analysis",
                              "HERMES_2011", "--hermes-ed-dataset", "trial", "--hermes-config", "ra.json")
        self.assertIn("profile_comparison_plot_scripts_e_d.sh --analysis HERMES_2011 --dataset trial", result.stdout)
        self.assertIn("profile_comparison_plot_scripts_R_A.sh --config ra.json", result.stdout)
        self.assertEqual(result.stdout.count("HERMES_2011"), 1)

    def test_hermes_wrapper_routes_each_input_to_one_workflow(self):
        result = self.execute("run_HERMES_plot_scripts.sh", "--dry-run",
                              "--analysis", "HERMES_2012", "--dataset", "run2",
                              "--ed-input-dir", "profile data", "--ed-output-dir", "profile figures",
                              "--model-ed-analysis", "legacy", "--model-config", "model.json",
                              "--config", "profile.json")
        commands = [shlex.split(line) for line in result.stdout.splitlines() if line.startswith("bash ")]
        self.assertEqual(len(commands), 4)
        self.assertTrue(all(Path(cmd[1]).name.startswith("run_HERMES_") for cmd in commands))
        self.assertEqual(commands[0][2:], ["--analysis", "legacy"])
        self.assertEqual(commands[1][2:], ["--config", "model.json"])
        self.assertEqual(commands[2][2:], ["--analysis", "HERMES_2012", "--dataset", "run2",
                                           "--input-dir", "profile data", "--output-dir", "profile figures"])
        self.assertEqual(commands[3][2:], ["--config", "profile.json"])

    def test_selected_hermes_wrapper_executes_only_requested_profile(self):
        for path in self.analysis.glob("run_HERMES_*_plot_scripts_*.sh"):
            path.write_text("exit 17\n")
        profile = self.analysis / "run_HERMES_cross_section_profile_comparison_plot_scripts_e_d.sh"
        profile.write_text("printf '%s\\n' \"$@\" > args.txt\n")
        self.execute("run_HERMES_plot_scripts.sh", "--comparison", "profile", "--observable", "e_d",
                     "--dataset", "run2", "--output-dir", "2012 figures", "--no-exp")
        self.assertEqual((self.root / "args.txt").read_text().splitlines(),
                         ["--analysis", "HERMES_2012", "--dataset", "run2",
                          "--output-dir", "2012 figures", "--no-exp"])

    def test_invalid_selection_fails_before_dispatch(self):
        for options in (["--experiment", "CLAS", "--observable", "e_d"],
                        ["--experiment", "HERMES", "--analysis", "auto", "--dataset", "trial"],
                        ["--hermes-ed-analysis", "HERMES_2012", "--hermes-ed-dataset", "../invalid"]):
            with self.subTest(options=options):
                result = subprocess.run([sys.executable, self.analysis / "run_all_plot_scripts.py",
                                         "--dry-run", *options], cwd=self.root, env=self.env,
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertNotIn("bash ", result.stdout)

    def test_clas_wrapper_retains_shared_figure_options(self):
        result = self.execute("run_CLAS_plot_scripts.sh", "--dry-run", "--config", "custom.json",
                              "--no-exp", "--title", "Title with spaces")
        commands = [shlex.split(line) for line in result.stdout.splitlines() if line.startswith("bash ")]
        self.assertEqual(len(commands), 2)
        for command in commands:
            self.assertEqual(command[2:], ["--config", "custom.json", "--no-exp", "--title", "Title with spaces"])

    def test_all_runner_continues_after_failure_and_summarizes_exit_codes(self):
        launcher = self.analysis / "run_all_plot_scripts.py"
        command = [sys.executable, str(launcher), "--times-output-dir", "plots [local]"]
        preview = subprocess.run(command + ["--dry-run"], cwd=self.root, env=self.env,
                                 text=True, capture_output=True, check=True)
        commands = [shlex.split(line) for line in preview.stdout.splitlines() if line.startswith("bash ")]
        self.assertEqual(commands[-1][-2:], ["--output-dir", "plots [local]"])
        for step, (_, script, *_) in enumerate(commands, 1):
            Path(script).write_text(f"echo 'launched {step}'\nexit {17 if step == 2 else 0}\n")
        result = subprocess.run(command, cwd=self.root, env=self.env, text=True, capture_output=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("launched 9", result.stdout)
        self.assertIn("HERMES / model comparison / R_A", result.stderr)
        self.assertIn("Failed (exit 17)", result.stderr)
        self.assertIn("8 completed, 1 failed", result.stderr)

    def test_all_runner_colors_live_plot_messages(self):
        for path in self.analysis.glob("*.sh"):
            if path.name != "run_all_plot_scripts.sh":
                path.write_text("exit 0\n")
        launcher = self.analysis / "run_HERMES_model_comparison_plot_scripts_e_d.sh"
        launcher.write_text(
            "echo '[info] Expected file a.yoda found in M_A/d'\n"
            "echo '[info] Expected file a.yoda found in M_A/d'\n"
            "echo 'Wrote: plots/[Cu].pdf'\n"
            "echo 'Wrote plots/times.png'\n"
            "echo '[warn] Missing table'\n"
            "echo '[warn] Empty input' >&2\n"
            "echo 'plot.py:7: UserWarning: empty bin' >&2\n"
            "echo '  draw()' >&2\n"
            "echo 'Traceback (most recent call last):' >&2\n"
            "echo 'ValueError: invalid data' >&2\n"
            "echo '[warn] plot.py failed; continuing.' >&2\n"
            "exit 1\n"
        )
        env = dict(self.env, FORCE_COLOR="1", TERM="xterm")
        env.pop("NO_COLOR", None)
        result = subprocess.run([sys.executable, self.analysis / "run_all_plot_scripts.py"],
                                cwd=self.root, env=env, text=True, capture_output=True)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.count("\x1b[34m[info] Expected file a.yoda found in M_A/d\x1b[0m"), 1)
        for message in ("Wrote: plots/[Cu].pdf", "Wrote plots/times.png"):
            self.assertIn(f"\x1b[32m{message}\x1b[0m", result.stdout)
        self.assertIn("\x1b[33m[warn] Missing table\x1b[0m", result.stdout)
        for message in ("[warn] Empty input", "plot.py:7: UserWarning: empty bin", "  draw()"):
            self.assertIn(f"\x1b[33m{message}\x1b[0m", result.stderr)
        for message in ("Traceback (most recent call last):", "ValueError: invalid data",
                        "[warn] plot.py failed; continuing."):
            self.assertIn(f"\x1b[31m{message}\x1b[0m", result.stderr)


if __name__ == "__main__":
    unittest.main()
