"""Analyze multi-field experiment outputs into tables + figures.

Consumes (scripts/, one JSON record per line unless noted):
  exp_results.jsonl     main matrix (exp_run.py)
  exp_roadside.jsonl    road-side control study
  exp_ga_exact.jsonl    two-stage planner with the exact stage-one tour
  exp_baselines.jsonl   simulated annealing and the decomposed planner
  exp_budget.jsonl      budget and scale study
  exp_sens.jsonl        sensitivity variants of the cost and time models
  exp_grid.jsonl        100 m grid step
  exp_real.jsonl        real-boundary case study
  exp_tsp.json          ordering-operator study (exp_tsp_operators.py)
  exp_ordering.json     reference tours (exp_ordering.py)
  experiments/plan_audit.json   plan audit (exp_verify_plans.py)
Missing files, error records and unparsable (half-written) lines are skipped.

Every table that is not about budgets or sensitivity variants uses only the
records of the base model at the standard budget (variant "base", 40
generations); see is_base(). Records of the same job that occur in two files
are counted once.

Statistics: two-sided Mann-Whitney U tests over the seeds. Every table that
reports tests gives the raw p and the Holm-adjusted p within the family of all
tests shown in that table; asterisks refer to the adjusted value.

Produces:
  experiments/results_tables.md       markdown tables (Tables 1-18)
  experiments/results_summary.json    machine-readable aggregates
  experiments/figures/*.png           statistical figures

Run: venv39/Scripts/python.exe scripts/exp_analyze.py
"""

import argparse
import json
import math
import os
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean, median, pstdev

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "swarmown.settings")
import django

django.setup()

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

try:
    from scipy.stats import mannwhitneyu

    HAVE_SCIPY = True
except Exception:
    HAVE_SCIPY = False

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
EXP_DIR = ROOT / "experiments"
FIG_DIR = EXP_DIR / "figures"
NAN = float("nan")

N_BY_ROLE = {
    "C2close": 2,
    "C2far": 2,
    "C3line": 3,
    "C3tri": 3,
    "C3big": 3,
    "C5mixed": 5,
    "C5holes": 5,
    "C10grid": 10,
    "C5varied": 5,
    "C5size": 5,
    "C15scatter": 15,
}
# Campaigns outside the eleven of the main matrix.
EXTRA_N = {"C20scatter": 20, "C30scatter": 30, "R12real": 12}
MAIN_ROLES = sorted(N_BY_ROLE, key=lambda x: (N_BY_ROLE[x], x))
ABLATIONS = ["fixed_order", "fixed_direction", "fixed_start", "fixed_drones"]
GRAN_ABLATIONS = ["single_direction", "single_start", "single_drones"]
GRAN_ROLES = ["C5size", "C5holes", "C10grid"]
ABL_ROLES = ["C3line", "C5mixed", "C5holes", "C10grid", "C5varied", "C5size", "C3big", "C15scatter"]
# Road-side control study (exp_roadside.jsonl): *R variants of three campaigns
# with the service road on the north side of every second field.
ROADSIDE_ROLES = ["C5mixedR", "C5sizeR", "C10gridR"]
ROADSIDE_ABLATIONS = ["fixed_start", "fixed_direction", "fixed_dir_start"]
NN_ROLES = ["C5mixed", "C5holes", "C10grid", "C5varied", "C5size", "C15scatter"]
ENC_ROLES = ["C10grid", "C15scatter"]
# Budget and scale study (exp_budget.jsonl).
BUDGET_ROLES = ["C10grid", "C15scatter", "C20scatter", "C30scatter"]
BUDGETS = [1000, 2000, 4000, 8000]
LONG_NGEN = 160
STANDARD_NGEN = 40
REAL_ROLE = "R12real"
DAY_LIMIT_ROLES = ["C10grid", "C15scatter"]
# Seeds per configuration; smaller groups are marked with their n.
FULL_N = 8

# Methods whose tour is fixed in stage one (recorded with ablation=fixed_order).
FIXED_TOUR_METHODS = ("ga_nn", "ga_exact", "cc")
METHOD_LABELS = {
    "ga": "joint GA",
    "rs": "random search",
    "sa": "simulated annealing",
    "ga_nn": "two-stage (NN tour)",
    "ga_exact": "two-stage (exact tour)",
    "cc": "decomposed",
}
VARIANT_LABELS = {
    "base": "Base model",
    "crew_x0.5": "Crew rate 5 $/h",
    "crew_x2": "Crew rate 20 $/h",
    "launch_x0.5": "Launch cost 1.5 $",
    "launch_x2": "Launch cost 6 $",
    "wear_x0.5": "Wear rates x0.5",
    "wear_x2": "Wear rates x2",
    "setup_7.5min": "Setup time 7.5 min",
    "setup_30min": "Setup time 30 min",
    "truck_0.25usd_km": "Truck cost 0.25 $/km",
    "soft_limit_6h": "Soft day limit 6 h",
    "soft_limit_10h": "Soft day limit 10 h",
    "crew_parallel": "Parallel service (no crew constraint)",
    "grid_100m": "Grid step 100 m",
    "grid_100m_2day": "Grid step 100 m, two-day horizon",
}

_FLEET_LABELS = [
    "Scout (Mini-class)",
    "Light (Phantom-class)",
    "Mid (Mavic-class)",
    "Long (Evo-class)",
    "Heavy (M300-class)",
]


def _exp_fleet_ids():
    """DB ids of the EXP fleet in class order (scout -> heavy), matched by name; [] if any is absent."""
    try:
        from mainapp.models import Drone

        ids = []
        for label in _FLEET_LABELS:
            d = Drone.objects.filter(name="EXP " + label).order_by("-id").first()
            if d is None:
                return []
            ids.append(str(d.id))
        return ids
    except Exception:
        return []


# Drone ids are database ids (keys of final.drone_usage): 223..227 in the
# shipped result files. Records produced after re-creating the campaigns in a
# fresh database carry the new ids; resolve_drone_names() picks the right set.
_SHIPPED_FLEET_IDS = ["223", "224", "225", "226", "227"]
DRONE_NAMES = dict(zip(_SHIPPED_FLEET_IDS, _FLEET_LABELS))


def resolve_drone_names(recs):
    used = set()
    for r in recs:
        used.update((r.get("final") or {}).get("drone_usage", {}).keys())
    db_ids = _exp_fleet_ids()
    if db_ids and used & set(db_ids):
        return dict(zip(db_ids, _FLEET_LABELS))
    return dict(zip(_SHIPPED_FLEET_IDS, _FLEET_LABELS))


# Display names for figures/paper: hyphenated, "holes" -> "obstacles".
DISPLAY = {
    "C2close": "C2-close",
    "C2far": "C2-far",
    "C3line": "C3-line",
    "C3tri": "C3-tri",
    "C3big": "C3-big",
    "C5mixed": "C5-mixed",
    "C5holes": "C5-obstacles",
    "C5varied": "C5-varied",
    "C5size": "C5-size",
    "C10grid": "C10-grid",
    "C15scatter": "C15-scatter",
    "C20scatter": "C20-scatter",
    "C30scatter": "C30-scatter",
    "C5mixedR": "C5-mixed-R",
    "C5sizeR": "C5-size-R",
    "C10gridR": "C10-grid-R",
    "R12real": "R12-real",
}
ABL_LABELS = {
    "fixed_order": "Fixed visit order",
    "fixed_direction": "Fixed flight direction",
    "fixed_start": "Fixed start corner",
    "fixed_dir_start": "Fixed flight direction + start corner",
    "fixed_drones": "Fixed drone sequence (mid-class)",
    "single_direction": "Shared flight direction",
    "single_start": "Shared start corner",
    "single_drones": "Shared drone sequence",
}
OP_LABELS = {"rk": "random keys"}


def disp(role):
    return DISPLAY.get(role, role)


def n_of(role):
    return N_BY_ROLE.get(role, EXTRA_N.get(role))


def op_label(key):
    if key in OP_LABELS:
        return OP_LABELS[key]
    cx, _, mut = key.partition("_")
    return f"{cx.upper()}+{mut}"


# --- Loading ----------------------------------------------------------------
RESULT_FILES = [
    "exp_roadside.jsonl",
    "exp_ga_exact.jsonl",
    "exp_baselines.jsonl",
    "exp_budget.jsonl",
    "exp_sens.jsonl",
    "exp_grid.jsonl",
    "exp_real.jsonl",
]


def job_key(r):
    return (
        r["role"],
        r["method"],
        r["crossover"],
        r["mutation"],
        r["ablation"],
        r.get("truck_speed"),
        r["seed"],
        r.get("variant", "base"),
        r["ngen"],
    )


def load_all(data_dir=HERE):
    """All usable result records, each job once. Returns (records, info).

    Skipped: missing files, error records, unparsable lines (a file may be
    half written while the experiments run) and legacy records without a
    "variant" field, which were produced by the first version of the model and
    must not be mixed with the current one.
    """
    data_dir = Path(data_dir)
    names = sorted(p.name for p in data_dir.glob("exp_results*.jsonl")) + RESULT_FILES
    recs, seen = [], set()
    info = {"files": {}, "legacy": {}, "unparsable": 0, "errors": 0, "duplicates": 0}
    for name in names:
        path = data_dir / name
        if not path.exists():
            continue
        kept = 0
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    r = json.loads(line)
                except ValueError:
                    info["unparsable"] += 1
                    continue
                if not isinstance(r, dict):
                    info["unparsable"] += 1
                    continue
                if "error" in r:
                    info["errors"] += 1
                    continue
                if not r.get("final") or "best_fit" not in r or "curve" not in r:
                    continue
                if "variant" not in r:
                    info["legacy"][name] = info["legacy"].get(name, 0) + 1
                    continue
                key = job_key(r)
                if key in seen:
                    info["duplicates"] += 1
                    continue
                seen.add(key)
                r["_file"] = name
                recs.append(r)
                kept += 1
        info["files"][name] = kept
    return recs, info


def is_base(r):
    """Base model at the standard budget: the only records the main tables use."""
    return r.get("variant", "base") == "base" and r["ngen"] == STANDARD_NGEN


def load_recs():
    """Base records only (kept for callers of the earlier interface)."""
    return [r for r in load_all()[0] if is_base(r)]


CANON_CX, CANON_MUT = "ox", "inversion"


def is_canonical(r):
    return (
        r["method"] == "ga"
        and r["ablation"] == "full"
        and r["crossover"] == CANON_CX
        and r["mutation"] == CANON_MUT
        and r.get("truck_speed") is None
    )


def runs(recs, role, method="ga", ablation=None, cx=CANON_CX, mut=CANON_MUT, speed=None):
    """Records of one configuration. Defaults select the canonical joint GA."""
    if ablation is None:
        ablation = "fixed_order" if method in FIXED_TOUR_METHODS else "full"
    return [
        r
        for r in recs
        if r["role"] == role
        and r["method"] == method
        and r["ablation"] == ablation
        and r["crossover"] == cx
        and r["mutation"] == mut
        and r.get("truck_speed") == speed
    ]


def fits(rr):
    return [r["best_fit"] for r in rr]


def fin(rr, key):
    """Values of one field of the final plan; records without it are skipped."""
    return [r["final"][key] for r in rr if r["final"].get(key) is not None]


def coverage_pct(rr):
    """Mean grid coverage (%) over runs, from actual unique-grid-point counts."""
    vals = []
    for r in rr:
        f = r["final"]
        if f.get("grid_total"):
            vals.append(100.0 * (f["grid_total"] - f["grid_missed"]) / f["grid_total"])
        else:  # legacy records without grid counts
            vals.append(100.0 if f.get("covered_ok") else 0.0)
    return mean(vals) if vals else NAN


# --- Formatting and statistics ----------------------------------------------
def nmark(*groups):
    """' (n=k)' when a group has fewer than FULL_N records (runs still in progress)."""
    ns = [len(g) for g in groups]
    if all(n >= FULL_N for n in ns):
        return ""
    return " (n=" + "/".join(str(n) for n in ns) + ")"


def fmt_pm(xs, digits=1):
    if not xs:
        return "—"
    s = f"{mean(xs):.{digits}f} ± {pstdev(xs):.{digits}f}" if len(xs) > 1 else f"{xs[0]:.{digits}f}"
    return s + nmark(xs)


def fmt_mean(xs, digits=2, unit=""):
    if not xs:
        return "—"
    return f"{mean(xs):.{digits}f}{unit}" + nmark(xs)


def fmt_num(x, digits=1, unit=""):
    return "—" if x is None or x != x else f"{x:.{digits}f}{unit}"


def fmt_p(p):
    return "—" if p != p else f"{p:.2g}"


def smean(xs):
    return mean(xs) if xs else NAN


def ssd(xs):
    return pstdev(xs) if len(xs) > 1 else (0.0 if xs else NAN)


def pct(a, b):
    """Change of mean(a) relative to mean(b), in percent."""
    if not a or not b:
        return NAN
    return 100.0 * (mean(a) - mean(b)) / mean(b)


