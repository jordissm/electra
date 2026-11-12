"""Exercise generated batch scripts with fixture files and a recording analyzer."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class SlurmAnalysisTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="electra-slurm-analysis-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.run = self.root / "output with spaces/runs/20"
        (self.run / "ehijing/events").mkdir(parents=True)
        (self.run / "ehijing/DISKinematics.meta.jsonl").write_text("{}\n")
        self.queue = self.root / "queue"
        self.queue.mkdir()
        binary = self.root / "bin"
        binary.mkdir()
        sbatch = binary / "sbatch"
        sbatch.write_text('''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
queue = Path(os.environ["QUEUE"])
job = len(list(queue.glob("*.sh"))) + 1
(queue / f"{job}.sh").write_text(sys.stdin.read())
(queue / f"{job}.json").write_text(json.dumps(sys.argv[1:]))
print(f"{job};testcluster")
''')
        sbatch.chmod(0o755)
        self.analyzer = binary / "record analyzer"
        self.analyzer.write_text('''#!/usr/bin/env python3
import json, sys
from pathlib import Path
options = dict(zip(sys.argv[1::2], sys.argv[2::2]))
files = Path(options["--file-list"]).read_text().splitlines()
Path(options["--out"]).write_text(json.dumps({"options": options, "files": files}))
''')
        self.analyzer.chmod(0o755)
        self.yaml = self.root / "analysis with spaces.yaml"
        self.yaml.write_text("version: 1\n")
        self.env = {"PATH": f"{binary}:{os.environ['PATH']}", "QUEUE": str(self.queue),
                    "SLURM_CONFIG": str(self.root / "missing.env"), "PROJECT_ROOT": str(ROOT),
                    "OUTPUT_HOST": str(self.run.parents[1]), "ANALYZER": str(self.analyzer)}

    def submit(self, *options, yaml=True, success=True):
        args = ["bash", str(ROOT / "slurm-scripts/analysis_submit.sh"), "20"]
        if yaml:
            args.append(f"ANALYSIS_INPUT={self.yaml}")
        result = subprocess.run(args + list(options), env=self.env, capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return result

    def execute(self, job, success=True):
        result = subprocess.run(["bash", str(self.queue / f"{job}.sh")], env=self.env,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return result

    def event(self, shard, event, profile=None):
        path = self.run / ("smash" if profile else "ehijing") / "events" / shard
        path = (path / event / profile / "particle_lists.oscar" if profile else path / f"{event}.oscar")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("fixture\n")
        return str(path)

    def test_yaml_is_required_before_submission(self):
        self.assertIn("ANALYSIS_INPUT is required", self.submit(yaml=False, success=False).stderr)
        self.assertFalse(list(self.queue.iterdir()))
        self.yaml.unlink()
        self.assertIn("not found", self.submit(success=False).stderr)
        self.assertFalse(list(self.queue.iterdir()))

    def test_ehijing_indexes_and_passes_only_yaml_options(self):
        event = self.event("events_00000000-00004999", "event_00000000")
        self.submit("PT_NBINS=99", "FRAME=BREIT")
        self.assertEqual(len(list(self.queue.glob("*.sh"))), 2)
        self.execute(1)
        self.execute(2)
        output = json.loads((self.run / "ehijing/analysis/multiplicities.yoda").read_text())
        self.assertEqual(output["files"], [event])
        self.assertEqual(set(output["options"]), {"--meta", "--file-list", "--out", "--analysis"})
        self.assertEqual(output["options"]["--analysis"], str(self.yaml))
        self.assertIn("--dependency=afterok:1", json.loads((self.queue / "2.json").read_text()))

    def test_smash_profiles_are_isolated_across_shards(self):
        expected = {
            "profile_p_000000": [self.event("events_00000000-00004999", "event_00000000", "profile_p_000000"),
                                 self.event("events_00005000-00009999", "event_00005000", "profile_p_000000")],
            "profile_p_000001": [self.event("events_00005000-00009999", "event_00005000", "profile_p_000001")],
        }
        # An OSCAR file outside any profile must never enter either sample.
        (self.run / "smash/events/unrelated.oscar").write_text("ignore\n")
        self.submit("SUBRUN_LABEL=smash")
        self.assertEqual(len(list(self.queue.glob("*.sh"))), 3)
        self.execute(1)
        for job, (profile, files) in enumerate(expected.items(), 2):
            self.execute(job)
            directory = self.run / "smash/analysis" / profile
            self.assertEqual((directory / "event_manifest.txt").read_text().splitlines(), sorted(files))
            output = json.loads((directory / "multiplicities.yoda").read_text())
            self.assertEqual(output["files"], sorted(files))
            self.assertIn("--dependency=afterok:1", json.loads((self.queue / f"{job}.json").read_text()))
        self.assertFalse((self.run / "smash/analysis/event_manifest.txt").exists())
        self.assertFalse((self.run / "smash/analysis/multiplicities.yoda").exists())

    def test_smash_custom_paths_and_reuse(self):
        profile = "profile_p_000000"
        event = self.event("events_00000000-00004999", "event_00000000", profile)
        manifest = self.root / f"custom/{profile}.txt"
        manifest.parent.mkdir()
        manifest.write_text(event + "\n")
        self.submit("SUBRUN_LABEL=smash", "--skip-indexing",
                    f"FILE_LIST={self.root}/custom/{{profile}}.txt", f"OUT={self.root}/results/{{profile}}.yoda",
                    f"LOG_DIR={self.root}/logs/{{profile}}")
        self.assertEqual(len(list(self.queue.glob("*.sh"))), 1)
        self.assertFalse(any("dependency" in arg for arg in json.loads((self.queue / "1.json").read_text())))
        self.execute(1)
        self.assertEqual(json.loads((self.root / f"results/{profile}.yoda").read_text())["files"], [event])

    def test_smash_rejects_shared_overrides_and_missing_manifests(self):
        self.event("shard", "event_00000000", "profile_p_000000")
        for option in ("FILE_LIST", "OUT", "LOG_DIR"):
            with self.subTest(option=option):
                self.assertIn("must contain {profile}", self.submit("SUBRUN_LABEL=smash",
                              f"{option}={self.root}/shared", success=False).stderr)
        self.submit("SUBRUN_LABEL=smash", "--skip-indexing", success=False)
        self.assertFalse(list(self.queue.iterdir()))

    def test_reused_smash_manifest_cannot_mix_profiles(self):
        first = self.event("shard", "event_00000000", "profile_p_000000")
        second = self.event("shard", "event_00000000", "profile_p_000001")
        for profile, files in (("profile_p_000000", [first, second]), ("profile_p_000001", [second])):
            directory = self.run / "smash/analysis" / profile
            directory.mkdir(parents=True)
            (directory / "event_manifest.txt").write_text("\n".join(files) + "\n")
        self.submit("SUBRUN_LABEL=smash", "--skip-indexing")
        self.assertIn("outside profile_p_000000", self.execute(1, success=False).stderr)
        self.assertFalse((self.run / "smash/analysis/profile_p_000000/multiplicities.yoda").exists())
        self.execute(2)

    def test_smash_fails_without_profiles_or_matching_files(self):
        (self.run / "smash/events").mkdir(parents=True)
        self.assertIn("no SMASH profile", self.submit("SUBRUN_LABEL=smash", success=False).stderr)
        self.assertFalse(list(self.queue.iterdir()))
        (self.run / "smash/events/shard/event_00000000/profile_p_000000").mkdir(parents=True)
        self.submit("SUBRUN_LABEL=smash")
        self.assertIn("no OSCAR files", self.execute(1, success=False).stderr)


if __name__ == "__main__":
    unittest.main()
