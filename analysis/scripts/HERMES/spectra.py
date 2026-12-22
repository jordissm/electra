"""Match HERMES e+d panels to actual analyzer axes and z slices."""

import math
from pathlib import Path

from HERMES.paths import plot_dir
from plot_inputs import MissingDataError, warn_skip
from profile_styles import PROFILE_STYLES
from yoda_inputs import multiplicity, read_file, select_analysis, xy

DEFAULT_ED_ANALYSIS = "HERMES_2012"

# In sliced spectra, color identifies the z_h bin and line style identifies the profile.
FORMATION = {
    "000004": ("Mean", PROFILE_STYLES["000004"][2]),
    "000005": ("Early formation", PROFILE_STYLES["000005"][2]),
    "000000": ("Late formation", PROFILE_STYLES["000000"][2]),
}
AXES = {"dndz": "zh", "dndptdz": "pT", "dndQ2dz": "Q2", "dndxbdz": "xB"}


def matching_histograms(path, analysis, axis):
    histograms, _ = read_file(path)
    for name, hist in histograms.items():
        if not name.startswith(f"/{analysis}/") or "/multiplicity_" not in name:
            continue
        meta = hist["annotations"]
        dimensions = 1 if axis == "zh" else 2
        if meta.get("Axis") != axis or meta.get("Dimensions") != str(dimensions):
            continue
        if dimensions == 2 and not meta.get("Slice1", "").startswith("zh "):
            continue
        yield name, meta


def configure(parser, observable, legacy_base, comparison):
    parser.add_argument("--ylim", nargs=2, type=float, metavar=("YMIN", "YMAX"))
    parser.add_argument("--ratio-ylim", nargs=2, type=float, default=(-0.25, 2.25),
                        metavar=("YMIN", "YMAX"), help="Y-axis limits for the simulation/data ratio panels.")
    parser.add_argument("--analysis", default=DEFAULT_ED_ANALYSIS,
                        help="YAML name (default: %(default)s), legacy, or auto from input metadata")
    args = parser.parse_args()
    files = (args.profile_files if hasattr(args, "profile_files") else
             args.ehijing_decays + args.smash_decays_only + args.smash_decays_collisions)
    args.analysis = select_analysis(files, args.analysis)
    args.axis = AXES[observable]
    if args.ylim is None:
        if args.axis == "zh":
            args.ylim = (2e-4, 2e1)
        elif (args.analysis != "HERMES_2012" and comparison == "model_comparison"
              and args.axis in ("Q2", "xB")):
            args.ylim = (2e-3, 3e3)
        else:
            args.ylim = (2e-4, 2e3)
    if not args.no_exp and not Path(args.hepdata_dir).is_dir():
        warn_skip(f"Missing HERMES data directory {args.hepdata_dir}")
        args.no_exp = True
    if args.analysis == "legacy":
        args.hist_base = args.hist_base or legacy_base
    else:
        if args.raw:
            parser.error("--raw cannot be used for per-DIS YAML multiplicities")
        if args.analysis == "HERMES_2012":
            args.title = ""
        elif not args.title:
            args.title = args.analysis.replace("_", " ")
            if not args.no_exp:
                args.title += "   (simulation interpolated for ratios)"
        if (args.analysis == "HERMES_2012" and args.axis in ("Q2", "xB")
                and args.ylabel == parser.get_default("ylabel")):
            variable = "Q^2" if args.axis == "Q2" else "x_B"
            args.ylabel = rf"$\frac{{1}}{{N_{{\mathrm{{DIS}}}}({variable})}}\frac{{dN_h}}{{dz_h}}$"
        else:
            args.ylabel = args.ylabel.replace(r"N_{\mathrm{ev}}", r"N_{\mathrm{DIS}}")
    if args.output_dir is None:
        args.output_dir = plot_dir(args.analysis, comparison, "M_d")
    return args