HARD_LIMIT_NOTE = (
    "Where some final plans of a group lie beyond the hard day limit, the cost cell gives the median and, in "
    "brackets, the number of plans inside the limit, and a difference that involves such a group is taken between "
    "the medians and marked (med), followed by the number of plans of the compared group inside the limit: beyond "
    "the limit the penalty is exponential, so a mean is not informative."
)


def beyond(rr):
    """Number of final plans that lie beyond their hard day limit."""
    return sum(1 for r in rr if r["final"]["time"] > r["max_time"] + 1e-9)


def inside_of(rr):
    """[final plans inside the hard day limit, plans]."""
    return [len(rr) - beyond(rr), len(rr)]


def all_inside(*groups):
    return all(beyond(rr) == 0 for rr in groups)


def cost_cell(rr, digits=1):
    """mean ± SD of the cost, or 'median [k/n]' where some plans are beyond the hard day limit."""
    if not rr or all_inside(rr):
        return fmt_pm(fits(rr), digits)
    k, n = inside_of(rr)
    return f"{fmt_cost(median(fits(rr)))} [{k}/{n}]"


def rel_change(a, b):
    """(change of the cost of group a relative to group b in percent, taken on medians?)."""
    if not a or not b:
        return NAN, False
    if all_inside(a, b):
        return pct(fits(a), fits(b)), False
    return 100.0 * (median(fits(a)) - median(fits(b))) / median(fits(b)), True


def change_cell(a, b, sign=1.0):
    """'+x.x%', or '+x.x% (med) [k/n]' where the hard day limit is exceeded in one of the groups."""
    d, med = rel_change(a, b)
    if d != d:
        return "—"
    if not med:
        return f"{sign * d:+.1f}%"
    k, n = inside_of(a)
    return f"{sign * d:+.1f}% (med) [{k}/{n}]"


def change_stats(a, b, key="delta_pct"):
    """Summary entries of a difference: robust value, mean-based value, flag and counts."""
    d, med = rel_change(a, b)
    return {
        key: d,
        key.replace("_pct", "_mean_pct"): pct(fits(a), fits(b)),
        "on_medians": med,
        "inside_hard_limit": inside_of(a),
        "reference_inside_hard_limit": inside_of(b),
    }


def pval(a, b):
    if not HAVE_SCIPY or len(a) < 3 or len(b) < 3:
        return NAN
    try:
        return float(mannwhitneyu(a, b, alternative="two-sided").pvalue)
    except ValueError:
        return NAN


def sig(p):
    if p != p:  # nan
        return ""
    return "***" if p < 0.001 else "**" if p < 0.01 else "*" if p < 0.05 else "ns"


def holm_adjust(pvalues):
    """Holm step-down adjustment. Returns the adjusted p-values in input order.

    The i-th smallest of m p-values is multiplied by (m - i + 1), the results
    are made monotone and capped at 1. NaN entries (tests that could not be
    computed) stay NaN and do not count toward the family size m.
    """
    idx = [i for i, p in enumerate(pvalues) if p == p]
    m = len(idx)
    adjusted = [NAN] * len(pvalues)
    running = 0.0
    for rank, i in enumerate(sorted(idx, key=lambda k: pvalues[k])):
        running = max(running, min(1.0, (m - rank) * pvalues[i]))
        adjusted[i] = running
    return adjusted


class Family:
    """The tests of one table: raw Mann-Whitney p now, Holm-adjusted p on close()."""

    def __init__(self):
        self.tests = []

    def test(self, a, b):
        t = {"p": pval(a, b), "p_holm": NAN, "n": [len(a), len(b)]}
        self.tests.append(t)
        return t

    def close(self):
        adjusted = holm_adjust([t["p"] for t in self.tests])
        for t, a in zip(self.tests, adjusted):
            t["p_holm"] = a
        return sum(1 for t in self.tests if t["p"] == t["p"])


def pcells(t):
    """Two table cells: raw p, then Holm-adjusted p with its asterisks."""
    return f"{fmt_p(t['p'])} | {fmt_p(t['p_holm'])} {sig(t['p_holm'])}"


def pinline(t):
    if t["p"] != t["p"]:
        return ""
    return f"{sig(t['p_holm'])} (p {fmt_p(t['p'])}, Holm {fmt_p(t['p_holm'])})"


def holm_note(m):
    return (
        f"p: two-sided Mann-Whitney U; p (Holm): Holm-adjusted within this table (family of {m} tests). "
        "Asterisks refer to the adjusted p."
    )


def tstats(t):
    return {"p": t["p"], "p_holm": t["p_holm"]}


def _clean(obj):
    """JSON-safe copy: NaN and infinity become null, keys become strings."""
    if isinstance(obj, (float, np.floating)):
        obj = float(obj)
        return obj if math.isfinite(obj) else None
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    return obj


# --- Reference tours --------------------------------------------------------
_ORDER_REF = {}


def order_ref(role):
    """(transit matrix in hours, optimal open-tour transit, solver) of a campaign, or None."""
    if role not in _ORDER_REF:
        try:
            from scripts.exp_ordering import exact_order, transit_matrix
            from scripts.ga_multi_common import load_campaign

            manifest = json.loads((HERE / "exp_manifest.json").read_text(encoding="utf-8"))
            M = transit_matrix(load_campaign(manifest[role]))
            opt, _, method = exact_order(M)
            _ORDER_REF[role] = (M, opt, method)
        except Exception as e:
            print(f"  no reference tour for {role}: {e!r}")
            _ORDER_REF[role] = None
    return _ORDER_REF[role]


def ga_order_gap(role, order):
    """Excess transit of a visit order over the optimal tour, in percent."""
    ref = order_ref(role)
    if ref is None or not order:
        return NAN
    from scripts.exp_ordering import tour_cost

    M, opt, _ = ref
    c = tour_cost(M, order)
    return 100.0 * (c - opt) / opt if opt > 1e-9 else 0.0


def mean_gap(role, rr):
    gaps = [ga_order_gap(role, r["best_order"]) for r in rr if r.get("best_order")]
    gaps = [g for g in gaps if g == g]
    return mean(gaps) if gaps else NAN


def fleet_stats(rr):
    """(mean number of distinct models, mean share of flights by the heavy class in %)."""
    rr = [r for r in rr if r["final"].get("drone_usage")]
    if not rr:
        return NAN, NAN
    heavy = [k for k, v in DRONE_NAMES.items() if v.startswith("Heavy")]
    shares = []
    for r in rr:
        du = r["final"]["drone_usage"]
        tot = sum(v[0] for v in du.values()) or 1
        shares.append(100.0 * sum(du.get(k, [0, 0])[0] for k in heavy) / tot)
    return mean(len(r["final"]["drone_usage"]) for r in rr), mean(shares)


def _read_json(path):
    """Lenient JSON read (NaN allowed); None when the file is missing or broken."""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


# --- Tables 1-9: base model, standard budget --------------------------------
def table_1(md, summary, base):
    fam, rows = Family(), []
    for role in MAIN_ROLES:
        ga, rs = runs(base, role), runs(base, role, "rs")
        if ga and rs:
            rows.append((role, ga, rs, fam.test(fits(ga), fits(rs))))
    m = fam.close()
    md.append("## Table 1 — Joint GA vs Random Search (matched eval budget)\n")
    md.append(HARD_LIMIT_NOTE + "\n")
    md.append("| Campaign | N | GA best_fit | RS best_fit | GA improv. | p (MWU) | p (Holm) | GA cover | RS cover |")
    md.append("|---|---|---|---|---|---|---|---|---|")
    t1 = {}
    for role, ga, rs, t in rows:
        gaf, rsf = fits(ga), fits(rs)
        impr_mean = 100.0 * (mean(rsf) - mean(gaf)) / mean(rsf)
        d, on_med = rel_change(ga, rs)
        impr = -d
        md.append(
            f"| {role} | {N_BY_ROLE[role]} | {cost_cell(ga)} | {cost_cell(rs)} | "
            f"{impr:+.1f}%{' (med)' if on_med else ''} | "
            f"{pcells(t)} | {coverage_pct(ga):.0f}% | {coverage_pct(rs):.0f}% |"
        )
        t1[role] = {
            "ga_mean": mean(gaf),
            "ga_sd": ssd(gaf),
            "rs_mean": mean(rsf),
            "rs_sd": ssd(rsf),
            "improv_pct": impr,
            "improv_mean_pct": impr_mean,
            "on_medians": on_med,
            "ga_median": median(gaf),
            "rs_median": median(rsf),
            "ga_inside_hard_limit": inside_of(ga),
            "rs_inside_hard_limit": inside_of(rs),
            **tstats(t),
            "n": len(gaf),
            "n_rs": len(rsf),
        }
    md.append("")
    md.append(holm_note(m) + "\n")
    summary["baseline_ga_vs_rs"] = t1


def _abl_table(md, summary, base, title, note, ablations, roles, key):
    fam, rows = Family(), []
    for role in roles:
        full = runs(base, role)
        if not full:
            continue
        cells = []
        for abl in ablations:
            ab = runs(base, role, ablation=abl)
            cells.append((abl, ab, fam.test(fits(ab), fits(full)) if ab else None))
        rows.append((role, full, cells))
    if not rows:
        return
    m = fam.close()
    md.append(title + "\n")
    md.append(note + " " + HARD_LIMIT_NOTE + "\n")
    md.append("| Campaign | full | " + " | ".join(ABL_LABELS.get(a, a) for a in ablations) + " |")
    md.append("|---" * (2 + len(ablations)) + "|")
    tt = {}
    for role, full, cells in rows:
        fm = mean(fits(full))
        base_cell = f"{fm:.1f}" if all_inside(full) else cost_cell(full)
        row = [f"| {role} | {base_cell} (base){nmark(full)} "]
        tt[role] = {"full_mean": fm, "n": len(full), "full_inside_hard_limit": inside_of(full)}
        for abl, ab, t in cells:
            if not ab:
                row.append("| — ")
                continue
            row.append(f"| {change_cell(ab, full)} {pinline(t)}{nmark(ab)} ")
            tt[role][abl] = {
                "mean": mean(fits(ab)),
                "sd": ssd(fits(ab)),
                "median": median(fits(ab)),
                "duration_h": smean(fin(ab, "time")),
                **change_stats(ab, full),
                **tstats(t),
                "n": len(ab),
            }
        md.append("".join(row) + "|")
    md.append("")
    md.append(holm_note(m) + "\n")
    summary[key] = tt


def table_2(md, summary, base):
    _abl_table(
        md,
        summary,
        base,
        "## Table 2 — Ablation: cost increase when a dimension is not optimized",
        "Each dimension frozen at a reasonable default. Positive Δ% = freezing hurts (the dimension matters).",
        ABLATIONS,
        ABL_ROLES,
        "ablation",
    )
    _abl_table(
        md,
        summary,
        base,
        "## Table 2b — Granularity: shared campaign-wide value vs per-field values",
        "Dimension still optimized but shared across fields. Positive Δ% = per-field variation matters.",
        GRAN_ABLATIONS,
        GRAN_ROLES,
        "granularity",
    )
    if any(r["role"] in ROADSIDE_ROLES for r in base):
        _abl_table(
            md,
            summary,
            base,
            "## Table 2c — Road-side control: road on the north side of every second field (*R roles)",
            "Same parcels as the base campaigns, road side alternating; base rows (uniform south roads) "
            "shown for contrast. Probes the start-corner gene when road placement varies; "
            "fixed_dir_start freezes direction AND corner together "
            "(no 180-degree-rotation compensation channel).",
            ROADSIDE_ABLATIONS,
            ["C5mixed", "C5mixedR", "C5size", "C5sizeR", "C10grid", "C10gridR"],
            "roadside",
        )


def table_3(md, summary, base):
    md.append("## Table 3 — Scaling with number of fields (canonical GA: full, OX+inversion)\n")
    md.append(
        "Total time is the campaign duration under the single-crew model; the next column is the duration "
        "of the same plans under the parallel-service formula (final.time_parallel).\n"
    )
    md.append(
        "| Campaign | N | best_fit | wall (s) | total time (h) | same plans, parallel service (h) | transit (h) | "
        "soft pen. % of cost | coverage | GA order-gap vs opt |"
    )
    md.append("|---|---|---|---|---|---|---|---|---|---|")
    t3 = {}
    for role in MAIN_ROLES:
        ga = runs(base, role)
        if not ga:
            continue
        bf = fits(ga)
        wall = [r["wall_s"] for r in ga]
        tr = fin(ga, "transit_time")
        tt = fin(ga, "time")
        tp = fin(ga, "time_parallel")
        pen = [100.0 * r["final"]["penalty"] / r["best_fit"] for r in ga]
        cov = coverage_pct(ga)
        gapm = mean_gap(role, ga)
        md.append(
            f"| {role} | {N_BY_ROLE[role]} | {fmt_pm(bf)} | {mean(wall):.1f} | {mean(tt):.2f} | "
            f"{fmt_num(smean(tp), 2)} | {mean(tr):.2f} | {mean(pen):.1f}% | {cov:.0f}% | {gapm:.1f}% |"
        )
        t3[role] = {
            "n": N_BY_ROLE[role],
            "runs": len(ga),
            "best_fit": mean(bf),
            "best_fit_sd": ssd(bf),
            "wall_s": mean(wall),
            "total_time_h": mean(tt),
            "total_time_parallel_h": smean(tp),
            "transit_h": mean(tr),
            "soft_penalty_pct_of_cost": mean(pen),
            "coverage_pct": cov,
            "ga_order_gap_pct": gapm,
        }
    summary["scaling"] = t3
    md.append("")


