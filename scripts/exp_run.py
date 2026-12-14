"""Multi-field experiment harness.

Runs a deduplicated matrix of optimization jobs against the campaigns created
by exp_campaigns.py and its companions. Each job is one serial run of one
method; jobs are parallelised across processes (one run per core).

Methods (job["method"]):
  ga        joint GA over the whole chromosome (Algorithm 1 of the paper)
  rs        random search, same generator and budget
  sa        simulated annealing on the joint encoding, same budget
  ga_nn     two-stage planner, nearest-neighbour tour in stage one
  ga_exact  two-stage planner, exact tour in stage one
  cc        decomposed planner: exact tour, then one GA subpopulation per
            field, coupled through the campaign cost (cooperative coevolution)

Budget: one evaluation is one costing of a complete campaign plan, i.e. one
route construction per field. Every method spends exactly ngen * pop
evaluations (the decomposed planner spends ngen * pop route constructions on
every field, which is the same amount of work). The best plan ever evaluated is
reported together with a best-so-far curve sampled every `pop` evaluations.

The RNG is seeded per job from its full identity, so runs are reproducible and
no two configurations share random numbers.

Blocks of the job matrix (--block): main, roadside, exact, baselines, budget,
sens, real. Output: one JSON object per line in --out, appended as jobs finish.

Run:
    venv39\\Scripts\\python.exe scripts/exp_run.py --ngen 40 --pop 50 --seeds 8 --workers 14 --nn_seed
    venv39\\Scripts\\python.exe scripts/exp_run.py --smoke   # tiny sanity run
"""

import argparse
import contextlib
import copy
import io
import json
import math
import os
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "swarmown.settings")
import django

django.setup()

from concurrent.futures import ProcessPoolExecutor, as_completed  # noqa: E402

from pyproj import Transformer  # noqa: E402

from scripts.ga_multi_common import (  # noqa: E402
    campaign_cost,
    clear_field_cache,
    evaluate_multi_individual,
    field_components,
    generate_multi_individual,
    mutate_multi,
    route_field,
    setup_multi_toolbox,
    transit_km_matrix,
)

MANIFEST = json.loads((Path(__file__).resolve().parent / "exp_manifest.json").read_text(encoding="utf-8"))

# Per-worker caches (populated lazily in each process).
_TRANSFORMER = None
_CAMPAIGN_CACHE = {}
_NN_CACHE = {}


# Optional per-job overrides of the model (sensitivity variants); None keeps
# the value stored with the campaign or the default of the model.
PARAM_NAMES = (
    "grid_step",
    "grid_layout",
    "setup_time",
    "crew_model",
    "wear_scale",
    "hourly_price",
    "start_price",
    "truck_km_price",
)


class _Args:
    """Lightweight stand-in for the argparse namespace evaluate_* expects."""

    def __init__(self, max_working_speed, borderline_time, max_time, truck_speed, mutation_chance, params=None):
        self.max_working_speed = max_working_speed
        self.borderline_time = borderline_time
        self.max_time = max_time
        self.truck_speed = truck_speed
        self.mutation_chance = mutation_chance
        for name in PARAM_NAMES:
            setattr(self, name, None)
        for name, value in (params or {}).items():
            setattr(self, name, value)


def _transformer():
    global _TRANSFORMER
    if _TRANSFORMER is None:
        _TRANSFORMER = Transformer.from_crs("epsg:4087", "epsg:4326", always_xy=True)
    return _TRANSFORMER


def _campaign(cid):
    if cid not in _CAMPAIGN_CACHE:
        from scripts.ga_multi_common import load_campaign

        _CAMPAIGN_CACHE[cid] = load_campaign(cid)
    return _CAMPAIGN_CACHE[cid]


def _components(res):
    # Coerce numpy scalars to native Python types for JSON.
    distance, t, drone_price, salary, penalty, starts, transit, grid_total, grid_missed, drone_usage, extra = res
    return {
        "distance": round(float(distance), 4),
        "time": round(float(t), 4),
        "drone_price": round(float(drone_price), 4),
        "salary": round(float(salary), 4),
        "penalty": round(float(penalty), 4),
        "starts": int(starts),
        "transit_time": round(float(transit), 4),
        "grid_total": int(grid_total),
        "grid_missed": int(grid_missed),
        "covered_ok": bool(grid_missed == 0),
        "drone_usage": {str(k): [int(v[0]), round(float(v[1]), 4)] for k, v in drone_usage.items()},
        "truck_km": round(float(extra["truck_km"]), 4),
        "infield_h": round(float(extra["infield_h"]), 4),
        "time_parallel": round(float(extra["time_parallel"]), 4),
        "max_range_use": round(float(extra["max_range_use"]), 6),
    }


# Duration (h) of the best-so-far plan at every point of the cost curve of the
# run in progress; run_one stores it as time_curve, so the records show at which
# budget a method first finds a plan inside the hard day limit.
_TIME_CURVE = []