def spectrum(path, args, species, hist_path, zh=None):
    histograms, _ = read_file(path)
    if args.analysis == "legacy":
        hist = histograms.get(hist_path)
        if not hist or not hist["bins"]:
            raise MissingDataError(f"{path}: missing {hist_path}")
        return xy(hist["bins"])

    matches = []
    for name, meta in matching_histograms(path, args.analysis, args.axis):
        if not name.endswith(f"/multiplicity_{species}") or (args.hist_base and name != hist_path):
            continue
        if zh is not None:
            _, lo, hi = meta["Slice1"].split()
            if not (math.isclose(float(lo), zh[0]) and math.isclose(float(hi), zh[1])):
                continue
        density = set(meta.get("DensityAxes", "").split())
        if args.analysis == "HERMES_2012" and args.axis in ("Q2", "xB"):
            if meta.get("DISDenominator") == "total_accepted" or density != {"zh"}:
                raise ValueError(f"{path}: {name} requires per_dis within each {args.axis} bin "
                                 "and density only in zh. Rerun with the updated HERMES 2012 YAML.")
        elif density != {args.axis, "zh"}:
            raise ValueError(f"{path}: incompatible density axes at {name}")
        if (meta.get("TargetZ"), meta.get("TargetA")) != ("1", "2"):
            raise ValueError(f"{path}: expected deuterium at {name}")
        if meta.get("Frame") != "TRF" or not math.isclose(float(meta["BeamEnergyGeV"]), 27.6):
            raise ValueError(f"{path}: expected HERMES 27.6 GeV TRF at {name}")
        matches.append(name)
    if not matches:
        raise MissingDataError(f"{path}: missing {args.analysis} {args.axis} spectrum for {species}, z={zh}")
    if len(matches) > 1:
        raise ValueError(f"{path}: ambiguous spectra {matches}, specify --hist-base")
    bins, _ = multiplicity(path, matches[0])
    if args.analysis == "HERMES_2012" and not getattr(args, "no_exp", False):
        edges = getattr(args, f"{args.axis.lower()}_bin_edges", None)
        if edges is not None and (len(bins) != len(edges) - 1 or any(
                not (math.isclose(row[0], lo) and math.isclose(row[1], hi))
                for row, lo, hi in zip(bins, edges, edges[1:]))):
            raise ValueError(f"{path}: {args.axis} bin edges differ from HEPData. "
                             "Rerun with the updated HERMES 2012 YAML.")
    return xy(bins)


def interpolate_y_and_error(xs, ys, yerrs, x):
    if len(xs) < 2 or x < xs[0] or x > xs[-1]:
        return None, None

    for i in range(len(xs) - 1):
        x0, x1 = xs[i], xs[i + 1]
        if x0 <= x <= x1:
            if x1 == x0:
                return ys[i], yerrs[i]
            t = (x - x0) / (x1 - x0)
            y = (1.0 - t) * ys[i] + t * ys[i + 1]
            yerr = math.sqrt(((1.0 - t) * yerrs[i]) ** 2 + (t * yerrs[i + 1]) ** 2)
            return y, yerr

    return None, None


def ratio_points_with_errors(sim_xs, sim_ys, sim_yerrs, data, analysis):
    """Compare 2012 bin integrals at the reported mean kinematics."""
    ratio_xs, ratios, errors = [], [], []
    for x, value, stat, syst, (lo, hi) in zip(*data):
        if analysis == "HERMES_2012":
            # Positive-point filtering can remove empty bins. Never bridge those gaps.
            point = next(((y, err) for center, y, err in zip(sim_xs, sim_ys, sim_yerrs)
                          if lo <= center < hi), None)
            if point is None:
                continue
            sim, error = point
        else:
            sim, error = interpolate_y_and_error(sim_xs, sim_ys, sim_yerrs, x)
        if sim is None or sim <= 0 or value <= 0:
            continue
        ratio = sim / value
        ratio_xs.append(x)
        ratios.append(ratio)
        errors.append(ratio * math.hypot(error / sim, math.hypot(stat, syst) / value))
    return ratio_xs, ratios, errors