def table_4(md, summary, base):
    md.append("## Table 4 — Truck-speed sensitivity (full GA, OX+inversion)\n")
    md.append(HARD_LIMIT_NOTE + "\n")
    md.append("| Campaign | truck km/h | best_fit | transit (h) | GA order-gap vs opt |")
    md.append("|---|---|---|---|---|")
    t4 = defaultdict(dict)
    for role in ["C5mixed", "C10grid"]:
        for ts_key, ts_disp in [(20.0, 20.0), (None, 40.0), (60.0, 60.0), (80.0, 80.0)]:
            rr = runs(base, role, speed=ts_key)
            if not rr:
                continue
            bf = fits(rr)
            tr = fin(rr, "transit_time")
            gapm = mean_gap(role, rr)
            md.append(f"| {role} | {ts_disp:.0f} | {cost_cell(rr)} | {mean(tr):.2f} | {gapm:.1f}% |")
            t4[role][ts_disp] = {
                "best_fit": mean(bf),
                "best_fit_sd": ssd(bf),
                "best_fit_median": median(bf),
                "inside_hard_limit": inside_of(rr),
                "duration_h": smean(fin(rr, "time")),
                "transit_h": mean(tr),
                "order_gap_pct": gapm,
                "n": len(bf),
            }
    summary["transit"] = t4
    md.append("")


def table_5(md, summary, base, tsp):
    md.append("## Table 5 — Ordering operators: joint cost (C10grid) vs TSP-subproblem gap\n")
    md.append(
        "Joint-cost column: n=8 seeds for ox_inversion (canonical) and rk, n=3 for the other operator "
        "pairs (robustness check only); TSP gaps are 30 repetitions each at 2000 tour evaluations, the "
        "budget of one joint run. C5* = mean over C5mixed, C5holes, C5size.\n"
    )
    md.append("| Operator | C10grid joint best_fit | C10grid TSP gap% | C15 TSP gap% | C5* TSP gap% |")
    md.append("|---|---|---|---|---|")
    t5 = {}
    op_pairs = [(cx, mut) for cx in ["ox", "pmx", "cx"] for mut in ["swap", "insert", "inversion"]] + [("rk", "rk")]
    for cx, mut in op_pairs:
        key = f"{cx}_{mut}" if cx != "rk" else "rk"
        joint = fits(runs(base, "C10grid", cx=cx, mut=mut))
        jdisp = (
            (f"{mean(joint):.1f} ± {pstdev(joint):.1f} (n={len(joint)})" if len(joint) > 1 else "—") if joint else "—"
        )
        g10 = tsp.get("C10grid", {}).get("ops", {}).get(key, {}).get("mean_gap_pct", NAN)
        g15 = tsp.get("C15scatter", {}).get("ops", {}).get(key, {}).get("mean_gap_pct", NAN)
        c5 = []
        for role in ["C5mixed", "C5holes", "C5size"]:
            v = tsp.get(role, {}).get("ops", {}).get(key, {}).get("mean_gap_pct")
            if v is not None:
                c5.append(v)
        c5m = mean(c5) if c5 else NAN
        md.append(f"| {key} | {jdisp} | {g10:.2f}% | {g15:.2f}% | {c5m:.2f}% |")
        t5[key] = {
            "joint_c10": (mean(joint) if joint else None),
            "joint_c10_sd": (ssd(joint) if joint else None),
            "joint_c10_n": len(joint),
            "tsp_c10_gap": g10,
            "tsp_c15_gap": g15,
            "tsp_c5_gap": c5m,
        }
    for role in ["C10grid", "C15scatter"]:
        if role in tsp and tsp[role].get("opt"):
            nn_gap = 100.0 * (tsp[role]["nn"] - tsp[role]["opt"]) / tsp[role]["opt"]
            t5.setdefault("nearest_neighbour", {})[role] = nn_gap
    if "nearest_neighbour" in t5:
        nn = t5["nearest_neighbour"]
        md.append(
            "| nearest-neighbour (constructive) | — | "
            f"{fmt_num(nn.get('C10grid', NAN), 2, '%')} | {fmt_num(nn.get('C15scatter', NAN), 2, '%')} | — |"
        )
    summary["operators"] = t5
    md.append("")

    fam, rows = Family(), []
    for role in ENC_ROLES:
        perm, rk = runs(base, role), runs(base, role, cx="rk", mut="rk")
        if perm and rk:
            rows.append((role, perm, rk, fam.test(fits(rk), fits(perm))))
    if not rows:
        return
    m = fam.close()
    md.append("## Table 5b — Order encoding on the joint problem: permutation (OX+inversion) vs random keys\n")
    md.append("| Campaign | N | perm best_fit | rk best_fit | Δ | p (MWU) | p (Holm) | perm order-gap | rk order-gap |")
    md.append("|---|---|---|---|---|---|---|---|---|")
    t5b = {}
    for role, perm, rk, t in rows:
        pf, kf = fits(perm), fits(rk)
        d = pct(kf, pf)
        pg, kg = mean_gap(role, perm), mean_gap(role, rk)
        md.append(
            f"| {role} | {N_BY_ROLE[role]} | {fmt_pm(pf)} | {fmt_pm(kf)} | {d:+.1f}% | {pcells(t)} | "
            f"{pg:.1f}% | {kg:.1f}% |"
        )
        t5b[role] = {
            "perm_mean": mean(pf),
            "rk_mean": mean(kf),
            "delta_pct": d,
            **tstats(t),
            "perm_order_gap": pg,
            "rk_order_gap": kg,
        }
    md.append("")
    md.append(holm_note(m) + "\n")
    summary["encoding"] = t5b


def table_6(md, summary, ordr):
    if not ordr:
        return
    md.append("## Table 6 — Field-ordering: heuristics vs exact optimum (transit hours)\n")
    md.append(
        "The optimum is exact: Held-Karp up to N = 15, a mixed-integer program beyond (solver column). The "
        "worst tour is computed only where Held-Karp applies.\n"
    )
    md.append("| Campaign | N | optimal | solver | nearest-nbr (gap) | default (gap) | worst |")
    md.append("|---|---|---|---|---|---|---|")
    for role in sorted(ordr, key=lambda x: (ordr[x]["n"], x)):
        o = ordr[role]
        worst = o.get("worst")
        md.append(
            f"| {role} | {o['n']} | {o['opt']:.3f} | {o.get('opt_method', 'held-karp')} | "
            f"{o['nn']:.3f} ({o['nn_gap_pct']:.0f}%) | {o['default']:.3f} ({o['default_gap_pct']:.0f}%) | "
            f"{fmt_num(worst, 3)} |"
        )
    summary["ordering_exact"] = ordr
    md.append("")


def table_7(md, summary, base):
    fam, rows = Family(), []
    for role in NN_ROLES:
        ga, nn = runs(base, role), runs(base, role, "ga_nn")
        if ga and nn:
            rows.append((role, ga, nn, fam.test(fits(nn), fits(ga))))
    if rows:
        m = fam.close()
        md.append("## Table 7 — NN-fixed hybrid vs plain joint GA (full, OX+inversion, matched budget)\n")
        md.append(
            "The hybrid freezes the order gene at the nearest-neighbour tour and spends the whole "
            "(identical) evaluation budget on the per-field coverage parameters.\n"
        )
        md.append(
            "| Campaign | N | GA best_fit | NN-GA best_fit | Δ cost | p (MWU) | p (Holm) | GA order-gap | "
            "NN-GA order-gap |"
        )
        md.append("|---|---|---|---|---|---|---|---|---|")
        t7 = {}
        for role, ga, nn, t in rows:
            gaf, nnf = fits(ga), fits(nn)
            dcost = pct(nnf, gaf)
            ga_gap, nn_gap = mean_gap(role, ga), mean_gap(role, nn)
            md.append(
                f"| {role} | {N_BY_ROLE[role]} | {fmt_pm(gaf)} | {fmt_pm(nnf)} | {dcost:+.1f}% | "
                f"{pcells(t)} | {ga_gap:.1f}% | {nn_gap:.1f}% |"
            )
            t7[role] = {
                "ga_mean": mean(gaf),
                "ga_sd": ssd(gaf),
                "nn_mean": mean(nnf),
                "nn_sd": ssd(nnf),
                "dcost_pct": dcost,
                **tstats(t),
                "ga_order_gap": ga_gap,
                "nn_order_gap": nn_gap,
                "nn_duration_h": smean(fin(nn, "time")),
            }
        md.append("")
        md.append(holm_note(m) + "\n")
        summary["nn_hybrid"] = t7

    fam, rows = Family(), []
    for role in MAIN_ROLES:
        ga, nn, ex = runs(base, role), runs(base, role, "ga_nn"), runs(base, role, "ga_exact")
        if ga and ex:
            rows.append((role, ga, nn, ex, fam.test(fits(ex), fits(nn)) if nn else None))
    if not rows:
        return
    m = fam.close()
    md.append("## Table 7b — Two-stage planner: exact stage-one tour vs nearest-neighbour tour\n")
    md.append(
        "Both variants freeze the order gene (exact tour vs NN tour) and spend the identical evaluation "
        "budget on the per-field coverage parameters; the NN variant was run on the six campaigns of "
        "Table 7. Δ vs joint GA compares the exact variant with the plain joint GA (tested in Table 10).\n"
    )
    md.append(
        "| Campaign | N | NN two-stage | Exact two-stage | Δ vs NN | p (MWU) | p (Holm) | Δ vs joint GA | "
        "exact duration (h) |"
    )
    md.append("|---|---|---|---|---|---|---|---|---|")
    t7b = {}
    for role, ga, nn, ex, t in rows:
        gaf, nnf, exf = fits(ga), fits(nn), fits(ex)
        d_nn, d_ga = pct(exf, nnf), pct(exf, gaf)
        md.append(
            f"| {role} | {N_BY_ROLE[role]} | {fmt_pm(nnf)} | {fmt_pm(exf)} | {fmt_num(d_nn, 1, '%')} | "
            f"{pcells(t) if t else '— | —'} | {d_ga:+.1f}% | {fmt_mean(fin(ex, 'time'))} |"
        )
        t7b[role] = {
            "nn_mean": smean(nnf),
            "exact_mean": mean(exf),
            "exact_sd": ssd(exf),
            "ga_mean": mean(gaf),
            "d_vs_nn_pct": d_nn,
            "d_vs_ga_pct": d_ga,
            "p": t["p"] if t else NAN,
            "p_holm": t["p_holm"] if t else NAN,
            "exact_duration_h": smean(fin(ex, "time")),
        }
    md.append("")
    md.append(holm_note(m) + "\n")
    summary["exact_tour"] = t7b


def table_8(md, summary, base):
    md.append("## Table 8 — Fleet composition of the best plans (canonical GA, mean over seeds)\n")
    md.append("Share of flights performed by each airframe; |D| = distinct airframes used.\n")
    dkeys = list(DRONE_NAMES)
    md.append("| Campaign | N | |D| | " + " | ".join(DRONE_NAMES[k] for k in dkeys) + " |")
    md.append("|---|---|---|" + "---|" * len(dkeys))
    t8 = {}
    for role in MAIN_ROLES:
        ga = [r for r in runs(base, role) if r["final"].get("drone_usage")]
        if not ga:
            continue
        nd = mean(len(r["final"]["drone_usage"]) for r in ga)
        shares = {k: [] for k in dkeys}
        for r in ga:
            du = r["final"]["drone_usage"]
            tot = sum(v[0] for v in du.values()) or 1
            for k in dkeys:
                shares[k].append(100.0 * du.get(k, [0, 0])[0] / tot)
        row = f"| {role} | {N_BY_ROLE[role]} | {nd:.1f}{nmark(ga)} | "
        md.append(row + " | ".join(f"{mean(shares[k]):.0f}%" for k in dkeys) + " |")
        t8[role] = {"mean_distinct": nd, **{DRONE_NAMES[k]: mean(shares[k]) for k in dkeys}}
    summary["fleet_composition"] = t8
    md.append("")


