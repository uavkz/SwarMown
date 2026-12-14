"""Independent audit of the final plans stored in the result files.

For every recorded best plan the route constructor is run again and two
properties are checked directly on the generated waypoints, without relying on
the counters of the evaluator:

1. Flight range. The complete length of every sortie (launch leg from the truck
   stop, working legs, obstacle detours and the return leg to the next truck
   stop) is compared with the range of the drone that flies it.
2. Coverage. The set of required grid points is matched against the
   coordinates of the working waypoints with a numerical tolerance; working
   waypoints that are not grid points (for example a detour end point at the
   truck) are excluded and reported separately.

3. Area coverage. Squares of side g (the grid step) centred on the visited
   working waypoints and aligned with the sweep direction are intersected with
   the field (obstacles excluded); the covered share of the field area is
   reported. This turns the waypoint coverage of item 2 into an area coverage
   under the assumption that the payload covers a g x g footprint.

It also re-evaluates the plan and compares the cost with the recorded one, so a
mismatch between the stored plan and the current code or database is visible.

Run:  venv39\\Scripts\\python.exe scripts/exp_verify_plans.py
      venv39\\Scripts\\python.exe scripts/exp_verify_plans.py --files scripts/exp_results.jsonl
Writes experiments/plan_audit.json and prints a summary.
"""

import argparse
import json
import math
import os
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "swarmown.settings")
import django

django.setup()

from pyproj import Transformer  # noqa: E402
from shapely import affinity  # noqa: E402
from shapely.geometry import Polygon, box  # noqa: E402
from shapely.ops import unary_union  # noqa: E402

from mainapp.service_routing import _direction_to_angle, get_route  # noqa: E402
from mainapp.utils import calc_vincenty, waypoints_distance  # noqa: E402
from scripts.exp_run import _Args  # noqa: E402
from scripts.ga_common import _WP_LAT, _WP_LON  # noqa: E402
from scripts.ga_multi_common import decode_order, evaluate_multi_individual, load_campaign  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MANIFEST = json.loads((HERE / "exp_manifest.json").read_text(encoding="utf-8"))
DEFAULT_FILES = [
    "exp_results.jsonl",
    "exp_roadside.jsonl",
    "exp_ga_exact.jsonl",
    "exp_baselines.jsonl",
    "exp_budget.jsonl",
    "exp_sens.jsonl",
    "exp_grid.jsonl",
    "exp_real.jsonl",
    "exp_mutrate.jsonl",
]
EARTH_RADIUS = 6378137.0

# A working waypoint counts as a visit of a grid point when it lies within this
# distance of it. Grid points are one grid step (100 m or more) apart.
MATCH_TOL_M = 0.01
RANGE_TOL_KM = 1e-6

_CAMPAIGNS = {}


def _args(rec):
    return _Args(
        max_working_speed=rec["max_working_speed"],
        borderline_time=rec["borderline_time"],
        max_time=rec["max_time"],
        truck_speed=rec.get("truck_speed"),
        mutation_chance=rec["mutation_chance"],
        params=rec.get("params"),
    )


def _campaign(role):
    if role not in _CAMPAIGNS:
        _CAMPAIGNS[role] = load_campaign(MANIFEST[role])
    return _CAMPAIGNS[role]


def _individual(rec):
    b = rec["best_ind"]
    return [b["order_gene"], b["directions"], b["starts"], b["drones"], b["car_points"]]


def _route_field(cd, ind, field_idx, tr, grid_step=None, anchored_grid=True):
    """Mirror of the route construction in ga_multi_common.route_field."""
    fd = cd["fields_data"][field_idx]
    drones = [cd["drones_list"][i] for i in ind[3][field_idx]]
    avoidance_config = {
        "strategy": "2d",
        "height_min": 10,
        "height_max": 120,
        "safety_margin": 5,
        "climb_rate": 3,
        "descent_rate": 2,
        "energy_per_meter_climb": 1.5,
        "hole_heights": [0.0] * len(fd["holes"]),
        "strategy_params": None,
    }
    kwargs = dict(
        car_move=ind[4][field_idx],
        direction=ind[1][field_idx],
        start=ind[2][field_idx],
        field=[pt[:] for pt in fd["field"]],
        grid_step=grid_step or cd["campaign"].grid_step,
        road=[pt[:] for pt in fd["road"]],
        drones=drones,
        pyproj_transformer=tr,
        avoidance_config=avoidance_config,
    )
    if fd["holes"]:
        kwargs["holes"] = [[pt[:] for pt in hole] for hole in fd["holes"]]
        kwargs["simple_holes_traversal"] = True
    grid, waypoints, _, _ = get_route(anchored_grid=anchored_grid, **kwargs)
    return grid, waypoints


