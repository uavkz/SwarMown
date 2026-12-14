"""Ordering-subproblem analysis for multi-field campaigns.

Field ordering affects total campaign cost ONLY through transit time: each field
is routed independently, so per-drone cumulative flight time (a sum) and drone
price are order-invariant; only the truck transit between consecutive fields,
which feeds total_time = max_drone_time + transit, depends on the visit order.

This module builds the directed transit matrix per campaign and computes:
  * exact optimal open-path tour (Held-Karp DP, exact for N up to ~15),
  * exact worst open-path tour,
  * nearest-neighbour heuristic tour (best over all start fields),
  * default (as-given) order tour,
and the resulting cost "lever" = (worst-best) transit * hourly_price,
i.e. how many dollars the ordering decision is worth (one crew, paid per hour).

Importable: transit_matrix(cd), held_karp(M, minimize), nn_order(M),
tour_cost(M, order). Run directly to print a per-campaign table.
"""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "swarmown.settings")
import django

django.setup()


def transit_matrix(cd):
    """Directed transit-time matrix (hours): M[i][j] = field i -> field j.

    Built from the same distance matrix as the evaluator (geodesic distances
    between road exits and entries, or road-network distances when the campaign
    carries them), divided by the truck speed of the campaign.
    """
    from scripts.ga_multi_common import transit_km_matrix

    speed = cd["campaign"].truck_speed_kmh
    return [[d / speed for d in row] for row in transit_km_matrix(cd)]


def tour_cost(M, order):
    return sum(M[order[k]][order[k + 1]] for k in range(len(order) - 1))


def held_karp(M, minimize=True):
    """Exact optimal/worst open Hamiltonian path. Returns (cost, order)."""
    n = len(M)
    if n == 1:
        return 0.0, [0]
    better = min if minimize else max
    INF = float("inf") if minimize else float("-inf")
    # dp[mask][j] = best cost of a path covering `mask`, ending at j.
    dp = [[INF] * n for _ in range(1 << n)]
    parent = [[-1] * n for _ in range(1 << n)]
    for j in range(n):
        dp[1 << j][j] = 0.0
    for mask in range(1 << n):
        for j in range(n):
            if dp[mask][j] == INF or not (mask & (1 << j)):
                continue
            for k in range(n):
                if mask & (1 << k):
                    continue
                nmask = mask | (1 << k)
                cand = dp[mask][j] + M[j][k]
                if better(cand, dp[nmask][k]) == cand and cand != dp[nmask][k]:
                    dp[nmask][k] = cand
                    parent[nmask][k] = j
    full = (1 << n) - 1
    best_j, best_cost = -1, INF
    for j in range(n):
        if better(dp[full][j], best_cost) == dp[full][j]:
            best_cost = dp[full][j]
            best_j = j
    # reconstruct
    order = []
    mask, j = full, best_j
    while j != -1:
        order.append(j)
        pj = parent[mask][j]
        mask ^= 1 << j
        j = pj
    order.reverse()
    return best_cost, order


def nn_order(M):
    """Nearest-neighbour heuristic, best over all possible start fields."""
    n = len(M)
    best_cost, best_order = float("inf"), list(range(n))
    for start in range(n):
        visited = [False] * n
        order = [start]
        visited[start] = True
        for _ in range(n - 1):
            last = order[-1]
            nxt = min((j for j in range(n) if not visited[j]), key=lambda j: M[last][j])
            order.append(nxt)
            visited[nxt] = True
        c = tour_cost(M, order)
        if c < best_cost:
            best_cost, best_order = c, order
    return best_order


def two_opt_order(M, order=None):
    """Local search on a directed open path: or-opt moves and segment reversals.

    Starts from the nearest-neighbour tour unless an order is given and stops in
    a local optimum. Used where the exact solvers do not apply.
    """
    order = list(order) if order is not None else nn_order(M)
    n = len(order)
    best = tour_cost(M, order)
    improved = True
    while improved:
        improved = False
        for i in range(n - 1):
            for j in range(i + 1, n):
                cand = order[:i] + order[i : j + 1][::-1] + order[j + 1 :]
                c = tour_cost(M, cand)
                if c < best - 1e-12:
                    order, best, improved = cand, c, True
        for seg in (1, 2, 3):
            for i in range(n - seg + 1):
                block = order[i : i + seg]
                rest = order[:i] + order[i + seg :]
                for k in range(len(rest) + 1):
                    if k == i:
                        continue
                    cand = rest[:k] + block + rest[k:]
                    c = tour_cost(M, cand)
                    if c < best - 1e-12:
                        order, best, improved = cand, c, True
                        break
                if improved:
                    break
            if improved:
                break
    return order