def table_9(md, summary, base):
    md.append("## Table 9 — Cost decomposition of the best plans (canonical GA, mean over seeds)\n")
    md.append(
        "Cost = wear W (drone price) + crew S (salary) + overtime penalty P, in $; launches, transit and "
        "campaign duration of the same plans.\n"
    )
    md.append("| Campaign | N | Wear W | Crew S | Penalty P | Crew share | Launches | Transit (h) | Duration (h) |")
    md.append("|---|---|---|---|---|---|---|---|---|")
    t9 = {}
    for role in MAIN_ROLES:
        ga = runs(base, role)
        if not ga:
            continue
        W = mean(fin(ga, "drone_price"))
        S = mean(fin(ga, "salary"))
        P = mean(fin(ga, "penalty"))
        share = 100.0 * S / (W + S + P)
        launches = mean(fin(ga, "starts"))
        tr = mean(fin(ga, "transit_time"))
        dur = mean(fin(ga, "time"))
        md.append(
            f"| {role} | {N_BY_ROLE[role]} | {W:.1f} | {S:.1f} | {P:.1f} | {share:.0f}% | "
            f"{launches:.1f} | {tr:.2f} | {dur:.1f}{nmark(ga)} |"
        )
        t9[role] = {
            "wear": W,
            "crew": S,
            "penalty": P,
            "crew_share_pct": share,
            "launches": launches,
            "transit_h": tr,
            "duration_h": dur,
        }
    summary["cost_decomposition"] = t9
    md.append("")


# --- Table 10: methods at the standard budget -------------------------------
METHOD_ORDER = ["rs", "sa", "ga", "ga_exact", "cc"]


def table_10(md, summary, base):
    fam, rows = Family(), []
    for role in MAIN_ROLES:
        data = {m: runs(base, role, m) for m in METHOD_ORDER}
        if not data["ga"] or not any(data[m] for m in ("sa", "ga_exact", "cc")):
            continue
        gaf = fits(data["ga"])
        tests = {m: (fam.test(fits(data[m]), gaf) if data[m] else None) for m in ("sa", "ga_exact", "cc")}
        cc_ex = fam.test(fits(data["cc"]), fits(data["ga_exact"])) if data["cc"] and data["ga_exact"] else None
        rows.append((role, data, tests, cc_ex))
    if not rows:
        return
    m_fam = fam.close()
    md.append("## Table 10 — Methods at the standard budget of 2000 evaluations (mean ± SD over seeds, $)\n")
    md.append(
        "Random search, simulated annealing and the joint GA optimize the whole plan; the two-stage planner "
        "fixes the exact tour and runs one GA over the remaining genes; the decomposed planner fixes the "
        "exact tour and evolves one subpopulation per field. " + HARD_LIMIT_NOTE + "\n"
    )
    md.append("| Campaign | N | " + " | ".join(METHOD_LABELS[m] for m in METHOD_ORDER) + " |")
    md.append("|---|---|" + "---|" * len(METHOD_ORDER))
    for role, data, _tests, _cc_ex in rows:
        md.append(f"| {role} | {N_BY_ROLE[role]} | " + " | ".join(cost_cell(data[m]) for m in METHOD_ORDER) + " |")
    md.append("")

    md.append("## Table 10b — Methods: cost difference to the joint GA and tests\n")
    md.append(
        "| Campaign | SA Δ vs GA | p | p (Holm) | two-stage Δ vs GA | p | p (Holm) | decomposed Δ vs GA | p | "
        "p (Holm) | decomposed Δ vs two-stage | p | p (Holm) |"
    )
    md.append("|---" * 13 + "|")
    t10 = {}
    for role, data, tests, cc_ex in rows:
        gaf = fits(data["ga"])
        cells = []
        entry = {
            m: {
                "mean": smean(fits(data[m])),
                "sd": ssd(fits(data[m])),
                "median": median(fits(data[m])) if data[m] else NAN,
                "inside_hard_limit": inside_of(data[m]),
                "n": len(data[m]),
                "duration_h": smean(fin(data[m], "time")),
            }
            for m in METHOD_ORDER
        }
        entry["vs_ga"] = {}
        for m in ("sa", "ga_exact", "cc"):
            t = tests[m]
            if t is None:
                cells.append("— | — | —")
                continue
            cells.append(f"{change_cell(data[m], data['ga'])} | {pcells(t)}")
            entry["vs_ga"][m] = {**change_stats(data[m], data["ga"]), **tstats(t)}
        if cc_ex is None:
            cells.append("— | — | —")
        else:
            cells.append(f"{change_cell(data['cc'], data['ga_exact'])} | {pcells(cc_ex)}")
            entry["cc_vs_ga_exact"] = {**change_stats(data["cc"], data["ga_exact"]), **tstats(cc_ex)}
        md.append(f"| {role} | " + " | ".join(cells) + " |")
        t10[role] = entry
    md.append("")
    md.append(holm_note(m_fam) + "\n")

    md.append("## Table 10c — Methods: mean campaign duration of the best plans (h)\n")
    md.append("| Campaign | N | " + " | ".join(METHOD_LABELS[m] for m in METHOD_ORDER) + " |")
    md.append("|---|---|" + "---|" * len(METHOD_ORDER))
    for role, data, _tests, _cc_ex in rows:
        md.append(
            f"| {role} | {N_BY_ROLE[role]} | " + " | ".join(fmt_mean(fin(data[m], "time")) for m in METHOD_ORDER) + " |"
        )
    md.append("")
    summary["methods"] = t10


# --- Table 11: budget and scale ---------------------------------------------
def curve_at(r, budget):
    """Best-so-far cost of a run after `budget` evaluations (NaN if the run is shorter)."""
    i = budget // r["pop"] - 1
    return r["curve"][i] if 0 <= i < len(r["curve"]) else NAN


def budget_values(plain, role, method, budget):
    """Costs of one method on one campaign after `budget` evaluations, one per seed."""
    if method in ("ga", "ga_exact", "cc"):
        vals = [curve_at(r, budget) for r in runs(plain, role, method) if r["ngen"] == LONG_NGEN]
        return [v for v in vals if v == v]
    # simulated annealing and random search: separate runs per budget
    return [r["best_fit"] for r in runs(plain, role, method) if r["ngen"] * r["pop"] == budget]


def budget_runs(plain, role, method, budget):
    """Runs that give the result of one method on one campaign after `budget` evaluations."""
    if method in ("ga", "ga_exact", "cc"):
        return [
            r
            for r in runs(plain, role, method)
            if r["ngen"] == LONG_NGEN and curve_at(r, budget) == curve_at(r, budget)
        ]
    return [r for r in runs(plain, role, method) if r["ngen"] * r["pop"] == budget]


def duration_at(r, budget):
    """Duration (h) of the best-so-far plan of a run after `budget` evaluations, None if it was not recorded."""
    if r["ngen"] * r["pop"] == budget:
        return r["final"]["time"]
    tc = r.get("time_curve")
    i = budget // r["pop"] - 1
    return tc[i] if tc and 0 <= i < len(tc) else None


def inside_hard_limit(plain, role, method, budget):
    """(seeds whose best-so-far plan is inside the hard day limit, seeds) or None if durations are unknown."""
    rr = budget_runs(plain, role, method, budget)
    ds = [duration_at(r, budget) for r in rr]
    if not rr or any(d is None for d in ds):
        return None
    return sum(1 for r, d in zip(rr, ds) if d <= r["max_time"] + 1e-9), len(rr)


def fmt_cost(x):
    """Cost with as many digits as it deserves: plans beyond the hard limit cost orders of magnitude more."""
    if x >= 1e6:
        mant, exp = f"{x:.1e}".split("e")
        return f"{mant}e{int(exp)}"
    if x >= 1e4:
        return f"{x:,.0f}"
    return f"{x:.1f}"


def fmt_budget_cell(vals, inside):
    """mean ± SD, or 'median [k/n]' when some seeds are beyond the hard limit (exponential penalty)."""
    if not vals:
        return "—"
    if inside is None or inside[0] == inside[1]:
        return fmt_pm(vals)
    return f"{fmt_cost(median(vals))} [{inside[0]}/{inside[1]}]"


def evals_to_reach(curves, pop, target, stat=mean):
    """First number of evaluations at which the mean (or median) curve is at or below target, else None."""
    if not curves or target != target:
        return None
    length = min(len(c) for c in curves)
    for g in range(length):
        if stat([c[g] for c in curves]) <= target:
            return (g + 1) * pop
    return None


def table_11(md, summary, all_recs, base):
    plain = [r for r in all_recs if r.get("variant", "base") == "base"]
    roles = [
        role
        for role in BUDGET_ROLES
        if any(r["role"] == role and r["ngen"] == LONG_NGEN for r in plain)
        or any(r["role"] == role and r["method"] == "sa" and r["ngen"] != STANDARD_NGEN for r in plain)
    ]
    if not roles:
        return
    methods = ["rs", "sa", "ga", "ga_exact", "cc"]
    md.append("## Table 11 — Budget and scale study: cost after 1000 to 8000 evaluations (mean ± SD over seeds, $)\n")
    md.append(
        "Joint GA, two-stage and decomposed planner: best-so-far cost of runs of 8000 evaluations (the runs "
        "have no budget-dependent parameter, so the curve gives the result at every smaller budget). "
        "Simulated annealing: a separate run per budget, because its cooling schedule spans the budget. "
        "Random search: 2000 evaluations. C30scatter is planned over a two-day horizon (limits in "
        "Table 11c). Where not every seed has found a plan inside the hard day limit, the cell gives the median "
        "and, in brackets, the number of seeds inside the limit: beyond the limit the penalty is exponential, so "
        "the mean is not informative.\n"
    )
    md.append("| Campaign | N | Method | " + " | ".join(str(b) for b in BUDGETS) + " |")
    md.append("|---|---|---|" + "---|" * len(BUDGETS))
    t11 = {}
    for role in roles:
        t11[role] = {"n_fields": n_of(role), "cost": {}, "vs_ga": {}}
        for method in methods:
            cells, any_data = [], False
            t11[role]["cost"][method] = {}
            for b in BUDGETS:
                vals = budget_values(plain, role, method, b)
                inside = inside_hard_limit(plain, role, method, b)
                cells.append(fmt_budget_cell(vals, inside))
                any_data = any_data or bool(vals)
                if vals:
                    ds = [duration_at(r, b) for r in budget_runs(plain, role, method, b)]
                    t11[role]["cost"][method][b] = {
                        "mean": mean(vals),
                        "sd": ssd(vals),
                        "n": len(vals),
                        "median": median(vals),
                        "inside": list(inside) if inside else None,
                        "duration_h": mean(ds) if ds and all(d is not None for d in ds) else None,
                    }
            if any_data:
                md.append(f"| {role} | {n_of(role)} | {METHOD_LABELS[method]} | " + " | ".join(cells) + " |")
    md.append("")

    fam, rows = Family(), []
    for role in roles:
        for b in BUDGETS:
            ga = budget_values(plain, role, "ga", b)
            if not ga:
                continue
            tests = {}
            for method in ("ga_exact", "cc"):
                vals = budget_values(plain, role, method, b)
                tests[method] = (vals, fam.test(vals, ga)) if vals else None
            rows.append((role, b, ga, tests))
    if rows:
        m_fam = fam.close()
        md.append("## Table 11b — Budget and scale study: two-stage and decomposed planner versus the joint GA\n")
        md.append(
            "Δ is the difference of the means; where one of the two methods has seeds beyond the hard day limit "
            "it is the difference of the medians and is marked (med).\n"
        )
        md.append(
            "| Campaign | Evaluations | joint GA | two-stage Δ vs GA | p | p (Holm) | decomposed Δ vs GA | p | "
            "p (Holm) |"
        )
        md.append("|---" * 9 + "|")

        def all_inside(role, method, b):
            k = inside_hard_limit(plain, role, method, b)
            return k is None or k[0] == k[1]

        for role, b, ga, tests in rows:
            cells = []
            for method in ("ga_exact", "cc"):
                if tests[method] is None:
                    cells.append("— | — | —")
                    continue
                vals, t = tests[method]
                d = pct(vals, ga)
                d_med = 100.0 * (median(vals) - median(ga)) / median(ga)
                clean = all_inside(role, "ga", b) and all_inside(role, method, b)
                cells.append((f"{d:+.1f}%" if clean else f"{d_med:+.1f}% (med)") + f" | {pcells(t)}")
                t11[role]["vs_ga"].setdefault(method, {})[b] = {
                    "delta_pct": d,
                    "delta_median_pct": d_med,
                    "all_inside_hard_limit": clean,
                    **tstats(t),
                }
            md.append(
                f"| {role} | {b} | {fmt_budget_cell(ga, inside_hard_limit(plain, role, 'ga', b))} | "
                + " | ".join(cells)
                + " |"
            )
        md.append("")
        md.append(holm_note(m_fam) + "\n")

    md.append("## Table 11c — Budget and scale study: visit order of the joint GA and budget equivalence\n")
    md.append(
        "Order gap: excess transit of the joint-GA tour over the optimal tour (at 2000 evaluations from the "
        "main matrix, where the campaign is part of it). Last column: evaluations the joint GA needs until "
        "its mean best-so-far cost reaches the mean cost that the decomposed planner has after 1000 "
        "evaluations.\n"
    )
    md.append(
        "| Campaign | N | day limits soft/hard (h) | optimal transit (h) | joint GA order gap at 2000 | "
        "joint GA order gap at 8000 | joint GA evaluations to reach decomposed at 1000 |"
    )
    md.append("|---|---|---|---|---|---|---|")
    for role in roles:
        long_ga = [r for r in runs(plain, role) if r["ngen"] == LONG_NGEN]
        long_cc = [r for r in runs(plain, role, "cc") if r["ngen"] == LONG_NGEN]
        any_rec = next((r for r in plain if r["role"] == role), None)
        limits = f"{any_rec['borderline_time']:g}/{any_rec['max_time']:g}" if any_rec else "—"
        ref = order_ref(role)
        gap_2000 = mean_gap(role, runs(base, role))
        gap_8000 = mean_gap(role, long_ga)
        ga_in = [inside_hard_limit(plain, role, "ga", b) for b in BUDGETS]
        use_median = any(k is not None and k[0] < k[1] for k in ga_in)
        stat = median if use_median else mean
        cc_1000 = [curve_at(r, 1000) for r in long_cc]
        target = stat(cc_1000) if cc_1000 else NAN
        reach = evals_to_reach([r["curve"] for r in long_ga], long_ga[0]["pop"], target, stat) if long_ga else None
        if not long_ga or target != target:
            reach_s = "—"
        else:
            reach_s = str(reach) if reach is not None else f"not within {BUDGETS[-1]}"
        md.append(
            f"| {role} | {n_of(role)} | {limits} | {fmt_num(ref[1] if ref else NAN, 3)} | "
            f"{fmt_num(gap_2000, 1, '%')} | {fmt_num(gap_8000, 1, '%')}{nmark(long_ga) if long_ga else ''} | "
            f"{reach_s} |"
        )
        t11[role].update(
            {
                "limits_h": [any_rec["borderline_time"], any_rec["max_time"]] if any_rec else None,
                "optimal_transit_h": ref[1] if ref else NAN,
                "ga_order_gap_2000": gap_2000,
                "ga_order_gap_8000": gap_8000,
                "cc_cost_at_1000": target,
                "ga_evals_to_reach_cc_at_1000": reach,
                "budget_equivalence_on_medians": use_median,
            }
        )
    md.append("")
    summary["budget"] = t11


