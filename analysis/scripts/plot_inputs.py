"""Skip unavailable plot inputs while retaining validation of existing data."""

import os
from pathlib import Path
import sys


class MissingDataError(ValueError):
    """A requested histogram or sample has not been supplied."""


_warnings = set()
EMPTY_FIGURE = "[warn] Wrote empty figure"


def report_found(filename):
    if not os.environ.get("ELECTRA_PLOT_INFO"):
        return
    path = Path(filename).resolve()
    if path.stat().st_size:
        print(f"[info] Expected file {path.name} found in {path.parent}")


def report_saved(path, *, empty=False, missing_simulation=False):
    if empty:
        print(f"{EMPTY_FIGURE} (all datasets were missing or skipped): {path}")
    elif missing_simulation:
        print(f"[warn] Wrote measurements only (all simulation datasets were missing or skipped): {path}")
    else:
        print(f"Wrote: {path}")


def warn_skip(message):
    if message not in _warnings:
        print(f"[warn] {message}; skipping.", file=sys.stderr)
        _warnings.add(message)


def optional_data(loader, *args, **kwargs):
    try:
        return loader(*args, **kwargs)
    except (FileNotFoundError, MissingDataError) as error:
        warn_skip(str(error))
        return None


def available_file(filename):
    path = Path(filename).resolve()
    if not path.is_file() or path.stat().st_size == 0:
        warn_skip(f"Missing or empty input: {path}")
        return False
    report_found(path)
    return True