def _nn_order_for(cd):
    """Nearest-neighbour field order from the transit matrix (cached)."""
    cid = cd["campaign"].id
    if cid not in _NN_CACHE:
        from scripts.exp_ordering import nn_order, transit_matrix

        _NN_CACHE[cid] = nn_order(transit_matrix(cd))
    return _NN_CACHE[cid]


_EXACT_CACHE = {}


def _exact_order_for(cd):
    """Minimum-transit field order: Held-Karp, or the MILP beyond N = 15 (cached)."""
    cid = cd["campaign"].id
    if cid not in _EXACT_CACHE:
        from scripts.exp_ordering import exact_order, transit_matrix

        _EXACT_CACHE[cid] = exact_order(transit_matrix(cd))[1]
    return _EXACT_CACHE[cid]


def _run_ga(cd, args, crossover, mutation, ablation, ngen, pop, seed_order=None):
    from deap import algorithms

    tr = _transformer()

    def ev(ind):
        return evaluate_multi_individual(ind, cd, args, tr)

    def mut(ind):
        return mutate_multi(
            ind,
            cd["num_drones"],
            cd["num_fields"],
            args.mutation_chance,
            order_mutation=mutation,
            ablation=ablation,
        )

    # setup_multi_toolbox registers scoop's futures.map; force serial map.
    with contextlib.redirect_stdout(io.StringIO()):
        tb = setup_multi_toolbox(
            cd["num_fields"], cd["num_drones"], ev, mut, crossover_type=crossover, ablation=ablation
        )
    tb.register("map", map)

    population = tb.population(n=pop)
    if seed_order is not None:
        # Initialise every individual's order gene with the nearest-neighbour
        # tour. Callers pair this with ablation="fixed_order" so the order stays
        # frozen at the NN tour and the budget goes to the coverage parameters.
        for ind in population:
            ind[0] = list(seed_order)
    best_fit = math.inf
    best_ind = None
    best_res = None
    curve = []

    def score(ind):
        nonlocal best_fit, best_ind, best_res
        res = ev(ind)
        total = res[2] + res[3] + res[4]
        ind.fitness.values = (total,)
        if total < best_fit:
            best_fit = total
            best_ind = tb.clone(ind)
            best_res = res

    # (mu + lambda) evolution with survivor selection over parents+offspring:
    # the legacy comma scheme (select over offspring only, mutpb=1, no elitism)
    # loses its best individual almost every generation and stalls. Evaluating
    # the initial population counts toward the budget, so the total number of
    # evaluations is exactly ngen*pop -- identical to random search.
    for ind in population:
        score(ind)
    curve.append(best_fit)
    _TIME_CURVE.append(float(best_res[1]))
    for _gen in range(ngen - 1):
        offspring = algorithms.varAnd(population, tb, cxpb=0.5, mutpb=1)
        for ind in offspring:
            score(ind)
        population = tb.select(population + offspring, k=len(population))
        curve.append(best_fit)
        _TIME_CURVE.append(float(best_res[1]))
    return best_fit, curve, best_ind, best_res, ngen * pop


def _run_rs(cd, args, ngen, pop):
    tr = _transformer()
    budget = ngen * pop
    best_fit = math.inf
    best_ind = None
    best_res = None
    curve = []
    for i in range(budget):
        ind = generate_multi_individual(cd["num_fields"], cd["num_drones"])
        res = evaluate_multi_individual(ind, cd, args, tr)
        total = res[2] + res[3] + res[4]
        if total < best_fit:
            best_fit = total
            best_ind = ind
            best_res = res
        if (i + 1) % pop == 0:
            curve.append(best_fit)
            _TIME_CURVE.append(float(best_res[1]))
    return best_fit, curve, best_ind, best_res, budget


def _run_sa(cd, args, ngen, pop):
    """Simulated annealing on the joint encoding at the budget of the GA.

    The first `pop` evaluations are random plans (as in the first GA
    generation) and the search continues from the best of them. A neighbour is
    produced by the mutation operator of the GA with the per-gene probability
    set to one expected change per move. A worse neighbour is accepted with
    probability exp(-d / temp), where d is the relative cost increase and temp
    falls geometrically from 2e-2 to 2e-4 over the remaining budget.
    """
    tr = _transformer()
    n_fields, n_drones = cd["num_fields"], cd["num_drones"]
    budget = ngen * pop
    rate = 1.0 / (4 * n_fields + 1)
    temp_start, temp_end = 2e-2, 2e-4

    def total(res):
        return res[2] + res[3] + res[4]

    best_fit, best_ind, best_res = math.inf, None, None
    curve = []
    for _ in range(pop):
        ind = generate_multi_individual(n_fields, n_drones)
        res = evaluate_multi_individual(ind, cd, args, tr)
        if total(res) < best_fit:
            best_fit, best_ind, best_res = total(res), ind, res
    curve.append(best_fit)
    _TIME_CURVE.append(float(best_res[1]))
    cur, cur_fit = copy.deepcopy(best_ind), best_fit
    steps = budget - pop
    for i in range(steps):
        temp = temp_start * (temp_end / temp_start) ** (i / max(steps - 1, 1))
        cand = copy.deepcopy(cur)
        for _try in range(20):
            mutate_multi(cand, n_drones, n_fields, rate, order_mutation="inversion")
            if cand != cur:
                break
        res = evaluate_multi_individual(cand, cd, args, tr)
        fit = total(res)
        if fit <= cur_fit or random.random() < math.exp(-((fit - cur_fit) / cur_fit) / temp):
            cur, cur_fit = cand, fit
            if fit < best_fit:
                best_fit, best_ind, best_res = fit, copy.deepcopy(cand), res
        if (i + 1) % pop == 0:
            curve.append(best_fit)
            _TIME_CURVE.append(float(best_res[1]))
    return best_fit, curve, best_ind, best_res, budget