# --- Table 12: sensitivity --------------------------------------------------
def _variant_order(all_recs, prefix_grid):
    """Names of the variants present in the data, in the order of the harness."""
    present = {r.get("variant", "base") for r in all_recs} - {"base"}
    present = {v for v in present if v.startswith("grid_") == prefix_grid}
    try:
        from scripts.exp_run import GRID_TWO_DAY_VARIANTS, GRID_VARIANTS, SENS_VARIANTS

        known = [*GRID_VARIANTS, *GRID_TWO_DAY_VARIANTS] if prefix_grid else list(SENS_VARIANTS)
    except Exception:
        known = []
    return [v for v in known if v in present] + sorted(present - set(known))


def table_12(md, summary, all_recs, base):
    names = _variant_order(all_recs, prefix_grid=False)
    if not names:
        return
    groups = [("base", base)]
    for name in names:
        groups.append((name, [r for r in all_recs if r.get("variant") == name and r["ngen"] == STANDARD_NGEN]))
    fam, rows = Family(), []
    for name, rr in groups:
        c3_full = runs(rr, "C3big")
        c3_fix = runs(rr, "C3big", ablation="fixed_drones")
        c10_ga = runs(rr, "C10grid")
        c10_ex = runs(rr, "C10grid", "ga_exact")
        c10_cc = runs(rr, "C10grid", "cc")
        rows.append(
            {
                "name": name,
                "c3_full": c3_full,
                "c3_fix": c3_fix,
                "t_fix": fam.test(fits(c3_fix), fits(c3_full)) if c3_full and c3_fix else None,
                "c10_ga": c10_ga,
                "c10_ex": c10_ex,
                "t_ex": fam.test(fits(c10_ex), fits(c10_ga)) if c10_ga and c10_ex else None,
                "c10_cc": c10_cc,
                "t_cc": fam.test(fits(c10_cc), fits(c10_ga)) if c10_ga and c10_cc else None,
            }
        )
    m_fam = fam.close()

    def inside(rr):
        return tuple(inside_of(rr))

    ccell = cost_cell

    def dmed(vals, ref):
        return 100.0 * (median(fits(vals)) - median(fits(ref))) / median(fits(ref)) if vals and ref else NAN

    def dcell(vals, ref, t):
        if t is None:
            return "— | — | —"
        return f"{change_cell(vals, ref)}{nmark(vals, ref)} | {pcells(t)}"

    md.append("## Table 12 — Sensitivity to the cost and time parameters: C3-big, value of the drone sequence\n")
    md.append(
        "Every variant changes one parameter of the model and re-runs the optimization (8 seeds). Fixed drone "
        "sequence: one mid-class drone on every field instead of an optimized sequence. Distinct models, "
        "heavy-class share and duration refer to the best plans of the full GA. " + HARD_LIMIT_NOTE + "\n"
    )
    md.append(
        "| Variant | full GA cost | fixed drone sequence Δ vs full | p | p (Holm) | distinct models | "
        "heavy-class share of flights | duration (h) |"
    )
    md.append("|---" * 8 + "|")
    t12 = {}
    for row in rows:
        nd, heavy = fleet_stats(row["c3_full"])
        md.append(
            f"| {VARIANT_LABELS.get(row['name'], row['name'])} | {ccell(row['c3_full'])} | "
            f"{dcell(row['c3_fix'], row['c3_full'], row['t_fix'])} | {fmt_num(nd, 1)} | {fmt_num(heavy, 0, '%')} | "
            f"{fmt_mean(fin(row['c3_full'], 'time'))} |"
        )
        t12[row["name"]] = {
            "C3big": {
                "full_mean": smean(fits(row["c3_full"])),
                "full_sd": ssd(fits(row["c3_full"])),
                "n": len(row["c3_full"]),
                "fixed_drones_mean": smean(fits(row["c3_fix"])),
                "fixed_drones_delta_pct": pct(fits(row["c3_fix"]), fits(row["c3_full"])),
                "fixed_drones_p": row["t_fix"]["p"] if row["t_fix"] else NAN,
                "fixed_drones_p_holm": row["t_fix"]["p_holm"] if row["t_fix"] else NAN,
                "distinct_models": nd,
                "heavy_share_pct": heavy,
                "duration_h": smean(fin(row["c3_full"], "time")),
                "fixed_drones_delta_median_pct": dmed(row["c3_fix"], row["c3_full"]),
                "inside_hard_limit": {"full": inside(row["c3_full"]), "fixed_drones": inside(row["c3_fix"])},
                "all_inside_hard_limit": all_inside(row["c3_full"], row["c3_fix"]),
            }
        }
    md.append("")
    md.append("## Table 12b — Sensitivity to the cost and time parameters: C10-grid, ranking of the planners\n")
    md.append(
        "| Variant | joint GA cost | two-stage (exact tour) Δ vs GA | p | p (Holm) | decomposed Δ vs GA | p | "
        "p (Holm) | joint GA duration (h) | two-stage duration (h) | decomposed duration (h) |"
    )
    md.append("|---" * 11 + "|")
    for row in rows:
        md.append(
            f"| {VARIANT_LABELS.get(row['name'], row['name'])} | {ccell(row['c10_ga'])} | "
            f"{dcell(row['c10_ex'], row['c10_ga'], row['t_ex'])} | "
            f"{dcell(row['c10_cc'], row['c10_ga'], row['t_cc'])} | {fmt_mean(fin(row['c10_ga'], 'time'))} | "
            f"{fmt_mean(fin(row['c10_ex'], 'time'))} | {fmt_mean(fin(row['c10_cc'], 'time'))} |"
        )
        t12[row["name"]]["C10grid"] = {
            "ga_mean": smean(fits(row["c10_ga"])),
            "ga_sd": ssd(fits(row["c10_ga"])),
            "n": len(row["c10_ga"]),
            "ga_exact_mean": smean(fits(row["c10_ex"])),
            "ga_exact_delta_pct": pct(fits(row["c10_ex"]), fits(row["c10_ga"])),
            "ga_exact_p": row["t_ex"]["p"] if row["t_ex"] else NAN,
            "ga_exact_p_holm": row["t_ex"]["p_holm"] if row["t_ex"] else NAN,
            "cc_mean": smean(fits(row["c10_cc"])),
            "cc_delta_pct": pct(fits(row["c10_cc"]), fits(row["c10_ga"])),
            "cc_p": row["t_cc"]["p"] if row["t_cc"] else NAN,
            "cc_p_holm": row["t_cc"]["p_holm"] if row["t_cc"] else NAN,
            "ga_duration_h": smean(fin(row["c10_ga"], "time")),
            "ga_exact_duration_h": smean(fin(row["c10_ex"], "time")),
            "cc_duration_h": smean(fin(row["c10_cc"], "time")),
            "duration_min_h": min(fin(row["c10_ga"] + row["c10_ex"] + row["c10_cc"], "time")),
            "duration_max_h": max(fin(row["c10_ga"] + row["c10_ex"] + row["c10_cc"], "time")),
            "ga_exact_delta_median_pct": dmed(row["c10_ex"], row["c10_ga"]),
            "cc_delta_median_pct": dmed(row["c10_cc"], row["c10_ga"]),
            "inside_hard_limit": {
                "ga": inside(row["c10_ga"]),
                "ga_exact": inside(row["c10_ex"]),
                "cc": inside(row["c10_cc"]),
            },
            "all_inside_hard_limit": all_inside(row["c10_ga"], row["c10_ex"], row["c10_cc"]),
        }
    md.append("")
    md.append(holm_note(m_fam).replace("within this table", "within Tables 12 and 12b together") + "\n")
    summary["sensitivity"] = t12


# --- Table 13: crew model ---------------------------------------------------
def table_13(md, summary, base):
    rows = []
    for role in MAIN_ROLES:
        for method in ("ga", "cc"):
            rr = [r for r in runs(base, role, method) if r["final"].get("time_parallel") is not None]
            if rr:
                rows.append((role, method, rr))
    if not rows:
        return
    md.append("## Table 13 — Crew model: single-crew schedule versus parallel service for the same plans\n")
    md.append(
        "Duration of the best plans under the single-crew model that the optimization uses (final.time) and "
        "of the same plans re-timed with the parallel-service formula (final.time_parallel: longest per-drone "
        "sum of flight and setup times plus all driving along the field road). Difference = single crew "
        "minus parallel service; it is negative where the truck drives along the road while the drones fly, "
        "which the parallel-service formula does not credit.\n"
    )
    md.append(
        "| Campaign | N | Planner | duration, single crew (h) | same plans, parallel service (h) | "
        "difference (h) | difference (%) | in-field driving (h) |"
    )
    md.append("|---" * 8 + "|")
    t13 = defaultdict(dict)
    for role, method, rr in rows:
        t = mean(fin(rr, "time"))
        tp = mean(fin(rr, "time_parallel"))
        infield = smean(fin(rr, "infield_h"))
        md.append(
            f"| {role} | {N_BY_ROLE[role]} | {METHOD_LABELS[method]} | {t:.2f}{nmark(rr)} | {tp:.2f} | "
            f"{t - tp:+.2f} | {100.0 * (t - tp) / tp:+.1f}% | {fmt_num(infield, 2)} |"
        )
        t13[role][method] = {
            "duration_h": t,
            "duration_parallel_h": tp,
            "difference_h": t - tp,
            "difference_pct": 100.0 * (t - tp) / tp,
            "infield_h": infield,
            "n": len(rr),
        }
    md.append("")
    summary["crew_model"] = t13


