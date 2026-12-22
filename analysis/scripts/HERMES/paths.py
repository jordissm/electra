"""Default locations for HERMES multiplicities and figures."""

from pathlib import Path
import re

OUTPUT = Path(__file__).resolve().parents[2] / "output"
COMPARISONS = {"model": "model_comparison", "cross-section-profile": "cross_section_profile_comparison"}


def multiplicity_dir(analysis, comparison):
    return OUTPUT / "data/HERMES" / analysis / comparison / "M_A"


def plot_dir(analysis, comparison, observable):
    if not re.fullmatch("[A-Za-z0-9_-]+", analysis):
        raise ValueError(f"Invalid analysis name {analysis!r}")
    return OUTPUT / "plots/HERMES" / analysis / comparison / observable
