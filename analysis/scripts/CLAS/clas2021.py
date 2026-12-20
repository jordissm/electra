"""Read CLAS YAML-mode multiplicities; retain the analyzer's event-level errors."""

import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from yoda_inputs import multiplicity, read_file

Q2_BINS = ((1.0, 1.3), (1.3, 1.8), (1.8, 4.1))
NU_BINS = ((2.2, 3.2), (3.2, 3.7), (3.7, 4.2))


def spectrum(filename, species, *, analysis="CLAS_2021", q2_bin=None, nu_bin=None):
    sliced = q2_bin is not None or nu_bin is not None
    if sliced:
        if q2_bin not in range(3) or nu_bin not in range(3):
            raise ValueError("Provide both q2_bin and nu_bin, each from 0 to 2")
        histogram_name = "zh_Q2_nu"
        base = f"/{analysis}/{histogram_name}/Q2_bin{q2_bin}/nu_bin{nu_bin}"
    else:
        histogram_name = "zh"
        base = f"/{analysis}/zh"
    name = f"{base}/multiplicity_{species}"
    bins, metadata = multiplicity(filename, name)
    histograms, _ = read_file(filename)
    annotations = histograms[name]["annotations"]
    if annotations["Axis"] != "zh":
        raise ValueError(f"{filename}: expected CLAS zh axis")
    if sliced:
        for key, variable, bounds in (("Slice1", "Q2", Q2_BINS[q2_bin]), ("Slice2", "nu", NU_BINS[nu_bin])):
            parts = annotations.get(key, "").split()
            if (len(parts) != 3 or parts[0] != variable or
                    not all(math.isclose(float(v), expected, rel_tol=0, abs_tol=1e-12)
                            for v, expected in zip(parts[1:], bounds))):
                raise ValueError(f"{filename}: {key} must match the published {variable} bin {bounds}")
    return bins, metadata


def load_ratio(nucleus_file, deuterium_file, species, *, analysis="CLAS_2021", q2_bin=None, nu_bin=None):
    nucleus, nmeta = spectrum(nucleus_file, species, analysis=analysis, q2_bin=q2_bin, nu_bin=nu_bin)
    deuterium, dmeta = spectrum(deuterium_file, species, analysis=analysis, q2_bin=q2_bin, nu_bin=nu_bin)
    if nmeta != dmeta:
        raise ValueError("Nucleus and deuterium CLAS analysis definitions or beam/frame metadata differ")
    if [b[:2] for b in nucleus] != [b[:2] for b in deuterium]:
        raise ValueError("Nucleus and deuterium CLAS bin edges differ; interpolation is disabled")
    xs, ratios, errors = [], [], []
    for num, den in zip(nucleus, deuterium):
        lo, hi, a, variance_a = num[:4]
        _, _, d, variance_d = den[:4]
        if not math.isfinite(a) or not math.isfinite(d) or d <= 0:
            continue
        if a < 0 or variance_a < 0 or variance_d < 0:
            raise ValueError("Negative CLAS multiplicity or variance")
        xs.append((lo + hi) / 2)
        ratios.append(a / d)
        errors.append(math.hypot(math.sqrt(variance_a) / d, a * math.sqrt(variance_d) / d**2))
    return xs, ratios, errors