# --- Table 14: grid step ----------------------------------------------------
def table_14(md, summary, all_recs, base):
    names = _variant_order(all_recs, prefix_grid=True)
    if not names:
        return
    groups = [("200 m (base)", "base", base)]
    for name in names:
        rr = [r for r in all_recs if r.get("variant") == name and r["ngen"] == STANDARD_NGEN]
        step = next((r.get("params", {}).get("grid_step") for r in rr if r.get("params")), None)
        label = f"{step:g} m" if step else name
        if rr and rr[0]["max_time"] > 14:
            label += ", two-day horizon"
        groups.append((label, name, rr))
    fam, rows = Family(), []
    for label, name, rr in groups:
        ga5, rs5 = runs(rr, "C5size"), runs(rr, "C5size", "rs")
        fix5 = runs(rr, "C5size", ablation="fixed_drones")
        ga10, ex10, cc10 = runs(rr, "C10grid"), runs(rr, "C10grid", "ga_exact"), runs(rr, "C10grid", "cc")
        rows.append(
            {
                "label": label,
                "name": name,
                "ga5": ga5,
                "rs5": rs5,
                "fix5": fix5,
                "t_rs": fam.test(fits(ga5), fits(rs5)) if ga5 and rs5 else None,
                "t_fix": fam.test(fits(fix5), fits(ga5)) if ga5 and fix5 else None,
                "ga10": ga10,
                "ex10": ex10,
                "cc10": cc10,
                "t_ex": fam.test(fits(ex10), fits(ga10)) if ga10 and ex10 else None,
                "t_cc": fam.test(fits(cc10), fits(ga10)) if ga10 and cc10 else None,
            }
        )
    m_fam = fam.close()

    def dcell(vals, ref, t, sign=1.0):
        if t is None:
            return "— | — | —"
        return f"{change_cell(vals, ref, sign)}{nmark(vals, ref)} | {pcells(t)}"

    def limits(rr):
        return f"{rr[0]['borderline_time']:g}/{rr[0]['max_time']:g}" if rr else "—"

    def span(rr):
        t = fin(rr, "time")
        return [min(t), max(t)] if t else None

    md.append("## Table 14 — Grid step 100 m versus 200 m: C5-size\n")
    md.append(
        "The optimization is re-run with a line spacing of 100 m (four times as many grid points). GA gain: "
        "cost reduction of the joint GA relative to random search. Launches and distinct models refer to the "
        "best plans of the joint GA.\n"
    )
    md.append(
        "| Grid step | joint GA cost | RS cost | GA gain | p | p (Holm) | fixed drone sequence Δ vs GA | p | "
        "p (Holm) | launches | distinct models | duration (h) |"
    )
    md.append("|---" * 12 + "|")
    t14 = {}
    for row in rows:
        t14[row["name"]] = {"label": row["label"]}
        if not row["ga5"]:
            continue
        nd, _heavy = fleet_stats(row["ga5"])
        md.append(
            f"| {row['label']} | {cost_cell(row['ga5'])} | {cost_cell(row['rs5'])} | "
            f"{dcell(row['ga5'], row['rs5'], row['t_rs'], sign=-1.0)} | "
            f"{dcell(row['fix5'], row['ga5'], row['t_fix'])} | {fmt_mean(fin(row['ga5'], 'starts'), 1)} | "
            f"{fmt_num(nd, 1)} | {fmt_mean(fin(row['ga5'], 'time'))} |"
        )
        t14[row["name"]]["C5size"] = {
            "ga_mean": smean(fits(row["ga5"])),
            "ga_sd": ssd(fits(row["ga5"])),
            "n": len(row["ga5"]),
            "rs_mean": smean(fits(row["rs5"])),
            "ga_gain_pct": -rel_change(row["ga5"], row["rs5"])[0],
            "ga_gain_p": row["t_rs"]["p"] if row["t_rs"] else NAN,
            "ga_gain_p_holm": row["t_rs"]["p_holm"] if row["t_rs"] else NAN,
            "fixed_drones_mean": smean(fits(row["fix5"])),
            "fixed_drones_delta_pct": rel_change(row["fix5"], row["ga5"])[0],
            "fixed_drones_p": row["t_fix"]["p"] if row["t_fix"] else NAN,
            "fixed_drones_p_holm": row["t_fix"]["p_holm"] if row["t_fix"] else NAN,
            "fixed_drones_duration_h": smean(fin(row["fix5"], "time")),
            "launches": smean(fin(row["ga5"], "starts")),
            "distinct_models": nd,
            "duration_h": smean(fin(row["ga5"], "time")),
            "all_inside_hard_limit": all_inside(row["ga5"], row["rs5"], row["fix5"]),
            "inside_hard_limit": {
                "ga": inside_of(row["ga5"]),
                "rs": inside_of(row["rs5"]),
                "fixed_drones": inside_of(row["fix5"]),
            },
        }
    md.append("")
    md.append("## Table 14b — Grid step 100 m versus 200 m: C10-grid\n")
    md.append(
        "With a 100 m step no planner fits C10-grid into one working day, so the comparison is repeated over a "
        "two-day horizon (both limits doubled). " + HARD_LIMIT_NOTE + "\n"
    )
    md.append(
        "| Grid step | joint GA cost | two-stage (exact tour) Δ vs GA | p | p (Holm) | decomposed Δ vs GA | p | "
        "p (Holm) | joint GA duration (h) | two-stage duration (h) | decomposed duration (h) | "
        "day limits soft/hard (h) |"
    )
    md.append("|---" * 12 + "|")
    for row in rows:
        if not row["ga10"]:
            continue
        md.append(
            f"| {row['label']} | {cost_cell(row['ga10'])} | {dcell(row['ex10'], row['ga10'], row['t_ex'])} | "
            f"{dcell(row['cc10'], row['ga10'], row['t_cc'])} | {fmt_mean(fin(row['ga10'], 'time'))} | "
            f"{fmt_mean(fin(row['ex10'], 'time'))} | {fmt_mean(fin(row['cc10'], 'time'))} | {limits(row['ga10'])} |"
        )
        t14[row["name"]]["C10grid"] = {
            "ga_mean": smean(fits(row["ga10"])),
            "ga_sd": ssd(fits(row["ga10"])),
            "n": len(row["ga10"]),
            "ga_exact_mean": smean(fits(row["ex10"])),
            "ga_exact_delta_pct": rel_change(row["ex10"], row["ga10"])[0],
            "ga_exact_p": row["t_ex"]["p"] if row["t_ex"] else NAN,
            "ga_exact_p_holm": row["t_ex"]["p_holm"] if row["t_ex"] else NAN,
            "cc_mean": smean(fits(row["cc10"])),
            "cc_delta_pct": rel_change(row["cc10"], row["ga10"])[0],
            "cc_p": row["t_cc"]["p"] if row["t_cc"] else NAN,
            "cc_p_holm": row["t_cc"]["p_holm"] if row["t_cc"] else NAN,
            "ga_duration_h": smean(fin(row["ga10"], "time")),
            "ga_exact_duration_h": smean(fin(row["ex10"], "time")),
            "cc_duration_h": smean(fin(row["cc10"], "time")),
            "duration_span_h": {"ga": span(row["ga10"]), "ga_exact": span(row["ex10"]), "cc": span(row["cc10"])},
            "limits_h": [row["ga10"][0]["borderline_time"], row["ga10"][0]["max_time"]],
            "all_inside_hard_limit": all_inside(row["ga10"], row["ex10"], row["cc10"]),
            "inside_hard_limit": {
                "ga": inside_of(row["ga10"]),
                "ga_exact": inside_of(row["ex10"]),
                "cc": inside_of(row["cc10"]),
            },
        }
    md.append("")
    md.append(holm_note(m_fam).replace("within this table", "within Tables 14 and 14b together") + "\n")
    summary["grid_step"] = t14


# --- Table 15: real-boundary case -------------------------------------------
REAL_METHODS = ["rs", "sa", "ga", "ga_nn", "ga_exact", "cc"]


def table_15(md, summary, base):
    data = {m: runs(base, REAL_ROLE, m) for m in REAL_METHODS}
    if not any(data.values()):
        return
    t15 = {"methods": {}}
    md.append("## Table 15 — Real-boundary case study (R12real)\n")
    ref = order_ref(REAL_ROLE)
    if ref is not None:
        from scripts.exp_ordering import nn_order, tour_cost

        M, opt, solver = ref
        nn_c = tour_cost(M, nn_order(M))
        dflt_c = tour_cost(M, list(range(len(M))))
        md.append("Transit uses road-network driving distances between the field roads.\n")
        md.append("| Reference tour | transit (h) | gap vs optimum |")
        md.append("|---|---|---|")
        md.append(f"| optimum ({solver}) | {opt:.3f} | 0% |")
        md.append(f"| nearest-neighbour | {nn_c:.3f} | {100.0 * (nn_c - opt) / opt:.0f}% |")
        md.append(f"| default (storage order) | {dflt_c:.3f} | {100.0 * (dflt_c - opt) / opt:.0f}% |")
        md.append("")
        t15["reference_tours_h"] = {"optimum": opt, "solver": solver, "nearest_neighbour": nn_c, "default": dflt_c}
    gaf = fits(data["ga"])
    fam = Family()
    tests = {m: (fam.test(fits(data[m]), gaf) if data[m] and gaf and m != "ga" else None) for m in REAL_METHODS}
    m_fam = fam.close()
    md.append("| Method | cost, $ | Δ vs joint GA | p | p (Holm) | duration (h) | transit (h) | order gap vs optimum |")
    md.append("|---" * 8 + "|")
    for m in REAL_METHODS:
        rr = data[m]
        if not rr:
            continue
        t = tests[m]
        d = pct(fits(rr), gaf)
        dcell = f"{d:+.1f}% | {pcells(t)}" if t else "— | — | —"
        gap = mean_gap(REAL_ROLE, rr)
        md.append(
            f"| {METHOD_LABELS[m]} | {fmt_pm(fits(rr))} | {dcell} | {fmt_mean(fin(rr, 'time'))} | "
            f"{fmt_mean(fin(rr, 'transit_time'))} | {fmt_num(gap, 1, '%')} |"
        )
        t15["methods"][m] = {
            "mean": mean(fits(rr)),
            "sd": ssd(fits(rr)),
            "n": len(rr),
            "delta_vs_ga_pct": d if m != "ga" else 0.0,
            "p": t["p"] if t else NAN,
            "p_holm": t["p_holm"] if t else NAN,
            "duration_h": smean(fin(rr, "time")),
            "transit_h": smean(fin(rr, "transit_time")),
            "order_gap_pct": gap,
        }
    md.append("")
    md.append(holm_note(m_fam) + "\n")
    summary["real_case"] = t15


# --- Table 16: plan audit ---------------------------------------------------
def table_16(md, summary, audit_path):
    audit = _read_json(audit_path)
    if not audit or not audit.get("plans"):
        return
    by_file = defaultdict(list)
    for p in audit["plans"]:
        by_file[p.get("file", "?")].append(p)

    def agg(plans):
        return {
            "plans": len(plans),
            "sorties": sum(p["n_sorties"] for p in plans),
            "sorties_over_range": sum(p["n_over_range"] for p in plans),
            "max_range_use_pct": max((p["max_use_pct"] for p in plans), default=NAN),
            "grid_points_required": sum(p["grid_required"] for p in plans),
            "grid_points_unvisited": sum(p["grid_unvisited"] for p in plans),
            "non_grid_working_waypoints": sum(p["non_grid_working_waypoints"] for p in plans),
            "plans_with_cost_mismatch": sum(1 for p in plans if abs(p["recomputed_cost"] - p["recorded_cost"]) > 1e-3),
            "area_covered_mean_pct": smean([p["area_covered_pct"] for p in plans if "area_covered_pct" in p]),
            "area_covered_min_pct": min((p["area_covered_pct"] for p in plans if "area_covered_pct" in p), default=NAN),
            "area_covered_min_field_pct": min(
                (p["area_covered_min_field_pct"] for p in plans if "area_covered_min_field_pct" in p), default=NAN
            ),
        }

    md.append("## Table 16 — Audit of the final plans (scripts/exp_verify_plans.py)\n")
    md.append(
        "Every stored best plan is constructed again; the complete length of each sortie (launch leg, working "
        "legs, detours, return leg) is compared with the range of its drone, the required grid points are "
        "matched against the working waypoints, and the plan is re-evaluated. Field area covered: share of the "
        "field area (obstacles excluded) inside squares of side g centred on the visited working waypoints, mean "
        "over the plans and smallest value of a plan.\n"
    )
    md.append(
        "| Result file | plans | sorties | sorties over range | largest range use | grid points required | "
        "grid points unvisited | working waypoints off the grid | plans with a cost mismatch | "
        "field area covered, mean (min) |"
    )
    md.append("|---" * 10 + "|")
    t16 = {}
    for name in [*sorted(by_file), "total"]:
        a = agg(audit["plans"] if name == "total" else by_file[name])
        md.append(
            f"| {name} | {a['plans']} | {a['sorties']} | {a['sorties_over_range']} | "
            f"{fmt_num(a['max_range_use_pct'], 1, '%')} | {a['grid_points_required']} | "
            f"{a['grid_points_unvisited']} | {a['non_grid_working_waypoints']} | {a['plans_with_cost_mismatch']} | "
            f"{fmt_num(a['area_covered_mean_pct'], 1, '%')} ({fmt_num(a['area_covered_min_pct'], 1, '%')}) |"
        )
        t16[name] = a
    md.append("")
    summary["plan_audit"] = t16


# --- Table 17: day-limit regime ---------------------------------------------
def table_17(md, summary, base):
    methods = ["rs", "ga", "sa", "ga_nn", "ga_exact", "cc"]
    rows = [(role, m, runs(base, role, m)) for role in DAY_LIMIT_ROLES for m in methods]
    rows = [row for row in rows if row[2]]
    if not rows:
        return
    md.append("## Table 17 — Day-limit regime: campaign duration and overtime of the best plans\n")
    md.append(
        "Durations are those of the best plans found by each method, not lower bounds; the minimum is the "
        "shortest duration among the seeds.\n"
    )
    md.append(
        "| Campaign | Method | duration, mean (h) | duration, min (h) | overtime penalty, mean ($) | "
        "penalty share of cost | plans above the soft limit | plans beyond the hard limit | duration, max (h) |"
    )
    md.append("|---" * 9 + "|")
    t17 = defaultdict(dict)
    for role, m, rr in rows:
        times = fin(rr, "time")
        pen = fin(rr, "penalty")
        share = mean(100.0 * r["final"]["penalty"] / r["best_fit"] for r in rr)
        above = sum(1 for r in rr if r["final"]["time"] > r["borderline_time"])
        md.append(
            f"| {role} | {METHOD_LABELS[m]} | {mean(times):.2f}{nmark(rr)} | {min(times):.2f} | {mean(pen):.1f} | "
            f"{share:.1f}% | {above}/{len(rr)} | {beyond(rr)}/{len(rr)} | {max(times):.2f} |"
        )
        t17[role][m] = {
            "duration_mean_h": mean(times),
            "duration_min_h": min(times),
            "penalty_mean": mean(pen),
            "penalty_share_pct": share,
            "plans_above_soft_limit": above,
            "plans_beyond_hard_limit": beyond(rr),
            "duration_max_h": max(times),
            "penalty_median": median(pen),
            "n": len(rr),
            "soft_limit_h": rr[0]["borderline_time"],
            "hard_limit_h": rr[0]["max_time"],
        }
    md.append("")
    summary["day_limit"] = t17