# Per-gene mutation probability of the decomposed planner: a field block has
# four genes, so 1/4 gives one expected change per offspring.
CC_MUTATION_CHANCE = 0.25


def _run_cc(cd, args, ngen, pop, order):
    """Decomposed planner: fixed tour, one GA subpopulation per field.

    For a fixed tour the campaign cost depends on a field only through its
    wear, its number of launches and its makespan, so the fields are coupled
    only through the overtime term of the campaign duration. Every field
    evolves its own population of (direction, corner, drone sequence, stops)
    blocks with the variation and survivor selection of Algorithm 1. A block is
    scored by the cost of the whole campaign in which the other fields use
    their current best blocks (cooperative coevolution); these collaborators
    are updated field by field, so the cost of the assembled plan never
    increases. One generation constructs `pop` routes per field, which is the
    work of `pop` campaign evaluations.
    """
    tr = _transformer()
    campaign = cd["campaign"]
    n_fields, n_drones = cd["num_fields"], cd["num_drones"]
    truck_speed = args.truck_speed or campaign.truck_speed_kmh
    km = transit_km_matrix(cd)
    transit_km = sum(km[order[i]][order[i + 1]] for i in range(n_fields - 1))
    transit_h = transit_km / truck_speed

    def new_block():
        g = generate_multi_individual(1, n_drones)
        return [g[1][0], g[2][0], g[3][0], g[4][0]]

    def components(f, block):
        raw = route_field(cd, f, block[0], block[1], block[2], block[3], args, tr)
        makespan, wear, launches, _length, truck_km, _parallel, _use = field_components(raw, args, truck_speed)
        return (makespan, wear, launches, truck_km, raw["grid_total"], raw["grid_missed"])

    def plan_cost(parts):
        if sum(c[2] for c in parts) == 0:
            return 1_000_000.0
        _duration, wear, crew, penalty = campaign_cost(
            sum(c[1] for c in parts),
            sum(c[2] for c in parts),
            sum(c[0] for c in parts),
            transit_h,
            transit_km + sum(c[3] for c in parts),
            sum(c[4] for c in parts),
            sum(c[5] for c in parts),
            campaign,
            args,
        )
        return wear + crew + penalty

    def plan_duration(parts):
        return campaign_cost(
            sum(c[1] for c in parts),
            sum(c[2] for c in parts),
            sum(c[0] for c in parts),
            transit_h,
            transit_km + sum(c[3] for c in parts),
            sum(c[4] for c in parts),
            sum(c[5] for c in parts),
            campaign,
            args,
        )[0]

    def vary(blocks):
        children = [copy.deepcopy(b) for b in blocks]
        for i in range(1, len(children), 2):
            if random.random() < 0.5:
                for g in range(4):
                    if random.random() < 0.5:
                        children[i - 1][g], children[i][g] = children[i][g], children[i - 1][g]
        out = []
        for b in children:
            ind = [[0], [b[0]], [b[1]], [b[2]], [b[3]]]
            mutate_multi(ind, n_drones, 1, CC_MUTATION_CHANCE, ablation="fixed_order")
            out.append([ind[1][0], ind[2][0], ind[3][0], ind[4][0]])
        return out

    pops = [[new_block() for _ in range(pop)] for _ in range(n_fields)]
    comps = [[components(f, b) for b in pops[f]] for f in range(n_fields)]

    # First collaborators: the best block of every field under the separable
    # part of the cost (wear, launches and regular crew time).
    hourly = args.hourly_price if args.hourly_price is not None else campaign.hourly_price
    launch = args.start_price if args.start_price is not None else campaign.start_price
    wear_scale = args.wear_scale if args.wear_scale is not None else 1.0

    def proxy(c):
        return wear_scale * c[1] + launch * c[2] + hourly * c[0] + (1_000_000.0 if c[5] or c[2] == 0 else 0.0)

    best_block, best_comp = [], []
    for f in range(n_fields):
        i = min(range(pop), key=lambda k: proxy(comps[f][k]))
        best_block.append(copy.deepcopy(pops[f][i]))
        best_comp.append(comps[f][i])

    def score(f, c):
        parts = list(best_comp)
        parts[f] = c
        return plan_cost(parts)

    def refresh(f, blocks, cs):
        fits = [score(f, c) for c in cs]
        i = min(range(len(fits)), key=fits.__getitem__)
        if fits[i] < plan_cost(best_comp):
            best_block[f] = copy.deepcopy(blocks[i])
            best_comp[f] = cs[i]
        return fits

    for f in range(n_fields):
        refresh(f, pops[f], comps[f])
    curve = [plan_cost(best_comp)]
    _TIME_CURVE.append(float(plan_duration(best_comp)))
    for _gen in range(ngen - 1):
        for f in range(n_fields):
            children = vary(pops[f])
            child_comps = [components(f, b) for b in children]
            blocks = pops[f] + children
            cs = comps[f] + child_comps
            fits = refresh(f, blocks, cs)
            nxt, nxt_c = [], []
            for _ in range(pop):
                a, b, c = (random.randrange(len(blocks)) for _ in range(3))
                w = min((a, b, c), key=fits.__getitem__)
                nxt.append(copy.deepcopy(blocks[w]))
                nxt_c.append(cs[w])
            pops[f], comps[f] = nxt, nxt_c
        curve.append(plan_cost(best_comp))
        _TIME_CURVE.append(float(plan_duration(best_comp)))

    best_ind = [
        list(order),
        [b[0] for b in best_block],
        [b[1] for b in best_block],
        [list(b[2]) for b in best_block],
        [list(b[3]) for b in best_block],
    ]
    best_res = evaluate_multi_individual(best_ind, cd, args, tr)
    best_fit = best_res[2] + best_res[3] + best_res[4]
    return best_fit, curve, best_ind, best_res, ngen * pop


