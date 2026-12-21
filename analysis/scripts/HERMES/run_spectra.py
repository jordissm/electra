#!/usr/bin/env python3
"""Run the HERMES e+d comparison for one analysis and dataset."""

import argparse
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from HERMES.spectra import AXES, DEFAULT_ED_ANALYSIS, FORMATION, matching_histograms
from plot_inputs import available_file, warn_skip
from yoda_inputs import select_analysis

MODELS = {
    "ehijing-decays": "ehijing-decays",
    "smash-decays-only": "ehijing-smash-decays-only",
    "smash-decays-collisions": "ehijing-smash-decays-collisions",
}


def identifier(value):
    if not re.fullmatch("[A-Za-z0-9_-]+", value):
        raise argparse.ArgumentTypeError("Use letters, digits, underscores and hyphens")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("comparison", choices=["cross_section_profile_comparison", "model_comparison"])
    parser.add_argument("--analysis", type=identifier, default=DEFAULT_ED_ANALYSIS,
                        help="YAML name (default: %(default)s), legacy, or auto")
    parser.add_argument("--dataset", type=identifier, default="default")
    parser.add_argument("--input-dir", type=Path, help="Directory containing deuterium YODA files")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--no-exp", action="store_true")
    args = parser.parse_args()
    root = HERE.parents[1] / "output"
    data = root / "data/HERMES" / args.comparison
    plots = root / "plots/HERMES" / args.comparison
    directory = args.input_dir
    if directory is None:
        if args.analysis == "auto":
            if args.dataset != "default":
                parser.error("Use --analysis NAME with --dataset, or provide --input-dir")
            directory = data / "R_A/d"
        else:
            directory = data / "e_d" / args.analysis / args.dataset
            if not directory.exists() and args.dataset == "default":
                directory = data / "R_A/d"
    if args.comparison == "model_comparison":
        files = [directory / f"{stem}.yoda" for stem in MODELS.values()]
        inputs = [arg for key, path in zip(MODELS, files) for arg in (f"--{key}", str(path))]
        samples = [path for path in files if available_file(path)]
    else:
        files = [p for p in sorted(directory.glob("profile_*.yoda")) if available_file(p)]
        inputs = ["--profile-files", *map(str, files)]
        samples = [p for p in files if p.stem.removeprefix("profile_") in FORMATION]
    if not samples:
        warn_skip(f"No matching simulation inputs in {directory}")
    analysis = select_analysis(files, args.analysis)
    if not samples and (args.dataset != "default" or args.input_dir):
        return 0
    # Older 2012 files also imposed a 2 GeV momentum threshold on every spectrum.
    # Avoid refreshing only the pT figure from that incompatible generation.
    if analysis == "HERMES_2012" and any(
            meta.get("DISDenominator") == "total_accepted"
            for path in samples for axis in ("Q2", "xB")
            for _, meta in matching_histograms(path, analysis, axis)):
        warn_skip(f"{directory} uses the old total-DIS normalization for Q2 or xB. "
                  "Reanalyze the OSCAR files with the updated hermes_2012_analysis_input.yaml")
        return 0
    output = args.output_dir or plots / "e_d" / analysis / args.dataset
    print(f"HERMES e+d / {analysis} / {args.dataset} from {directory}", flush=True)
    failures = 0
    for observable, axis in AXES.items():
        if analysis != "legacy" and samples and not any(
                any(matching_histograms(path, analysis, axis)) for path in samples):
            warn_skip(f"{analysis} has no matching {observable} histogram")
            continue
        script = HERE / args.comparison / "e_d" / f"plot_{observable}.py"
        cmd = [sys.executable, str(script), *inputs, "--analysis", analysis, "--output-dir", str(output)]
        if args.no_exp:
            cmd.append("--no-exp")
        if axis != "zh":
            cmd.extend(["--zh-scales", "100", "20", "5", "1"])
        if subprocess.run(cmd).returncode:
            print(f"[warn] {script.name} failed, continuing.", file=sys.stderr)
            failures += 1
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())