# --- Table 18: plans beyond the hard day limit --------------------------------
def table_18(md, summary, all_recs):
    groups = defaultdict(list)
    for r in all_recs:
        key = (
            r["role"],
            r["method"],
            r.get("ablation") or "full",
            r.get("variant", "base"),
            r["ngen"] * r["pop"],
            r.get("truck_speed"),
        )
        groups[key].append(r)
    total = len(all_recs)
    n_beyond = sum(beyond(rr) for rr in groups.values())
    rows = [(k, rr) for k, rr in groups.items() if beyond(rr)]
    order = {role: i for i, role in enumerate(N_BY_ROLE)}
    rows.sort(key=lambda kv: (order.get(kv[0][0], 99), kv[0][3] != "base", str(kv[0])))
    md.append("## Table 18 — Final plans beyond the hard day limit\n")
    md.append(
        f"{n_beyond} of the {total} final plans of the study exceed the hard day limit of their campaign, in "
        f"{len(rows)} of the {len(groups)} groups of runs (campaign, method, configuration, model variant, budget). "
        "A plan beyond the hard limit is a run in which the method did not find an acceptable plan within its "
        "budget; its cost is dominated by the exponential term of the penalty.\n"
    )
    md.append(
        "| Campaign | Method | Configuration | Model variant | Evaluations | plans beyond the hard limit | "
        "duration, min–max (h) | hard limit (h) |"
    )
    md.append("|---" * 8 + "|")
    out = []
    for (role, method, abl, variant, evals, speed), rr in rows:
        times = fin(rr, "time")
        config = ABL_LABELS.get(abl, abl) if abl not in ("full", "fixed_order") else "—"
        if speed:
            config = f"truck speed {speed:g} km/h"
        md.append(
            f"| {role} | {METHOD_LABELS.get(method, method)} | {config} | {VARIANT_LABELS.get(variant, variant)} | "
            f"{evals} | {beyond(rr)}/{len(rr)} | {min(times):.2f}–{max(times):.2f} | {rr[0]['max_time']:g} |"
        )
        out.append(
            {
                "role": role,
                "method": method,
                "ablation": abl,
                "variant": variant,
                "evaluations": evals,
                "truck_speed": speed,
                "beyond": beyond(rr),
                "n": len(rr),
                "duration_min_h": min(times),
                "duration_max_h": max(times),
                "hard_limit_h": rr[0]["max_time"],
            }
        )
    md.append("")
    by_role = defaultdict(int)
    for g in out:
        by_role[g["role"]] += g["beyond"]
    summary["beyond_hard_limit"] = {
        "plans": total,
        "beyond": n_beyond,
        "groups_total": len(groups),
        "groups": out,
        "by_role": dict(by_role),
    }


def main():
    global DRONE_NAMES, FIG_DIR
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=str(HERE), help="directory with the result files")
    ap.add_argument("--out-dir", default=str(EXP_DIR), help="directory for the tables, the summary and figures/")
    ap.add_argument("--audit", default=None, help="plan audit JSON (default: <out-dir>/plan_audit.json)")
    args = ap.parse_args()
    data_dir, out_dir = Path(args.data_dir), Path(args.out_dir)
    audit_path = Path(args.audit) if args.audit else out_dir / "plan_audit.json"
    FIG_DIR = out_dir / "figures"
    FIG_DIR.mkdir(parents=True, exist_ok=True)

    all_recs, info = load_all(data_dir)
    base = [r for r in all_recs if is_base(r)]
    DRONE_NAMES = resolve_drone_names(all_recs)
    print(f"loaded {len(all_recs)} result records ({len(base)} of the base model at the standard budget)")
    md = ["# Multi-Field Experiment Results (auto-generated)\n"]
    md.append(
        "Records used: "
        + ", ".join(f"{name} {n}" for name, n in info["files"].items())
        + f" ({len(base)} of the base model at the standard budget of {STANDARD_NGEN} generations)."
    )
    if info["legacy"]:
        legacy = ", ".join(f"{name} {n}" for name, n in info["legacy"].items())
        md.append(f"Ignored records of the first model version (no `variant` field): {legacy}.")
        print(f"  ignored legacy records: {legacy}")
    if info["unparsable"] or info["duplicates"]:
        md.append(f"Skipped {info['unparsable']} unparsable lines and {info['duplicates']} repeated jobs.")
    md.append("")
    summary = {"records": info}

    tsp = _read_json(data_dir / "exp_tsp.json") or {}
    ordr = _read_json(data_dir / "exp_ordering.json") or {}

    table_1(md, summary, base)
    table_2(md, summary, base)
    table_3(md, summary, base)
    table_4(md, summary, base)
    table_5(md, summary, base, tsp)
    table_6(md, summary, ordr)
    table_7(md, summary, base)
    table_8(md, summary, base)
    table_9(md, summary, base)
    table_10(md, summary, base)
    table_11(md, summary, all_recs, base)
    table_12(md, summary, all_recs, base)
    table_13(md, summary, base)
    table_14(md, summary, all_recs, base)
    table_15(md, summary, base)
    table_16(md, summary, audit_path)
    table_17(md, summary, base)
    extra = []  # the mutation-rate check is analysed by the paper scripts but belongs to the study
    mutrate = data_dir / "exp_mutrate.jsonl"
    if mutrate.exists():
        for line in mutrate.read_text(encoding="utf-8").splitlines():
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if "final" in rec and "error" not in rec:
                extra.append(rec)
    table_18(md, summary, all_recs + extra)

    make_figures(base, tsp, summary, all_recs)
    print(f"-> figures in {FIG_DIR}")

    (out_dir / "results_tables.md").write_text("\n".join(md).rstrip("\n") + "\n", encoding="utf-8")
    (out_dir / "results_summary.json").write_text(
        json.dumps(_clean(summary), indent=2, default=str) + "\n", encoding="utf-8"
    )
    print(f"-> {out_dir / 'results_tables.md'}")
    print(f"-> {out_dir / 'results_summary.json'}")


# --- Figures ---------------------------------------------------------------
def _curve_band(curves):
    length = min(len(c) for c in curves)
    arr = np.array([c[:length] for c in curves], dtype=float)
    return arr.mean(0), arr.std(0)