def _match_coverage(grid, waypoints):
    """Return (required, unvisited, non_grid_working_waypoints)."""
    required = [(pt[0], pt[1]) for line in grid for pt in line]  # (lon, lat)
    index = {(round(lon, 7), round(lat, 7)): i for i, (lon, lat) in enumerate(required)}
    visited = [False] * len(required)
    non_grid = 0
    for sortie in waypoints:
        for wp in sortie:
            if not wp["spray_on"]:
                continue
            key = (round(wp["lon"], 7), round(wp["lat"], 7))
            i = index.get(key)
            if i is None:
                # rounding may fall on a bin edge: fall back to a distance search
                best_i, best_d = None, None
                for j, (lon, lat) in enumerate(required):
                    if abs(lon - wp["lon"]) > 1e-5 or abs(lat - wp["lat"]) > 1e-5:
                        continue
                    d = calc_vincenty([lat, lon], [wp["lat"], wp["lon"]]) * 1000.0
                    if best_d is None or d < best_d:
                        best_i, best_d = j, d
                if best_i is not None and best_d <= MATCH_TOL_M:
                    i = best_i
            if i is None:
                non_grid += 1
            else:
                visited[i] = True
    return len(required), visited.count(False), non_grid


def _area_coverage(fd, waypoints, grid_step, angle):
    """(covered area, field area) in m2: g x g cells centred on the visited working waypoints."""
    k = math.cos(math.radians(sum(pt[1] for pt in fd["field"]) / len(fd["field"])))

    def metric(lon, lat):  # the frame in which get_grid lays out the anchored grid
        return math.radians(lat) * EARTH_RADIUS, math.radians(lon) * EARTH_RADIUS * k

    area = Polygon([metric(pt[0], pt[1]) for pt in fd["field"]])
    for hole in fd["holes"]:
        area = area.difference(Polygon([metric(pt[0], pt[1]) for pt in hole]))
    h = grid_step / 2.0
    cells = []
    seen = set()
    for sortie in waypoints:
        for wp in sortie:
            if not wp["spray_on"]:
                continue
            key = (round(wp["lon"], 7), round(wp["lat"], 7))
            if key in seen:
                continue
            seen.add(key)
            x, y = metric(wp["lon"], wp["lat"])
            cells.append(affinity.rotate(box(x - h, y - h, x + h, y + h), angle, origin=(x, y)))
    covered = unary_union(cells).intersection(area).area if cells else 0.0
    return covered, area.area