def run_one(job):
    """Execute a single job. Returns a result dict (picklable).

    The RNG is seeded with the full job identity (not just the seed index), so
    e.g. GA seed 0 and RS seed 0 consume independent random streams — otherwise
    the GA's initial population and RS's first `pop` samples would be identical
    (common random numbers), undermining the independence assumption of the
    Mann-Whitney comparison. The number of generations is not part of the
    identity, so a longer run repeats a shorter one and then continues it.
    """
    variant = job.get("variant", "base")
    random.seed(
        f"{job['role']}|{job['method']}|{job['crossover']}|{job['mutation']}"
        f"|{job['ablation']}|{job.get('truck_speed')}|{job['seed']}" + ("" if variant == "base" else f"|{variant}")
    )
    clear_field_cache()
    cd = _campaign(job["campaign_id"])
    args = _Args(
        max_working_speed=job["max_working_speed"],
        borderline_time=job["borderline_time"],
        max_time=job["max_time"],
        truck_speed=job.get("truck_speed"),
        mutation_chance=job["mutation_chance"],
        params=job.get("params"),
    )
    _TIME_CURVE.clear()
    t0 = time.time()
    cpu0 = time.process_time()
    if job["method"] == "rs":
        best_fit, curve, best_ind, best_res, n_evals = _run_rs(cd, args, job["ngen"], job["pop"])
    elif job["method"] == "sa":
        best_fit, curve, best_ind, best_res, n_evals = _run_sa(cd, args, job["ngen"], job["pop"])
    elif job["method"] == "cc":
        best_fit, curve, best_ind, best_res, n_evals = _run_cc(cd, args, job["ngen"], job["pop"], _exact_order_for(cd))
    else:
        if job["method"] == "ga_nn":
            # Two-stage planner: freeze the order gene at the nearest-neighbour
            # tour and spend the whole GA budget on the coverage parameters.
            seed_order = _nn_order_for(cd)
            ablation = "fixed_order"
        elif job["method"] == "ga_exact":
            # Two-stage variant with the exact tour in stage one.
            seed_order = _exact_order_for(cd)
            ablation = "fixed_order"
        else:
            seed_order = None
            ablation = job["ablation"]
        best_fit, curve, best_ind, best_res, n_evals = _run_ga(
            cd,
            args,
            job["crossover"],
            job["mutation"],
            ablation,
            job["ngen"],
            job["pop"],
            seed_order=seed_order,
        )
    wall = time.time() - t0
    cpu = time.process_time() - cpu0

    rec = dict(job)
    rec["n_evals"] = n_evals
    rec["wall_s"] = round(wall, 2)
    # processor time of this single-threaded run: unlike wall_s it does not grow
    # when the machine is suspended or the worker waits for a core
    rec["cpu_s"] = round(cpu, 2)
    rec["best_fit"] = round(float(best_fit), 4)
    rec["curve"] = [round(float(c), 3) for c in curve]
    rec["time_curve"] = [round(t, 3) for t in _TIME_CURVE]
    rec["final"] = _components(best_res)
    if best_ind is not None:
        from scripts.ga_multi_common import decode_order

        rec["best_order"] = [int(x) for x in decode_order(best_ind[0])]
        # Genes are stored at full precision, so that re-evaluating the stored
        # plan reproduces the recorded cost exactly (exp_verify_plans.py).
        rec["best_ind"] = {
            "order_gene": [float(x) for x in best_ind[0]]
            if best_ind[0] and isinstance(best_ind[0][0], float)
            else [int(x) for x in best_ind[0]],
            "directions": [float(d) for d in best_ind[1]],
            "starts": list(best_ind[2]),
            "drones": [[int(i) for i in dl] for dl in best_ind[3]],
            "car_points": [[float(c) for c in cp] for cp in best_ind[4]],
        }
    else:
        rec["best_order"] = None
        rec["best_ind"] = None
    return rec