def make_figures(recs, tsp, summary=None, all_recs=None):
    """Statistical figures. `recs` are the base records; `all_recs` adds the budget study."""
    summary = summary if summary is not None else {}
    # Print-size figures for a two-column journal page: full width 7.16 in,
    # fonts 7.5-8.5 pt at print scale, 300 dpi, captions carry the titles.
    plt.rcParams.update(
        {
            "font.size": 8,
            "axes.titlesize": 8.5,
            "axes.labelsize": 8.5,
            "legend.fontsize": 7.5,
            "xtick.labelsize": 7.5,
            "ytick.labelsize": 7.5,
            "savefig.dpi": 300,
            "axes.titlelocation": "left",
        }
    )
    # Fig 1: GA vs RS convergence (best-so-far) for representative campaigns.
    # Median and range over the seeds: in the first generations of the large
    # campaigns the best plans still exceed the hard day limit, and a mean of
    # exponential penalties (or mean minus SD) says nothing. The axis is linear
    # and ends above the final costs; what lies beyond it is the penalty region.
    fig, axes = plt.subplots(1, 4, figsize=(7.16, 2.05))
    clipped = []
    for ax, role, letter in zip(axes.ravel(), ["C3line", "C5mixed", "C10grid", "C15scatter"], "abcd"):
        ga = [r["curve"] for r in runs(recs, role)]
        rs = [r["curve"] for r in runs(recs, role, "rs")]
        final, top, bottom = [], 0.0, math.inf
        for curves, label, color, ls in ((ga, "Joint GA", "C0", "-"), (rs, "Random search", "C3", "--")):
            if not curves:
                continue
            length = min(len(c) for c in curves)
            arr = np.array([c[:length] for c in curves], dtype=float)
            mid, low, high = np.median(arr, 0), arr.min(0), arr.max(0)
            x = np.arange(1, length + 1)
            ax.plot(x, mid, label=label, color=color, ls=ls)
            ax.fill_between(x, low, high, alpha=0.2, color=color)
            final.append(float(high[-1]))
            top = max(top, float(high.max()))
            bottom = min(bottom, float(low.min()))
        ax.set_title(f"({letter}) {disp(role)}, N = {N_BY_ROLE[role]}", fontsize=7.5)
        ax.set_xlabel("Generation")
        if letter == "a":
            ax.set_ylabel("Best-so-far cost, $")
        if final and top > 1.6 * max(final):
            cap = 1.6 * max(final)
            ax.set_ylim(bottom - 0.04 * (cap - bottom), cap)
            clipped.append(role)
        if letter == "a" and (ga or rs):
            ax.legend(fontsize=7)
    summary.setdefault("figures", {})["convergence"] = {"clipped_panels": clipped}
    fig.tight_layout(w_pad=0.6)
    fig.savefig(FIG_DIR / "fig1_convergence.png")
    plt.close(fig)

    # Fig 2: Ablation bars (Δ% vs full)
    abl_roles = ABL_ROLES
    fig, ax = plt.subplots(figsize=(7.16, 2.4))
    width = 0.18
    xs = np.arange(len(abl_roles))
    for k, abl in enumerate(ABLATIONS):
        deltas = []
        for role in abl_roles:
            full = runs(recs, role)
            ab = runs(recs, role, ablation=abl)
            # the same value as in Table 2: difference of the medians where the hard day limit is exceeded
            deltas.append(rel_change(ab, full)[0] if (ab and full) else 0)
        # clip extreme bars so the small deltas stay readable; annotate true value
        y_cap = 12.0
        shown = [min(d, y_cap) for d in deltas]
        bars = ax.bar(xs + (k - 1.5) * width, shown, width, label=ABL_LABELS.get(abl, abl))
        for bar, d in zip(bars, deltas):
            if d > y_cap:
                ax.annotate(
                    f"+{d:.0f}%",
                    (bar.get_x() + bar.get_width() / 2, y_cap),
                    ha="center",
                    va="bottom",
                    fontsize=7,
                )
    ax.axhline(0, color="k", lw=0.8)
    ax.set_ylim(-8, 14)
    ax.set_xticks(xs)
    ax.set_xticklabels([disp(r) for r in abl_roles])
    ax.set_ylabel("Cost change vs. full GA, %")
    ax.legend(ncol=2, loc="upper left")
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig2_ablation.png")
    plt.close(fig)

    # Fig 3: Scaling — wall time per run vs N (labeled scatter; cost is not
    # comparable across campaigns of different total area, so it is not plotted)
    pts = []
    for role in MAIN_ROLES:
        ga = runs(recs, role)
        if ga:
            pts.append((role, N_BY_ROLE[role], mean(r["wall_s"] for r in ga)))
    if pts:
        fig, ax = plt.subplots(figsize=(7, 4.5))
        ax.scatter([p[1] for p in pts], [p[2] for p in pts], color="C0", zorder=3)
        for role, n, w in pts:
            ax.annotate(disp(role), (n, w), textcoords="offset points", xytext=(6, 4), fontsize=9)
        ax.set_xlabel("number of fields N")
        ax.set_ylabel("wall time per GA run (s)")
        ax.set_title("Runtime scaling with number of fields")
        ax.grid(alpha=0.3)
        fig.tight_layout()
        fig.savefig(FIG_DIR / "fig3_scaling.png", dpi=130)
        plt.close(fig)

    # Fig 4: Transit-speed sensitivity. Left: C5mixed cost tracks the transit
    # share. Right: the GA's ordering quality vs the cost of transit -- when
    # transit is cheap the fitness gradient on the order gene vanishes and the
    # GA leaves ordering unoptimized (order-gap grows).
    def _sweep(role):
        sx, sy_fit, sy_tr, sy_gap = [], [], [], []
        for ts_key, speed in [(20.0, 20), (None, 40), (60.0, 60), (80.0, 80)]:
            rr = runs(recs, role, speed=ts_key)
            if not rr:
                continue
            sx.append(speed)
            # as in Table 4: the median where some plans lie beyond the hard day limit
            sy_fit.append(mean(fits(rr)) if all_inside(rr) else median(fits(rr)))
            sy_tr.append(mean(fin(rr, "transit_time")))
            sy_gap.append(mean_gap(role, rr))
        return sx, sy_fit, sy_tr, sy_gap

    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(7.16, 2.4))
    sx, sy_fit, sy_tr, _ = _sweep("C5mixed")
    if sx:
        (l1,) = ax.plot(sx, sy_fit, "o-", color="C0", label="Campaign cost, $ (left axis)")
        ax.set_xlabel("Truck speed, km/h")
        ax.set_ylabel("Campaign cost, $", color="C0")
        axb = ax.twinx()
        (l2,) = axb.plot(sx, sy_tr, "s--", color="C3", label="Transit time, h (right axis)")
        axb.set_ylabel("Transit time, h", color="C3")
        ax.legend(handles=[l1, l2])
        ax.set_title("(a) C5-mixed: cost and transit time")
    plotted = False
    for role, marker in [("C5mixed", "o"), ("C10grid", "s")]:
        sx, _, _, sy_gap = _sweep(role)
        if sx:
            ax2.plot(sx, sy_gap, marker + "-", label=disp(role))
            plotted = True
    ax2.set_xlabel("Truck speed, km/h")
    ax2.set_ylabel("Order gap vs. exact optimum, %")
    ax2.set_title("(b) Order gap of the evolved tour")
    if plotted:
        ax2.legend()
    ax2.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig4_transit.png")
    plt.close(fig)

    # Fig 5: TSP operator gap bar chart (C10grid and C15scatter side by side)
    if tsp and "C10grid" in tsp:
        keys = [f"{c}_{m}" for c in ["ox", "pmx", "cx"] for m in ["swap", "insert", "inversion"]] + ["rk"]
        panels = [r for r in ["C10grid", "C15scatter"] if r in tsp]
        fig, axes = plt.subplots(1, len(panels), figsize=(7.16, 2.5), squeeze=False)
        for ax, role, letter in zip(axes[0], panels, "ab"):
            ops = tsp[role]["ops"]
            ks = [k for k in keys if k in ops]
            gaps = [ops[k]["mean_gap_pct"] for k in ks]
            errs = [ops[k]["std_gap_pct"] for k in ks]
            colors = ["C3" if k == "rk" else "C0" if "swap" in k else "C1" if "insert" in k else "C2" for k in ks]
            ax.bar([op_label(k) for k in ks], gaps, yerr=errs, color=colors, capsize=2)
            ax.set_ylabel("Mean gap vs. optimum, %")
            ax.set_title(f"({letter}) {disp(role)}, N = {tsp[role]['n']}")
            ax.tick_params(axis="x", rotation=45)
        fig.tight_layout()
        fig.savefig(FIG_DIR / "fig5_tsp_operators.png")
        plt.close(fig)

    # Fig 7: fleet composition per campaign (stacked flight shares, canonical GA)
    roles_f = [role for role in MAIN_ROLES if any(r["final"].get("drone_usage") for r in runs(recs, role))]
    if roles_f:
        dkeys = list(DRONE_NAMES)
        bottoms = np.zeros(len(roles_f))
        fig, ax = plt.subplots(figsize=(7.16, 2.4), layout="constrained")
        for k in dkeys:
            vals = []
            for role in roles_f:
                share = []
                for r in runs(recs, role):
                    du = r["final"].get("drone_usage")
                    if not du:
                        continue
                    tot = sum(v[0] for v in du.values()) or 1
                    share.append(100.0 * du.get(k, [0, 0])[0] / tot)
                vals.append(mean(share))
            ax.bar([disp(r) for r in roles_f], vals, bottom=bottoms, label=DRONE_NAMES[k])
            bottoms += np.array(vals)
        ax.set_ylabel("Share of flights, %")
        ax.set_ylim(0, 100)
        ax.tick_params(axis="x", rotation=30)
        fig.legend(loc="outside lower center", ncol=5)
        fig.savefig(FIG_DIR / "fig7_fleet.png")
        plt.close(fig)

    # Fig 6: two-stage planner vs joint GA — (a) campaign cost (drives the
    # recommendation), (b) order-gap mechanism. Roles sorted by N so the
    # "ties at N=5, wins at N>=10" pattern reads left to right. Asterisks are
    # the Holm-adjusted ones of Table 7.
    nn_summary = summary.get("nn_hybrid", {})
    roles = sorted((r for r in NN_ROLES if r in nn_summary), key=lambda x: (N_BY_ROLE.get(x, 99), x))
    if roles:
        cost_d = [nn_summary[r]["dcost_pct"] for r in roles]
        cost_sig = [sig(nn_summary[r]["p_holm"]) for r in roles]
        ga_gaps = [nn_summary[r]["ga_order_gap"] for r in roles]
        nn_gaps = [nn_summary[r]["nn_order_gap"] for r in roles]
        ga_gaps = [0 if g != g else g for g in ga_gaps]
        nn_gaps = [0 if g != g else g for g in nn_gaps]
        xs = np.arange(len(roles))
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.16, 2.4))
        bars = ax1.bar(xs, cost_d, 0.55, color=["C2" if d < 0 else "C3" for d in cost_d])
        for bar, d, s in zip(bars, cost_d, cost_sig):
            ax1.annotate(
                s,
                (bar.get_x() + bar.get_width() / 2, d + (0.15 if d >= 0 else -0.15)),
                ha="center",
                va="bottom" if d >= 0 else "top",
                fontsize=7,
            )
        ax1.axhline(0, color="k", lw=0.8)
        ax1.set_ylim(min(cost_d) - 2, max(cost_d) + 2)
        ax1.set_xticks(xs)
        ax1.set_xticklabels([disp(r) for r in roles], rotation=20)
        ax1.set_ylabel("Cost change vs. joint GA, %")
        ax1.set_title("(a) Campaign cost, two-stage vs. joint GA")
        ax2.bar(xs - 0.2, ga_gaps, 0.4, label="Joint GA", color="C0")
        ax2.bar(xs + 0.2, nn_gaps, 0.4, label="Two-stage planner", color="C2")
        ax2.set_xticks(xs)
        ax2.set_xticklabels([disp(r) for r in roles], rotation=20)
        ax2.set_ylabel("Order gap vs. exact optimum, %")
        ax2.set_title("(b) Quality of the visit order")
        ax2.legend()
        fig.tight_layout()
        fig.savefig(FIG_DIR / "fig6_nn_hybrid.png")
        plt.close(fig)

    if all_recs is not None:
        info = fig_budget(all_recs)
        if info is not None:
            summary.setdefault("figures", {})["budget"] = info
    fig_methods(recs)


def fig_budget(all_recs):
    """Fig 10: best-so-far cost versus evaluations for the budget and scale study."""
    plain = [r for r in all_recs if r.get("variant", "base") == "base"]
    roles = [role for role in BUDGET_ROLES if any(r["role"] == role and r["ngen"] == LONG_NGEN for r in plain)]
    if not roles:
        return
    styles = [
        ("ga", "C0", "-", "Joint GA"),
        ("ga_exact", "C2", "--", "Two-stage (exact tour)"),
        ("cc", "C1", "-.", "Decomposed"),
    ]
    first_shown = 500  # evaluations; the very first generations are dominated by penalties
    bound_roles, rs_roles = [], []
    fig, axes = plt.subplots(2, 2, figsize=(7.16, 4.9), layout="constrained")
    legend = {}
    for ax, role, letter in zip(axes.ravel(), BUDGET_ROLES, "abcd"):
        if role not in roles:
            ax.axis("off")
            continue
        # A panel is limit-bound if some best-so-far plan shown in it lies beyond
        # the hard day limit. Its costs then span orders of magnitude (exponential
        # penalty), so it shows the median and the range over the seeds on a
        # logarithmic axis instead of mean ± SD.
        shown_from = first_shown // 50

        def beyond(r, shown_from=shown_from):
            tc = r.get("time_curve")
            if tc:
                return any(t > r["max_time"] for t in tc[shown_from - 1 :])
            return r["final"]["time"] > r["max_time"]

        panel_runs = [r for m in ("ga", "ga_exact", "cc") for r in runs(plain, role, m) if r["ngen"] == LONG_NGEN]
        panel_runs += [r for r in runs(plain, role, "sa") if r["ngen"] * r["pop"] in BUDGETS]
        bound = any(beyond(r) for r in panel_runs)
        # the random search is a single marker: it is drawn as median and range
        # where some of its plans lie beyond the limit, also in a mean ± SD panel
        rs_bound = any(beyond(r) for r in runs(plain, role, "rs") if r["ngen"] * r["pop"] == 2000)
        if bound:
            bound_roles.append(role)
        if rs_bound:
            rs_roles.append(role)
        lo, hi = math.inf, 0.0
        for method, color, ls, label in styles:
            rr = [r for r in runs(plain, role, method) if r["ngen"] == LONG_NGEN]
            if not rr:
                continue
            length = min(len(r["curve"]) for r in rr)
            arr = np.array([r["curve"][:length] for r in rr], dtype=float)
            x = rr[0]["pop"] * np.arange(1, length + 1)
            keep = x >= first_shown
            if bound:
                mid, low, high = np.median(arr, 0), arr.min(0), arr.max(0)
            else:
                mid = arr.mean(0)
                low, high = mid - arr.std(0), mid + arr.std(0)
            ax.plot(x[keep], mid[keep], color=color, ls=ls, label=label)
            ax.fill_between(x[keep], low[keep], high[keep], color=color, alpha=0.18)
            lo, hi = min(lo, float(low[keep].min())), max(hi, float(high[keep].max()))

        def point(vals, bound=bound, force=False):
            if bound or force:
                m = float(np.median(vals))
                return m, [[m - min(vals)], [max(vals) - m]]
            return mean(vals), [[ssd(vals)], [ssd(vals)]]

        first_sa = True
        for bud in BUDGETS:
            vals = budget_values(plain, role, "sa", bud)
            if not vals:
                continue
            m, err = point(vals)
            ax.errorbar(
                [bud], [m], yerr=err, fmt="D", color="C4", ms=3.5, capsize=2, lw=0.8,
                label="Simulated annealing" if first_sa else None,
            )  # fmt: skip
            first_sa = False
            lo, hi = min(lo, m - err[0][0]), max(hi, m + err[1][0])
        rs = budget_values(plain, role, "rs", 2000)
        if rs:
            m, err = point(rs, force=rs_bound)
            ax.errorbar([2000], [m], yerr=err, fmt="x", color="C3", ms=5, capsize=2, label="Random search")
            lo, hi = min(lo, m - err[0][0]), max(hi, m + err[1][0])
        ax.set_xscale("log")
        ax.set_xticks([500, 1000, 2000, 4000, 8000])
        ax.set_xticklabels(["500", "1000", "2000", "4000", "8000"])
        ax.minorticks_off()
        ax.set_xlim(first_shown * 0.9, BUDGETS[-1] * 1.12)
        if bound or (lo > 0 and hi / lo > 20):
            ax.set_yscale("log")
        ax.grid(alpha=0.3)
        ax.set_title(f"({letter}) {disp(role)}, N = {n_of(role)}" + (" (median, range)" if bound else ""))
        if letter in "cd":
            ax.set_xlabel("Evaluations")
        if letter in "ac":
            ax.set_ylabel("Best-so-far cost, $")
        for handle, label in zip(*ax.get_legend_handles_labels()):
            legend.setdefault(label, handle)
    fig.legend(legend.values(), legend.keys(), loc="outside lower center", ncol=5)
    fig.savefig(FIG_DIR / "fig10_budget.png")
    plt.close(fig)
    return {"median_panels": bound_roles, "rs_median_panels": rs_roles, "first_shown": first_shown}


def fig_methods(recs):
    """Fig 11: cost of every method relative to the joint GA at the standard budget."""
    methods = [
        ("rs", "Random search", "C3"),
        ("sa", "Simulated annealing", "C4"),
        ("ga_exact", "Two-stage (exact tour)", "C2"),
        ("cc", "Decomposed", "C1"),
    ]
    roles = [
        role for role in MAIN_ROLES if runs(recs, role) and any(runs(recs, role, m) for m, _, _ in methods if m != "rs")
    ]
    if not roles:
        return
    fig, ax = plt.subplots(figsize=(7.16, 2.6))
    width = 0.2
    xs = np.arange(len(roles))
    for k, (method, label, color) in enumerate(methods):
        vals = [rel_change(runs(recs, role, method), runs(recs, role))[0] for role in roles]
        vals = [0.0 if v != v else v for v in vals]
        ax.bar(xs + (k - 1.5) * width, vals, width, label=label, color=color)
    ax.axhline(0, color="k", lw=0.8)
    ax.set_xticks(xs)
    ax.set_xticklabels([disp(r) for r in roles], rotation=30)
    ax.set_ylabel("Cost relative to joint GA, %")
    ax.legend(ncol=4, loc="upper left")
    lo, hi = ax.get_ylim()
    ax.set_ylim(lo, hi + 0.18 * (hi - lo))
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig11_methods.png")
    plt.close(fig)


if __name__ == "__main__":
    main()
