"""Read single-energy EMC YAML multiplicities without combining beam samples."""

import math
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from plot_inputs import MissingDataError
from yoda_inputs import multiplicity, read_file


def spectrum(filename, analysis=None):
    histograms, _ = read_file(filename)
    if analysis:
        name = f"/{analysis}/zh/multiplicity_charged"
    else:
        names = [n for n in histograms if re.fullmatch(r"/EMC_(100|120|200|280)/zh/multiplicity_charged", n)]
        if not names:
            raise MissingDataError(f"{filename}: missing EMC charged-hadron multiplicity histogram")
        if len(names) != 1:
            raise ValueError(f"{filename}: specify one EMC analysis")
        name = names[0]
    bins, metadata = multiplicity(filename, name)
    annotations = histograms[name]["annotations"]
    if annotations["Frame"] != "TRF" or annotations["Axis"] != "zh":
        raise ValueError(f"{filename}: expected EMC charged-hadron zh in TRF")
    beam = float(annotations["BeamEnergyGeV"])
    standard = re.fullmatch(r"EMC_(100|120|200|280)", annotations["Analysis"])
    if (beam not in (100, 120, 200, 280) or (standard and beam != int(standard[1])) or
            not math.isclose(float(annotations["BeamMassGeV"]), .1056583755, rel_tol=0, abs_tol=1e-8)):
        raise ValueError(f"{filename}: expected matching EMC muon beam")
    return int(beam), bins, metadata


def load_ratio(nucleus_file, deuterium_file, analysis=None):
    beam, nucleus, nmeta = spectrum(nucleus_file, analysis)
    dbeam, deuterium, dmeta = spectrum(deuterium_file, analysis)
    if beam != dbeam or nmeta != dmeta:
        raise ValueError("EMC nucleus/deuterium beam energies or analysis definitions differ; combining energies is disabled")
    if [b[:2] for b in nucleus] != [b[:2] for b in deuterium]:
        raise ValueError("EMC nucleus/deuterium z bin edges differ; interpolation is disabled")
    xs, ratios, errors = [], [], []
    for num, den in zip(nucleus, deuterium):
        lo, hi, a, va = num[:4]
        _, _, d, vd = den[:4]
        if not math.isfinite(a) or not math.isfinite(d) or d <= 0:
            continue
        if a < 0 or va < 0 or vd < 0:
            raise ValueError("Negative EMC multiplicity or variance")
        xs.append((lo + hi) / 2)
        ratios.append(a / d)
        errors.append(math.hypot(math.sqrt(va) / d, a * math.sqrt(vd) / d**2))
    return beam, xs, ratios, errors