# --- Job matrix -------------------------------------------------------------

ALL_ROLES = [
    "C2close",
    "C2far",
    "C3line",
    "C3tri",
    "C3big",
    "C5mixed",
    "C5holes",
    "C10grid",
    "C5varied",
    "C5size",
    "C15scatter",
]
# Joint operator grid only on the most ordering-sensitive campaign (robustness
# check); the clean operator comparison lives in exp_tsp_operators.py.
OP_ROLES = ["C10grid"]
# Random-keys order encoding vs the canonical permutation encoding, on the two
# campaigns with a real combinatorial tour space.
ENC_ROLES = ["C10grid", "C15scatter"]
# Ablation on a spread of regimes: C3line (default order already optimal -> the
# fixed_order ablation should be harmless), C5holes & C10grid (default order is
# far worse than optimal -> fixed_order should hurt), C5mixed (in between),
# C5varied (elongated fields at different orientations -> per-field direction
# genuinely matters), C5size (field sizes differ 16x -> per-field drone subsets
# genuinely matter), C3big (very large fields -> within-field parallelism via the
# drones gene is the dominant lever; single_drones is the money ablation).
ABL_ROLES = ["C3line", "C5mixed", "C5holes", "C10grid", "C5varied", "C5size", "C3big", "C15scatter"]
# Campaigns where the field tour is a real combinatorial problem -> where the
# NN-fixed hybrid is worth comparing against the plain GA.
NN_ROLES = ["C5mixed", "C5holes", "C10grid", "C5varied", "C5size", "C15scatter"]
# Transit-speed sweep on C5mixed (clean grouping campaign); C10grid transit adds
# little and is the most expensive campaign, so we omit it from the sweep.
TRANSIT_ROLES = ["C5mixed"]
# Road-side control study: identical parcels with the service road on the north
# side of every second field (exp_campaigns *R variants). Probes whether the
# start-corner gene matters once road placement varies, and whether the
# direction gene is what compensates for a frozen corner (fixed_dir_start).
ROADSIDE_ROLES = ["C5mixedR", "C5sizeR", "C10gridR"]
ROADSIDE_ABLATIONS = ["fixed_start", "fixed_direction", "fixed_dir_start"]
# Control for the road-side study: the combined direction+corner freeze on the
# road-uniform base campaigns (there the fixed "sw" corner is road-adjacent by
# construction, so any extra cost over fixed_direction isolates road variation).
ROADSIDE_BASE_ROLES = ["C5mixed", "C5size", "C10grid"]
# The joint operator grid is only a robustness check (the honest operator
# comparison is the exact-TSP study); run it on few seeds to save compute.
OP_SEEDS = 3

CROSSOVERS = ["ox", "pmx", "cx"]
MUTATIONS = ["swap", "insert", "inversion"]
# Primary ablations: one dimension NOT optimized, frozen at a reasonable
# default (storage order / east-west lines / sw corner / one mid-class drone).
ABLATIONS = ["fixed_order", "fixed_direction", "fixed_start", "fixed_drones"]  # 'full' is canonical
# Granularity variants (dimension still optimized, but shared campaign-wide
# instead of per-field) on a small set of illustrative campaigns.
GRAN_ABLATIONS = ["single_direction", "single_start", "single_drones"]
GRAN_ROLES = ["C5size", "C5holes", "C10grid"]
TRANSIT_SPEEDS = [20.0, 60.0, 80.0]  # 40 is canonical

# Budget and scale study: long runs whose best-so-far curves give the result at
# every smaller budget (the runs have no budget-dependent parameter).
BUDGET_ROLES = ["C10grid", "C15scatter", "C20scatter", "C30scatter"]
BUDGET_METHODS = ["ga", "ga_exact", "cc"]
BUDGET_NGEN = 160  # 8000 evaluations
SA_BUDGET_NGENS = [20, 40, 80, 160]  # 1000, 2000, 4000 and 8000 evaluations

# Campaigns planned over a two-day horizon (the working-day limits are doubled).
# Thirty fields do not fit into one day under any plan: the setup time alone is
# 30 x 15 min.
TWO_DAY_ROLES = {"C30scatter"}

