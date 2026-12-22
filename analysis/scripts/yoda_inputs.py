"""ELECTRA YODA histograms and normalized YAML-mode multiplicities."""

from functools import lru_cache
import math
import re
from pathlib import Path

from plot_inputs import MissingDataError, report_found


@lru_cache(maxsize=64)
def read_histograms(filename, mtime_ns):
    histograms, provenance = {}, []
    current = None
    table = False
    with open(filename) as stream:
        for line in stream:
            if line.startswith("# YAML | "):
                provenance.append(line.removeprefix("# YAML | "))
            if line.startswith("BEGIN YODA_HISTO1D_V2 "):
                current = {"bins": [], "annotations": {}}
                name = line.split()[2]
                if name in histograms:
                    raise ValueError(f"{filename}: duplicate histogram {name}")
                histograms[name] = current
                table = False
            elif line.startswith("END YODA_HISTO1D_V2"):
                current = None
            elif current is not None:
                if line.startswith("# xlow"):
                    table = True
                elif table and line.strip() and not line.startswith("#"):
                    current["bins"].append(tuple(map(float, line.split())))
                elif not table and ":" in line:
                    key, value = line.split(":", 1)
                    current["annotations"][key] = value.strip()
    report_found(filename)
    return histograms, "".join(provenance)


def read_file(filename):
    path = Path(filename).resolve()
    return read_histograms(str(path), path.stat().st_mtime_ns)


def select_analysis(files, requested="auto"):
    """Choose a single embedded YAML analysis or the legacy generic spectra."""
    found = set()
    definitions = set()
    for path in files:
        if not Path(path).is_file() or not Path(path).stat().st_size:
            continue
        histograms, source = read_file(path)
        names = {h["annotations"]["Analysis"] for h in histograms.values()
                 if "Analysis" in h["annotations"]}
        if names:
            found.update(names)
            definitions.add(source)
        elif any(name.startswith("/ELECTRA_MC_") for name in histograms):
            found.add("legacy")
    if requested != "auto":
        found.add(requested)
    if len(found) > 1:
        raise ValueError(f"Incompatible analyses: {sorted(found)}. Select one dataset at a time.")
    if len(definitions) > 1:
        raise ValueError("Inconsistent embedded YAML definitions for the same analysis")
    analysis = found.pop() if found else "legacy"
    if not re.fullmatch("[A-Za-z0-9_-]+", analysis):
        raise ValueError(f"Invalid analysis name {analysis!r}")
    return analysis


def multiplicity(filename, name):
    """Return normalized values and event-level variances exactly as written."""
    histograms, source = read_file(filename)
    hist = histograms.get(name)
    if not hist or not hist["bins"]:
        raise MissingDataError(f"{filename}: missing {name}")
    _, analysis, observable, *slices, quantity = name.split("/")
    meta = hist["annotations"]
    required = {"Analysis": analysis, "Selection": f"YAML_V1_{observable}",
                "Dimensions": str(1 + len(slices)), "Normalization": "per_DIS",
                "Uncertainty": "EventRatioStandardError"}
    keys = ("Frame", "Weighting", "BeamEnergyGeV", "BeamMassGeV", "BeamDirection",
            "Axis", "DensityAxes", *(f"Slice{i+1}" for i in range(len(slices))))
    if (not quantity.startswith("multiplicity_") or not source or
            any(meta.get(k) != v for k, v in required.items()) or any(k not in meta for k in keys)):
        raise ValueError(f"{filename}: expected normalized YAML multiplicity with metadata at {name}")
    for lo, hi, value, variance, *_ in hist["bins"]:
        if not lo < hi or variance < 0 or value < 0:
            raise ValueError(f"{filename}: invalid bin or negative multiplicity/variance at {name}")
    return hist["bins"], (source, *(meta[k] for k in keys))


def xy(bins):
    xs, ys, errors = [], [], []
    for lo, hi, value, variance, *_ in bins:
        xs.append((lo + hi) / 2)
        ys.append(value)
        errors.append(math.sqrt(variance))
    return xs, ys, errors