def audit_record(rec, tr):
    cd = _campaign(rec["role"])
    ind = _individual(rec)
    order = decode_order(ind[0])
    sorties = []
    required = unvisited = non_grid = 0
    covered_m2 = field_m2 = 0.0
    field_cover_min = 1.0
    grid_step = (rec.get("params") or {}).get("grid_step")
    anchored_grid = (rec.get("params") or {}).get("grid_layout", "anchored") != "lattice"
    for field_idx in order:
        grid, waypoints = _route_field(cd, ind, field_idx, tr, grid_step, anchored_grid)
        r, u, n = _match_coverage(grid, waypoints)
        required += r
        unvisited += u
        non_grid += n
        step = grid_step or cd["campaign"].grid_step
        c, f = _area_coverage(cd["fields_data"][field_idx], waypoints, step, _direction_to_angle(ind[1][field_idx]))
        covered_m2 += c
        field_m2 += f
        field_cover_min = min(field_cover_min, c / f)
        for sortie in waypoints:
            drone = sortie[0]["drone"]
            dist_km = waypoints_distance(sortie, lat_f=_WP_LAT, lon_f=_WP_LON) / 1000.0
            rng = drone["max_distance_no_load"]
            sorties.append(
                {
                    "field": field_idx,
                    "drone": drone["name"],
                    "range_km": rng,
                    "dist_km": round(dist_km, 4),
                    "over_km": round(max(dist_km - rng, 0.0), 4),
                }
            )
    res = evaluate_multi_individual(ind, cd, _args(rec), tr)
    cost = res[2] + res[3] + res[4]
    over = [s for s in sorties if s["over_km"] > RANGE_TOL_KM]
    return {
        "role": rec["role"],
        "method": rec["method"],
        "ablation": rec["ablation"],
        "crossover": rec["crossover"],
        "mutation": rec["mutation"],
        "truck_speed": rec.get("truck_speed"),
        "variant": rec.get("variant", "base"),
        "seed": rec["seed"],
        "recorded_cost": rec["best_fit"],
        "recomputed_cost": round(float(cost), 4),
        "n_sorties": len(sorties),
        "n_over_range": len(over),
        "max_over_km": max((s["over_km"] for s in over), default=0.0),
        "max_over_pct": max((100.0 * s["over_km"] / s["range_km"] for s in over), default=0.0),
        "max_use_pct": max((100.0 * s["dist_km"] / s["range_km"] for s in sorties), default=0.0),
        "grid_required": required,
        "grid_unvisited": unvisited,
        "non_grid_working_waypoints": non_grid,
        "area_covered_pct": round(100.0 * covered_m2 / field_m2, 3),
        "area_covered_min_field_pct": round(100.0 * field_cover_min, 3),
        "evaluator_grid_missed": int(res[8]),
        "over_range_sorties": over,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--files", nargs="*", default=[str(HERE / f) for f in DEFAULT_FILES])
    ap.add_argument("--out", default=str(ROOT / "experiments" / "plan_audit.json"))
    a = ap.parse_args()

    tr = Transformer.from_crs("epsg:4087", "epsg:4326", always_xy=True)
    rows = []
    for path in a.files:
        if not Path(path).exists():
            continue
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                if "error" in rec or "best_ind" not in rec:
                    continue
                row = audit_record(rec, tr)
                row["file"] = Path(path).name
                rows.append(row)
                if len(rows) % 50 == 0:
                    print(f"  audited {len(rows)} plans", flush=True)

    n = len(rows)
    n_sorties = sum(r["n_sorties"] for r in rows)
    n_over = sum(r["n_over_range"] for r in rows)
    plans_over = [r for r in rows if r["n_over_range"]]
    plans_unvisited = [r for r in rows if r["grid_unvisited"]]
    plans_nongrid = [r for r in rows if r["non_grid_working_waypoints"]]
    cost_mismatch = [r for r in rows if abs(r["recomputed_cost"] - r["recorded_cost"]) > 1e-3]

    by_role = defaultdict(lambda: {"plans": 0, "sorties": 0, "over": 0, "plans_over": 0, "max_over_km": 0.0})
    for r in rows:
        b = by_role[r["role"]]
        b["plans"] += 1
        b["sorties"] += r["n_sorties"]
        b["over"] += r["n_over_range"]
        b["plans_over"] += 1 if r["n_over_range"] else 0
        b["max_over_km"] = max(b["max_over_km"], r["max_over_km"])

    summary = {
        "plans": n,
        "sorties": n_sorties,
        "sorties_over_range": n_over,
        "plans_with_over_range_sortie": len(plans_over),
        "max_over_km": max((r["max_over_km"] for r in rows), default=0.0),
        "max_over_pct_of_range": max((r["max_over_pct"] for r in rows), default=0.0),
        "grid_points_required": sum(r["grid_required"] for r in rows),
        "grid_points_unvisited": sum(r["grid_unvisited"] for r in rows),
        "plans_with_unvisited_points": len(plans_unvisited),
        "plans_with_non_grid_working_waypoints": len(plans_nongrid),
        "non_grid_working_waypoints": sum(r["non_grid_working_waypoints"] for r in rows),
        "plans_with_cost_mismatch": len(cost_mismatch),
        "area_covered_mean_pct": sum(r["area_covered_pct"] for r in rows) / max(n, 1),
        "area_covered_min_pct": min((r["area_covered_pct"] for r in rows), default=0.0),
        "area_covered_min_field_pct": min((r["area_covered_min_field_pct"] for r in rows), default=0.0),
        "by_campaign": dict(by_role),
    }
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump({"summary": summary, "plans": rows}, f, indent=1)
        f.write("\n")

    print(json.dumps(summary, indent=1))
    print(f"-> {a.out}")


if __name__ == "__main__":
    main()