# Sensitivity of the conclusions to the parameters of the cost and time models.
# Every variant changes one parameter and re-runs the optimization.
SENS_VARIANTS = {
    "crew_x0.5": {"hourly_price": 5.0},
    "crew_x2": {"hourly_price": 20.0},
    "launch_x0.5": {"start_price": 1.5},
    "launch_x2": {"start_price": 6.0},
    "wear_x0.5": {"wear_scale": 0.5},
    "wear_x2": {"wear_scale": 2.0},
    "setup_7.5min": {"setup_time": 0.125},
    "setup_30min": {"setup_time": 0.5},
    "truck_0.25usd_km": {"truck_km_price": 0.25},
    "soft_limit_6h": {"borderline_time": 6.0},
    "soft_limit_10h": {"borderline_time": 10.0},
    "crew_parallel": {"crew_model": "parallel"},
}
# (role, method, ablation): the comparisons that carry the conclusions. C3big
# tests the value of the drone sequence (full versus one mid-class drone),
# C10grid the ranking of the joint, two-stage and decomposed planners.
SENS_CONFIGS = [
    ("C3big", "ga", "full"),
    ("C3big", "ga", "fixed_drones"),
    ("C10grid", "ga", "full"),
    ("C10grid", "ga_exact", "fixed_order"),
    ("C10grid", "cc", "fixed_order"),
]
# Finer coverage grid (line spacing 100 m instead of 200 m).
GRID_VARIANTS = {"grid_100m": {"grid_step": 100.0}}
# With a 100 m step C10grid has four times as many grid points and no planner
# fits it into one working day (16 to 18 h), so the comparison of the planners
# is repeated there over a two-day horizon, as for C30scatter.
GRID_TWO_DAY_VARIANTS = {"grid_100m_2day": {"grid_step": 100.0, "borderline_time": 16.0, "max_time": 28.0}}
GRID_TWO_DAY_ROLES = {"C10grid"}
GRID_CONFIGS = [
    ("C5size", "ga", "full"),
    ("C5size", "ga", "fixed_drones"),
    ("C5size", "rs", "full"),
    ("C10grid", "ga", "full"),
    ("C10grid", "ga_exact", "fixed_order"),
    ("C10grid", "cc", "fixed_order"),
]
# Real-boundary case study (exp_campaign_real.py).
REAL_ROLES = ["R12real"]
REAL_METHODS = ["rs", "sa", "ga", "ga_nn", "ga_exact", "cc"]

# Mutation-rate check of the joint GA: one expected gene change per offspring
# (probability 1/(4N + 1) per gene) instead of the fixed 0.1.
MUTRATE_FIELDS = {"C10grid": 10, "C15scatter": 15}

BLOCKS = ("main", "roadside", "exact", "baselines", "budget", "sens", "grid", "real", "mutrate")


def job_key(j):
    return (
        j["role"],
        j["method"],
        j["crossover"],
        j["mutation"],
        j["ablation"],
        j.get("truck_speed"),
        j["seed"],
        j.get("variant", "base"),
        j["ngen"],
    )