def milp_order(M, time_limit=300.0):
    """Exact open Hamiltonian path by mixed-integer programming (HiGHS).

    The open path is closed through a dummy node with zero-cost arcs, and
    subtours are excluded by Miller-Tucker-Zemlin constraints. Returns
    (cost, order, proven_optimal); (None, None, False) if no tour was found.
    """
    import numpy as np
    from scipy.optimize import Bounds, LinearConstraint, milp
    from scipy.sparse import lil_matrix

    n = len(M)
    m = n + 1  # node n is the dummy
    nx = m * m
    nvar = nx + n  # x[i][j] then u[i] for the real nodes

    def x(i, j):
        return i * m + j

    cost = np.zeros(nvar)
    for i in range(n):
        for j in range(n):
            if i != j:
                cost[x(i, j)] = M[i][j]
    lb = np.zeros(nvar)
    ub = np.ones(nvar)
    for i in range(m):
        ub[x(i, i)] = 0.0
    lb[nx:] = 1.0
    ub[nx:] = float(n)
    integrality = np.zeros(nvar)
    integrality[:nx] = 1

    rows = 2 * m + n * (n - 1)
    A = lil_matrix((rows, nvar))
    lo = np.zeros(rows)
    hi = np.zeros(rows)
    r = 0
    for i in range(m):  # one successor
        for j in range(m):
            if i != j:
                A[r, x(i, j)] = 1.0
        lo[r] = hi[r] = 1.0
        r += 1
    for j in range(m):  # one predecessor
        for i in range(m):
            if i != j:
                A[r, x(i, j)] = 1.0
        lo[r] = hi[r] = 1.0
        r += 1
    for i in range(n):  # u_i - u_j + n x_ij <= n - 1
        for j in range(n):
            if i == j:
                continue
            A[r, nx + i] = 1.0
            A[r, nx + j] = -1.0
            A[r, x(i, j)] = float(n)
            lo[r] = -np.inf
            hi[r] = float(n - 1)
            r += 1

    res = milp(
        c=cost,
        constraints=LinearConstraint(A.tocsr(), lo, hi),
        integrality=integrality,
        bounds=Bounds(lb, ub),
        options={"time_limit": time_limit, "mip_rel_gap": 0.0},
    )
    if res.x is None:
        return None, None, False
    succ = {}
    for i in range(m):
        for j in range(m):
            if i != j and res.x[x(i, j)] > 0.5:
                succ[i] = j
    order = []
    node = succ[n]
    while node != n and len(order) <= n:
        order.append(node)
        node = succ[node]
    if sorted(order) != list(range(n)):
        return None, None, False
    return tour_cost(M, order), order, res.status == 0


_HELD_KARP_MAX_N = 15


def exact_order(M):
    """Best available minimum-transit tour. Returns (cost, order, method).

    Held-Karp up to N = 15; beyond that the mixed-integer program, which also
    proves optimality at the sizes used here (method "milp"). If the solver
    does not finish, the best of its incumbent and the local-search tour is
    returned with method "heuristic".
    """
    n = len(M)
    if n <= _HELD_KARP_MAX_N:
        cost, order = held_karp(M, minimize=True)
        return cost, order, "held-karp"
    ls = two_opt_order(M)
    cost, order, proven = milp_order(M)
    if order is not None and proven:
        return cost, order, "milp"
    if order is not None and cost < tour_cost(M, ls):
        return cost, order, "heuristic"
    return tour_cost(M, ls), ls, "heuristic"


def main():
    from scripts.ga_multi_common import load_campaign

    manifest = json.loads((Path(__file__).resolve().parent / "exp_manifest.json").read_text(encoding="utf-8"))
    hourly = 10.0  # campaigns share hourly_price=10
    print(
        f"{'role':9s} {'N':>2s} {'opt_h':>7s} {'nn_h':>7s} {'dflt_h':>7s} {'worst_h':>8s} "
        f"{'nn_gap%':>7s} {'dflt_gap%':>9s} {'lever$':>12s}"
    )
    out = {}
    for role, cid in manifest.items():
        cd = load_campaign(cid)
        n = cd["num_fields"]
        M = transit_matrix(cd)
        opt_c, opt_o, opt_method = exact_order(M)
        worst_c = held_karp(M, minimize=False)[0] if n <= _HELD_KARP_MAX_N else float("nan")
        nn_o = nn_order(M)
        nn_c = tour_cost(M, nn_o)
        dflt_o = list(range(n))
        dflt_c = tour_cost(M, dflt_o)
        nn_gap = 100 * (nn_c - opt_c) / opt_c if opt_c > 0 else 0
        dflt_gap = 100 * (dflt_c - opt_c) / opt_c if opt_c > 0 else 0
        lever = (worst_c - opt_c) * hourly  # crew is paid per hour (one crew, any fleet)
        print(
            f"{role:9s} {n:2d} {opt_c:7.3f} {nn_c:7.3f} {dflt_c:7.3f} {worst_c:8.3f} "
            f"{nn_gap:7.1f} {dflt_gap:9.1f} {lever:12.2f}"
        )
        out[role] = {
            "n": n,
            "opt": opt_c,
            "nn": nn_c,
            "default": dflt_c,
            "worst": worst_c,
            "opt_order": opt_o,
            "opt_method": opt_method,
            "nn_order": nn_o,
            "nn_gap_pct": nn_gap,
            "default_gap_pct": dflt_gap,
        }
    with open(Path(__file__).resolve().parent / "exp_ordering.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
