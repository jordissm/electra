#!/usr/bin/env python3
"""Run all or selected ELECTRA plotting workflows."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import textwrap
from typing import TextIO

try:
    from rich.align import Align
    from rich.console import Console, Group
    from rich.panel import Panel
    from rich.table import Table
    from rich.text import Text
except ModuleNotFoundError as exc:
    if exc.name != "rich":
        raise
    Console = None  # Standalone experiment launchers also work with just Matplotlib.

ANALYSIS = Path(__file__).resolve().parent
SCRIPTS = ANALYSIS / "scripts"
TIMES = Path("experiment_comparison/hadronization_comparison/times_vs_zh")

sys.path.insert(0, str(SCRIPTS))
from HERMES.spectra import DEFAULT_ED_ANALYSIS
from plot_inputs import EMPTY_FIGURE


class PlotArgumentParser(argparse.ArgumentParser):
    def error(self, message: str):
        if Console is None:
            super().error(message)
        self.print_usage(sys.stderr)
        Console(stderr=True).print(Text(f"{self.prog}: error: {message}", style="red"), soft_wrap=True)
        self.exit(2)


def path_argument(value: str) -> str:
    if not value:
        raise argparse.ArgumentTypeError("expected a non-empty path")
    return value


COMPARISONS = {
    "model": ("model_comparison", "model comparison"),
    "profile": ("cross_section_profile_comparison", "cross-section profiles"),
}
ED_OPTIONS = ("analysis", "dataset", "input-dir", "output-dir")


def identifier(value: str) -> str:
    if not re.fullmatch("[A-Za-z0-9_-]+", value):
        raise argparse.ArgumentTypeError("use letters, digits, underscores and hyphens")
    return value


def parse_args() -> argparse.Namespace:
    # Determine the scope first so experiment launchers have concise options and help.
    scope = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    scope.add_argument("--experiment", type=str.upper, choices=("HERMES", "CLAS", "EMC"),
                       help="run only this experiment, omitting the time comparison")
    scope.add_argument("--comparison", choices=COMPARISONS, help="select one comparison")
    scope.add_argument("--observable", choices=("e_d", "R_A"),
                       help="select deuterium multiplicities (e_d, M_d) or nuclear ratios (R_A)")
    selected, _ = scope.parse_known_args()
    parser = PlotArgumentParser(
        parents=[scope], description=__doc__, allow_abbrev=False,
        epilog="Relative paths resolve from the current directory. Set PYTHON to choose the plot "
               "interpreter. After a workflow failure the runner continues and exits 1.",
    )
    parser.add_argument("--dry-run", action="store_true", help="print commands without running them")
    if selected.observable == "e_d" and selected.experiment in ("CLAS", "EMC"):
        parser.error("e_d is available only for HERMES")
    if selected.experiment in (None, "HERMES"):
        group = parser.add_argument_group("HERMES")
        hermes_only = selected.experiment == "HERMES" or selected.observable == "e_d"
        no_exp = ["--hermes-no-exp"]
        if hermes_only:
            no_exp.append("--no-exp")
        group.add_argument(*no_exp, action="store_true", help="omit experimental points from HERMES plots")
        for kind in COMPARISONS:
            if selected.comparison and selected.comparison != kind:
                continue
            prefix = "--hermes-model" if kind == "model" else "--hermes"
            short = "--model-" if kind == "model" else "--"
            if selected.observable != "e_d":
                configs = [prefix + "-config"]
                destinations = [prefix + "-ra-output-dir"]
                if hermes_only:
                    configs.append(short + "config")
                    if selected.comparison == "model":
                        configs.append("--config")
                    if selected.comparison and selected.observable == "R_A":
                        destinations.append("--output-dir")
                group.add_argument(*configs, type=path_argument, metavar="FILE",
                                   help=f"HERMES {kind} R_A config for the selected analysis (2007 or 2011)")
                group.add_argument(*destinations, type=path_argument, metavar="DIR",
                                   help=f"HERMES {kind} R_A destination")
            if selected.observable != "R_A":
                for field in ED_OPTIONS:
                    options = [prefix + "-ed-" + field]
                    if hermes_only:
                        options.append(short + "ed-" + field)
                        if (kind == "profile" or selected.comparison == "model") and (
                                field != "output-dir" or (selected.comparison and selected.observable)):
                            options.append("--" + field)
                    directory = field.endswith("-dir")
                    group.add_argument(*options, type=path_argument if directory else identifier,
                                       metavar="DIR" if directory else "NAME",
                                       default=DEFAULT_ED_ANALYSIS if field == "analysis" else None,
                                       help=f"HERMES {kind} M_d (e+d) {field.replace('-', ' ')}"
                                       + (" (default: %(default)s)" if field == "analysis" else ""))
    for experiment in ("CLAS", "EMC"):
        if selected.experiment not in (None, experiment) or selected.observable == "e_d":
            continue
        group = parser.add_argument_group(experiment)
        prefix = f"--{experiment.lower()}"
        if selected.experiment:
            group.add_argument("--config", type=path_argument, metavar="FILE",
                               help="override the input config for both comparisons")
        for kind, (comparison, _) in COMPARISONS.items():
            option = "-model-config" if kind == "model" else "-config"
            group.add_argument(
                prefix + option, metavar="FILE", type=path_argument,
                default=str(SCRIPTS / experiment / comparison / "R_A/RA_vs_zh_inputs.yaml"),
                help=f"override the {experiment} {kind} config",
            )
        data_only = [prefix + "-data-only"]
        if selected.experiment:
            data_only.append("--data-only")
        group.add_argument(*data_only, action="store_true",
                           help=f"plot published {experiment} data without simulation inputs")
        if experiment == "EMC":
            data_file = ["--emc-data-file"]
            if selected.experiment:
                data_file.append("--data-file")
            group.add_argument(*data_file, metavar="FILE", type=path_argument,
                               default=str(ANALYSIS / "experimental_data/EMC/R_A/Fig4.csv"),
                               help="read EMC measurements from this CSV file")
    if not (selected.experiment or selected.comparison or selected.observable):
        times_config = SCRIPTS / TIMES / "times_vs_zh_inputs.json"
        if not times_config.is_file():
            times_config = times_config.with_suffix(".example.json")
        group = parser.add_argument_group("Hadronization times")
        group.add_argument("--times-config", metavar="FILE", type=path_argument, default=str(times_config),
                           help="override the local time config or its three-experiment example fallback")
        group.add_argument("--times-output-dir", metavar="DIR", type=path_argument,
                           default=str(ANALYSIS / "output/plots/experiment_comparison/times_vs_zh"),
                           help="override the time-comparison figure directory")

    if selected.experiment in ("CLAS", "EMC"):
        # Existing experiment launchers forward shared figure options to both plotters.
        args, extra = parser.parse_known_args()
        args.plot_args = extra
        if args.config:
            prefix = args.experiment.lower()
            setattr(args, prefix + "_config", args.config)
            setattr(args, prefix + "_model_config", args.config)
        return args
    args = parser.parse_args()
    args.plot_args = []
    for prefix in ("hermes", "hermes_model"):
        dataset = getattr(args, prefix + "_ed_dataset", None)
        if (dataset not in (None, "default") and
                getattr(args, prefix + "_ed_analysis") == "auto" and
                not getattr(args, prefix + "_ed_input_dir")):
            flag = "--" + prefix.replace("_", "-") + "-ed-"
            parser.error(f"{flag}dataset requires {flag}analysis NAME or {flag}input-dir DIR")
    return args


def workflows(args: argparse.Namespace) -> list[tuple[str, list[str]]]:
    plan = []
    for experiment in ("HERMES", "CLAS", "EMC"):
        if args.experiment and args.experiment != experiment:
            continue
        for kind, (comparison, description) in COMPARISONS.items():
            if args.comparison and args.comparison != kind:
                continue
            prefix = experiment.lower() + ("_model" if kind == "model" else "")
            launcher = f"run_{experiment}_{comparison}_plot_scripts"
            label = f"{experiment} / {description}"
            if experiment == "HERMES" and args.observable != "R_A":
                command = ["bash", str(ANALYSIS / f"{launcher}_e_d.sh")]
                for field in ED_OPTIONS:
                    value = getattr(args, f"{prefix}_ed_{field.replace('-', '_')}")
                    if value:
                        command.extend(["--" + field, value])
                if args.hermes_no_exp:
                    command.append("--no-exp")
                plan.append((f"{label} / M_d (e+d)", command))
            if args.observable == "e_d":
                continue
            command = ["bash", str(ANALYSIS / f"{launcher}_R_A.sh")]
            config = getattr(args, prefix + "_config")
            data_only = getattr(args, experiment.lower() + "_data_only", False)
            if data_only:
                command.append("--data-only")
            elif config:
                command.extend(["--config", config])
            if experiment == "HERMES":
                destination = getattr(args, prefix + "_ra_output_dir")
                if destination:
                    command.extend(["--output-dir", destination])
                if args.hermes_no_exp:
                    command.append("--no-exp")
            elif experiment == "EMC":
                command.extend(["--data-file", args.emc_data_file])
            command.extend(args.plot_args)
            title = "published R_A data" if data_only else "R_A"
            if experiment == "HERMES":
                title = "R_A (2007 and 2011)" if not config else "R_A (custom config and 2011)"
            plan.append((f"{label} / {title}", command))
    if not (args.experiment or args.comparison or args.observable):
        plan.append(("Experiment comparison / hadronization times", [
            "bash", str(ANALYSIS / "run_hadronization_comparison_times_vs_zh.sh"),
            "--config", args.times_config, "--output-dir", args.times_output_dir,
        ]))
    return plan


def print_plot_output(stream: TextIO, console: Console | None, *, diagnostic: bool) -> bool:
    # The bash launchers label individual script failures "[warn]" and keep going.
    warning_source = False
    empty = False
    seen_inputs = set()
    for line in stream:
        message = line.lstrip()
        python_warning = re.search(r":\d+: \w*Warning:", message)
        if message.startswith("[info]"):
            # Several plotters in one workflow can read the same input.
            if message in seen_inputs:
                continue
            seen_inputs.add(message)
            style = "blue"
        elif message.startswith(("Wrote:", "Wrote ")):
            style = "green"
        elif message.startswith(EMPTY_FIGURE):
            empty = True
            style = "yellow"
        elif re.match(r"\[warn\] \S+\.py failed\b", message):
            style = "red"
        elif python_warning or re.match(r"\[warn(?:ing)?\]|warning:", message, re.I):
            style = "yellow"
        elif warning_source and line.startswith("  "):
            style = "yellow"
        elif diagnostic or re.match(r"\[(?:error|fail(?:ed)?)\]|(?:error|failed):", message, re.I):
            # Tracebacks, including their unprefixed source and exception details, use stderr.
            style = "red"
        else:
            style = ""
        warning_source = bool(python_warning)
        if console:
            console.print(Text(line.rstrip("\n"), style=style), end="\n" if line.endswith("\n") else "",
                          soft_wrap=True)
        else:
            print(line, file=sys.stderr if diagnostic else sys.stdout, end="", flush=True)
    return empty


def run_workflow(command: list[str], env: dict[str, str], console: Console | None,
                 errors: Console | None) -> tuple[int, bool]:
    with subprocess.Popen(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          text=True, errors="replace") as child:
        # Drain both pipes while the plot runs, retaining stdout/stderr redirection.
        with ThreadPoolExecutor(max_workers=1) as pool:
            stderr = pool.submit(print_plot_output, child.stderr, errors, diagnostic=True)
            empty = print_plot_output(child.stdout, console, diagnostic=False)
            empty = stderr.result() or empty
        return child.wait(), empty


def print_summary(results, failures, console):
    rows = []
    for label, failure, empty in results:
        outcome = f"Failed ({failure})" if failure else "Completed"
        if empty:
            outcome = (outcome + " / " if failure else "") + "Warning: empty plot"
        style = "bold red" if failure else "bold yellow" if empty else "green"
        rows.append((label, outcome, style))
    totals = f"{len(results) - failures} completed, {failures} failed."
    title = "Workflow results"
    if console:
        table = Table(header_style="bold", box=None, padding=(0, 1))
        table.add_column("Workflow")
        table.add_column("Outcome")
        for label, outcome, style in rows:
            table.add_row(label, Text(outcome, style=style))
        color = "red" if failures else "yellow" if any(empty for _, _, empty in results) else "green"
        content = Group(table, Text(totals, style=f"bold {color}", justify="center"))
        console.print()
        console.print(Align.center(Panel.fit(content, title=title, border_style=color)))
    else:
        columns = shutil.get_terminal_size().columns
        lines = [title, *(f"{label}  {outcome}" for label, outcome, _ in rows), totals]
        width = max(1, min(columns - 4, max(map(len, lines))))
        border = "+" + "-" * (width + 2) + "+"
        output = [border]
        for line in lines:
            for part in textwrap.wrap(line, width):
                output.append("| " + (part.center(width) if line in (title, totals) else part.ljust(width)) + " |")
        output.append(border)
        print("\n" + "\n".join(line.center(columns).rstrip() for line in output),
              file=sys.stderr if failures else sys.stdout)


def main() -> int:
    args = parse_args()
    plan = workflows(args)
    env = dict(os.environ, PYTHON=os.environ.get("PYTHON") or sys.executable,
               PYTHONUNBUFFERED="1", ELECTRA_PLOT_INFO="1")
    console = Console(highlight=False) if Console else None
    errors = Console(stderr=True, highlight=False) if Console else None

    def report(message, style="", *, error=False):
        stream = errors if error else console
        if stream:
            stream.print(Text(message, style=style), soft_wrap=True)
        else:
            print(message, file=sys.stderr if error else sys.stdout, flush=True)

    results = []
    failures = 0
    report("Plotting plan (dry run)" if args.dry_run else "Plotting workflows", "bold")
    for step, (label, command) in enumerate(plan, 1):
        report(f"\n[{step}/{len(plan)}] {label}", "bold cyan")
        if args.dry_run:
            report(shlex.join(command))
            continue
        empty = False
        try:
            code, empty = run_workflow(command, env, console, errors)
            failure = f"exit {code}" if code else ""
        except OSError as exc:
            failure = str(exc)
        results.append((label, failure, empty))
        if failure:
            failures += 1
            report(f"{label} Failed ({failure})", "bold red", error=True)

    if args.dry_run:
        report(f"Dry run complete. {len(plan)} workflows planned.", "bold")
        return 0

    print_summary(results, failures, errors if failures else console)
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())