def build_jobs(
    ngen,
    pop,
    seeds,
    base_kwargs,
    roles_filter=None,
    nn_seed=False,
    nn_only=False,
    transit_roles=None,
    transit_only=False,
    block="main",
    variants_filter=None,
):
    jobs = []
    seen = set()

    def want(role):
        return role in MANIFEST and (roles_filter is None or role in roles_filter)

    def add(role, method, crossover, mutation, ablation, truck_speed, seed, variant="base", params=None, n_gen=None):
        if not want(role):
            return
        job = dict(base_kwargs)
        job.update(
            role=role,
            campaign_id=MANIFEST[role],
            method=method,
            crossover=crossover,
            mutation=mutation,
            ablation=ablation,
            truck_speed=truck_speed,
            seed=seed,
            ngen=n_gen or ngen,
            pop=pop,
            variant=variant,
        )
        params = dict(params or {})
        if role in TWO_DAY_ROLES:
            job["borderline_time"] = 2 * base_kwargs["borderline_time"]
            job["max_time"] = 2 * base_kwargs["max_time"]
        # the working-day limits and the mutation rate are job fields, not model overrides
        for name in ("borderline_time", "max_time", "mutation_chance"):
            if name in params:
                job[name] = params.pop(name)
        if params:
            job["params"] = params
        key = job_key(job)
        if key in seen:
            return
        seen.add(key)
        jobs.append(job)

    def add_method(role, method, ablation, seed, **kw):
        # fixed-tour methods are recorded with ablation=fixed_order, which is what runs
        if method in ("ga_nn", "ga_exact", "cc"):
            ablation = "fixed_order"
        add(role, method, "ox", "inversion", ablation, None, seed, **kw)

    transit_roles = transit_roles or TRANSIT_ROLES

    for s in range(seeds):
        if transit_only:
            for role in transit_roles:
                for spd in TRANSIT_SPEEDS:
                    add(role, "ga", "ox", "inversion", "full", spd, s)
            continue
        if block == "roadside":
            for role in ROADSIDE_ROLES:
                add(role, "ga", "ox", "inversion", "full", None, s)
                for abl in ROADSIDE_ABLATIONS:
                    add(role, "ga", "ox", "inversion", abl, None, s)
            for role in ROADSIDE_BASE_ROLES:
                add(role, "ga", "ox", "inversion", "fixed_dir_start", None, s)
            continue
        if block == "exact":
            # Two-stage planner with the exact tour in stage one.
            for role in ALL_ROLES:
                add_method(role, "ga_exact", "fixed_order", s)
            continue
        if block == "baselines":
            # Simulated annealing on the joint encoding and the decomposed
            # planner, on every campaign.
            for role in ALL_ROLES:
                add_method(role, "sa", "full", s)
                add_method(role, "cc", "fixed_order", s)
            continue
        if block == "budget":
            for role in BUDGET_ROLES:
                for method in BUDGET_METHODS:
                    add_method(role, method, "full", s, n_gen=BUDGET_NGEN)
                # The cooling schedule of simulated annealing spans its whole
                # budget, so every budget needs its own run. Random search is
                # run at the standard budget on the two new campaigns.
                for n_gen in SA_BUDGET_NGENS:
                    add_method(role, "sa", "full", s, n_gen=n_gen)
                add_method(role, "rs", "full", s)
            continue
        if block in ("sens", "grid"):
            variants = SENS_VARIANTS if block == "sens" else GRID_VARIANTS
            configs = SENS_CONFIGS if block == "sens" else GRID_CONFIGS
            for name, params in variants.items():
                if variants_filter and name not in variants_filter:
                    continue
                for role, method, ablation in configs:
                    add_method(role, method, ablation, s, variant=name, params=params)
            if block == "grid":
                for name, params in GRID_TWO_DAY_VARIANTS.items():
                    if variants_filter and name not in variants_filter:
                        continue
                    for role, method, ablation in configs:
                        if role in GRID_TWO_DAY_ROLES:
                            add_method(role, method, ablation, s, variant=name, params=params)
            continue
        if block == "mutrate":
            for role, n_fields in MUTRATE_FIELDS.items():
                add_method(
                    role, "ga", "full", s, variant="mutation_1/L", params={"mutation_chance": 1.0 / (4 * n_fields + 1)}
                )
            continue
        if block == "real":
            for role in REAL_ROLES:
                for method in REAL_METHODS:
                    add_method(role, method, "full", s)
            continue
        if not nn_only:
            # (1) Canonical GA (full, ox+inversion — the recommended operator pair,
            # see Table 5) on every campaign -> scaling + baselines + anchors
            for role in ALL_ROLES:
                add(role, "ga", "ox", "inversion", "full", None, s)
            # (1b) Random-search baseline, matched budget, every campaign
            for role in ALL_ROLES:
                add(role, "rs", "ox", "inversion", "full", None, s)
            # (2) Operator grid (minus ox+inversion which is canonical), few seeds only
            if s < OP_SEEDS:
                for role in OP_ROLES:
                    for cx in CROSSOVERS:
                        for mut in MUTATIONS:
                            if cx == "ox" and mut == "inversion":
                                continue
                            add(role, "ga", cx, mut, "full", None, s)
            # (2b) Random-keys order encoding, full seeds (the headline encoding
            # comparison; the pure-TSP encoding study lives in exp_tsp_operators)
            for role in ENC_ROLES:
                add(role, "ga", "rk", "rk", "full", None, s)
            # (3) Ablations (full is canonical)
            for role in ABL_ROLES:
                for abl in ABLATIONS:
                    add(role, "ga", "ox", "inversion", abl, None, s)
            # (3b) Granularity variants: shared-vs-per-field, illustrative roles
            for role in GRAN_ROLES:
                for abl in GRAN_ABLATIONS:
                    add(role, "ga", "ox", "inversion", abl, None, s)
            # (4) Transit-speed sensitivity (40 is canonical)
            for role in transit_roles:
                for spd in TRANSIT_SPEEDS:
                    add(role, "ga", "ox", "inversion", "full", spd, s)
        # (5) NN-fixed hybrid: order gene frozen at the NN tour (recorded as
        # ablation=fixed_order, which is what actually runs)
        if nn_seed or nn_only:
            for role in NN_ROLES:
                add(role, "ga_nn", "ox", "inversion", "fixed_order", None, s)

    return jobs


