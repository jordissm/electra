"""Form bin-aligned ratios from YAML multiplicities or historical Fig. 2 event counts."""

import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from plot_inputs import MissingDataError
from yoda_inputs import multiplicity, read_file


SELECTION = "HERMES_2007_FIG2_V1"


def spectrum(filename, axis, species, analysis="HERMES_2007"):
    histograms, source = read_file(filename)
    base = f"/{analysis}/{axis}"
    if source and not any(name.startswith(f"/{analysis}/") for name in histograms):
        names = sorted({name.split("/")[1] for name in histograms})
        raise MissingDataError(f"{filename}: expected {analysis} for ratios, found {names}")
    if source or analysis != "HERMES_2007":
        name = f"{base}/multiplicity_{species}"
        bins, metadata = multiplicity(filename, name)
        annotations = histograms[name]["annotations"]
        if annotations["Axis"] != axis or annotations["Frame"] != "TRF":
            raise ValueError(f"{filename}: expected HERMES {axis} in TRF")
        return [(lo, hi, y, math.sqrt(v)) for lo, hi, y, v, *_ in bins], metadata

    # Only the historical Fig. 2 output uses this unweighted counts estimator.
    try:
        counts = histograms[f"{base}/counts_{species}"]
        dis = histograms[f"{base}/DIS"]
    except KeyError as exc:
        raise MissingDataError(f"{filename}: missing {exc.args[0]}; rerun analyze_oscar_output.cpp") from exc
    keys = ("Selection", "Acceptance", "BeamEnergyGeV", "BeamDirection")
    metadata = {key: counts["annotations"].get(key) for key in keys}
    dmeta = {key: dis["annotations"].get(key) for key in keys}
    if metadata.get("Selection") != SELECTION or any(v is None for v in metadata.values()) or dmeta != metadata:
        raise ValueError(f"{filename}: missing or inconsistent HERMES selection metadata")
    if len(counts["bins"]) != len(dis["bins"]):
        raise ValueError(f"{filename}: hadron and DIS bin counts differ")
    result = []
    for hadron, denominator in zip(counts["bins"], dis["bins"]):
        lo, hi, total, squared = hadron[:4]
        if (lo, hi) != denominator[:2]:
            raise ValueError(f"{filename}: hadron and DIS bin edges differ")
        n = denominator[2]
        if n <= 0:
            result.append((lo, hi, math.nan, math.nan))
            continue
        width = hi - lo if axis == "zh" else 1.0
        mean = total / n
        # The numerator's second moment is accumulated once per event/bin.
        variance = max(0.0, squared - total * mean) / (n * (n - 1)) if n > 1 else math.nan
        result.append((lo, hi, mean / width, math.sqrt(variance) / width))
    return result, metadata


def load_ratio(nucleus_file, deuterium_file, axis, species, analysis="HERMES_2007"):
    return ratio_from_spectra(spectrum(nucleus_file, axis, species, analysis),
                              spectrum(deuterium_file, axis, species, analysis))


def ratio_from_spectra(nuclear_spectrum, deuterium_spectrum):
    """Divide matched HERMES spectra, propagating event-level standard errors."""
    nucleus, nmeta = nuclear_spectrum
    deuterium, dmeta = deuterium_spectrum
    if nmeta != dmeta:
        raise ValueError("Nucleus and deuterium HERMES selection/beam/acceptance metadata differ")
    if len(nucleus) != len(deuterium):
        raise ValueError("Nucleus and deuterium have different histogram bin counts")
    xs, ratios, errors = [], [], []
    for num, den in zip(nucleus, deuterium):
        lo, hi, a, ae = num
        dlo, dhi, d, de = den
        if (lo, hi) != (dlo, dhi):
            raise ValueError("Nucleus and deuterium have different bin edges; interpolation is disabled")
        if not math.isfinite(a) or not math.isfinite(d) or d <= 0:
            continue
        xs.append((lo + hi) / 2)
        ratios.append(a / d)  # Preserve a physical zero numerator.
        errors.append(math.hypot(ae / d, a * de / d**2))
    return xs, ratios, errors


def ratio_base(config, override=None):
    analysis = config.get("analysis")
    default = f"/{analysis or 'HERMES_2007'}/zh/multiplicity"
    base = override or config.get("histogram_base", default)
    if analysis and not override and base != default:
        raise ValueError("HERMES histogram_base must match the configured analysis")
    return base
