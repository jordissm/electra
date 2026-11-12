"""Run labels are created at reservation time without generating any events."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class RunMarkerTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="electra-run-marker-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        binary = self.root / "bin"
        binary.mkdir()
        sbatch = binary / "sbatch"
        sbatch.write_text('#!/bin/sh\ncat > /dev/null\nprintf "12345\\n"\n')
        sbatch.chmod(0o755)
        self.env = {"PATH": f"{binary}:{os.environ['PATH']}", "USER": "testuser",
                    "PROJECT_ROOT": str(ROOT), "EXPERIMENT": "clas",
                    "SLURM_CONFIG": str(self.root / "missing.env"), "OUTPUT_HOST": str(self.root / "output")}
        self.runs = self.root / "output/runs"

    def submit(self, *options, success=True):
        result = subprocess.run(["bash", str(ROOT / "slurm-scripts/ehijing_submit.sh"), *options],
                                env=self.env, capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return result

    def test_marker_names_for_event_counts_targets_and_probes(self):
        cases = [(["NEVENTS=1000000"], "e_d-1M_events-K_4-clas"),
                 (["NEVENTS=2000", "NUCLEUS=C12", "K=2.50"], "e_C12-2k_events-K_2.5-clas"),
                 (["NEVENTS=17", "EXPERIMENT=emc_Ebeam-100"], "mu_d-17_events-K_4-emc_Ebeam-100")]
        for run_id, (options, name) in enumerate(cases):
            with self.subTest(name=name):
                self.submit(*options)
                markers = [path for path in (self.runs / str(run_id)).iterdir() if path.is_file()]
                self.assertEqual([path.name for path in markers], [name])
                self.assertEqual(markers[0].stat().st_size, 0)

    def test_explicit_run_id_and_reuse_preserve_original_marker(self):
        self.submit("RUN_ID=20", "NEVENTS=1000000")
        marker = self.runs / "20/e_d-1M_events-K_4-clas"
        initial_stat = marker.stat()
        self.submit("RUN_ID=20", "NEVENTS=2", "OVERWRITE_RUN=true")
        self.assertEqual(marker.stat().st_mtime_ns, initial_stat.st_mtime_ns)
        self.assertEqual([p.name for p in marker.parent.iterdir() if p.is_file()], [marker.name])
        self.submit("RUN_ID=20", success=False)

    def test_custom_beam_setting_uses_final_assignment(self):
        settings = self.root / "custom.setting"
        settings.write_text("Beams:idB = 11\nBeams:idB = -11 # final override\n")
        self.submit(f"CONFIG_PATH={settings}")
        self.assertTrue((self.runs / "0/e+_d-1_events-K_4-clas").is_file())

    def test_invalid_inputs_do_not_reserve_run_directories(self):
        for option in ("NEVENTS=0", "CHUNK_SIZE=bad", "K=bad"):
            with self.subTest(option=option):
                self.submit(option, success=False)
                self.assertFalse(self.runs.exists())


if __name__ == "__main__":
    unittest.main()