def _keep_system_awake():
    """Ask Windows not to go to sleep on idle while this process runs.

    The request ends with the process and changes no power setting. A sleep
    that still happens (closed lid, low battery) does not corrupt anything: the
    workers continue after the wake-up, cpu_s is unaffected, and an interrupted
    matrix is continued with --resume.
    """
    if os.name != "nt":
        return
    try:
        import ctypes

        es_continuous, es_system_required = 0x80000000, 0x00000001
        ctypes.windll.kernel32.SetThreadExecutionState(es_continuous | es_system_required)
    except Exception as e:  # the request is a convenience, never a reason to fail
        print(f"keep-awake request failed: {e!r}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ngen", type=int, default=30)
    ap.add_argument("--pop", type=int, default=50)
    ap.add_argument("--seeds", type=int, default=8)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out", type=str, default=str(Path(__file__).resolve().parent / "exp_results.jsonl"))
    ap.add_argument("--max_working_speed", type=float, default=7)
    # Campaign-scale working-day limits: soft overtime penalty beyond 8 h,
    # hard limit 14 h. (The single-field defaults 4/12 are too tight for a
    # sequential multi-field campaign, whose duration is the sum of per-field
    # makespans plus transit.)
    ap.add_argument("--borderline_time", type=float, default=8)
    ap.add_argument("--max_time", type=float, default=14)
    ap.add_argument("--mutation_chance", type=float, default=0.1)
    ap.add_argument("--smoke", action="store_true", help="tiny run: 2 seeds, ngen=5, pop=10, 4 campaigns")
    ap.add_argument("--roles", type=str, default=None, help="comma-separated subset of campaign roles")
    ap.add_argument("--nn_seed", action="store_true", help="also run NN-seeded hybrid jobs on ordering-sensitive roles")
    ap.add_argument("--nn_only", action="store_true", help="run ONLY NN-seeded hybrid jobs (no full matrix)")
    ap.add_argument("--transit_roles", type=str, default=None, help="comma-separated roles for the truck-speed sweep")
    ap.add_argument("--transit_only", action="store_true", help="run ONLY truck-speed sweep jobs (no full matrix)")
    ap.add_argument("--block", type=str, default="main", choices=BLOCKS, help="block of the job matrix to run")
    ap.add_argument("--variants", type=str, default=None, help="comma-separated subset of sensitivity variants")
    ap.add_argument("--roadside_only", action="store_true", help="same as --block roadside")
    ap.add_argument("--exact_only", action="store_true", help="same as --block exact")
    ap.add_argument(
        "--resume",
        action="store_true",
        help="append to --out, skipping jobs that are already present there",
    )
    args = ap.parse_args()
    if args.roadside_only:
        args.block = "roadside"
    if args.exact_only:
        args.block = "exact"

    base_kwargs = dict(
        max_working_speed=args.max_working_speed,
        borderline_time=args.borderline_time,
        max_time=args.max_time,
        mutation_chance=args.mutation_chance,
    )

    if args.smoke:
        ngen, pop, seeds = 5, 10, 2
        jobs = []
        for s in range(seeds):
            for role in ["C2close", "C3line", "C5holes", "C10grid"]:
                for method in ["ga", "rs", "sa", "ga_exact", "cc"]:
                    j = dict(base_kwargs)
                    j.update(
                        role=role,
                        campaign_id=MANIFEST[role],
                        method=method,
                        crossover="ox",
                        mutation="inversion",
                        ablation="fixed_order" if method in ("ga_exact", "cc") else "full",
                        truck_speed=None,
                        seed=s,
                        ngen=ngen,
                        pop=pop,
                        variant="base",
                    )
                    jobs.append(j)
    else:
        roles_filter = [r.strip() for r in args.roles.split(",")] if args.roles else None
        jobs = build_jobs(
            args.ngen,
            args.pop,
            args.seeds,
            base_kwargs,
            roles_filter=roles_filter,
            nn_seed=args.nn_seed,
            nn_only=args.nn_only,
            transit_roles=[r.strip() for r in args.transit_roles.split(",")] if args.transit_roles else None,
            transit_only=args.transit_only,
            block=args.block,
            variants_filter=[v.strip() for v in args.variants.split(",")] if args.variants else None,
        )

    out_path = Path(args.out)
    mode = "w"
    if args.resume and out_path.exists():
        # Keep the complete records of finished jobs. A line cut off by an
        # interrupted run and the records of failed jobs are dropped, and those
        # jobs run again.
        done_keys = set()
        kept = []
        with open(out_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if "error" in r or job_key(r) in done_keys:
                    continue
                done_keys.add(job_key(r))
                kept.append(line)
        tmp_path = out_path.with_suffix(out_path.suffix + ".tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            f.writelines(line + "\n" for line in kept)
        os.replace(tmp_path, out_path)
        before = len(jobs)
        jobs = [j for j in jobs if job_key(j) not in done_keys]
        mode = "a"
        print(f"resume: {before - len(jobs)} jobs already done, {len(jobs)} remaining")

    print(f"Total jobs: {len(jobs)}  workers={args.workers}  -> {out_path}", flush=True)
    _keep_system_awake()
    t0 = time.time()
    done = 0
    with open(out_path, mode, encoding="utf-8") as fout, ProcessPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(run_one, j): j for j in jobs}
        for fut in as_completed(futs):
            try:
                rec = fut.result()
            except Exception as e:
                j = futs[fut]
                rec = {**j, "error": repr(e)}
                print(f"  ERROR {j['role']} {j['method']} seed={j['seed']}: {e!r}", flush=True)
            fout.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fout.flush()
            done += 1
            if done % 10 == 0 or done == len(jobs):
                el = time.time() - t0
                rate = done / el
                eta = (len(jobs) - done) / rate if rate else 0
                print(f"  {done}/{len(jobs)}  elapsed={el:6.0f}s  rate={rate:4.2f}/s  eta={eta:5.0f}s", flush=True)
    print(f"DONE {len(jobs)} jobs in {time.time() - t0:.0f}s -> {out_path}", flush=True)


if __name__ == "__main__":
    main()
