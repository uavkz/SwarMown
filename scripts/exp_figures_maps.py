"""Publication map figures: campaign layouts + example solved plans.

Produces (into experiments/figures/ unless --outdir is given):
  fig8_campaigns.png     gallery of all campaign geometries (fields, roads,
                         obstacles) with local zoom insets where the parcels are
                         small against the extent of the campaign
  fig9_example_plan.png  (a) best solved plan for one campaign: per-drone flight
                         paths, truck stops, inter-field transit with visit order;
                         (b) zoom into an obstacle field: boustrophedon sweep with
                         detours; (c) a large field split between several drones
  fig12_real_case.png    real-boundary case study: (a) the parcels tinted by the
                         drone class that flies them, the visit order of the
                         best decomposed plan and the road-network distance of
                         the transit legs; (b) zoom on neighbouring parcels
                         (with the obstacle parcel when it is close) with the
                         full routes. Skipped with a note when the campaign is
                         not in the manifest or has no decomposed-planner record

The solved plans are reconstructed from the best canonical-GA records in
scripts/exp_results.jsonl (fig9) and from the best decomposed-planner record
in scripts/exp_real.jsonl (fig10) by re-running the deterministic route
constructor with the genes of the recorded best individuals.

Line styles of the flight paths (fig9, fig10b): working segments between consecutive
working waypoints are solid, the ferry legs between a truck stop and the sweep
are thin dashed, obstacle detours inside the sweep are dotted. Arrowheads show
the flight direction on the launch leg, inside the sweep and on the return leg.

Run: venv39/Scripts/python.exe scripts/exp_figures_maps.py
     venv39/Scripts/python.exe scripts/exp_figures_maps.py --outdir some/dir --only plan
     venv39/Scripts/python.exe scripts/exp_figures_maps.py --only real [--real_results file] [--dev_plan]
"""

import argparse
import itertools
import json
import math
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "swarmown.settings")
import django

django.setup()

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.legend_handler import HandlerTuple  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import ConnectionPatch, FancyArrowPatch, Patch, Rectangle  # noqa: E402
from matplotlib.patches import Polygon as MplPolygon  # noqa: E402
from shapely.geometry import LineString  # noqa: E402
from shapely.geometry import Polygon as ShapelyPolygon  # noqa: E402
from shapely.geometry import box as shapely_box  # noqa: E402
from shapely.ops import nearest_points  # noqa: E402

try:
    from scripts.exp_analyze import DISPLAY
except Exception:  # the analyzer is optional here; fall back to the role names
    DISPLAY = {}

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FIG_DIR = ROOT / "experiments" / "figures"

MANIFEST = json.loads((HERE / "exp_manifest.json").read_text(encoding="utf-8"))
RESULTS = HERE / "exp_results.jsonl"
# Real-boundary case study (exp_campaign_real.py) and its result file.
REAL_ROLE = "R12real"
REAL_RESULTS = HERE / "exp_real.jsonl"

_FLEET_PALETTE = [
    ("#17becf", "Scout (Mini-class)"),
    ("#1f77b4", "Light (Phantom-class)"),
    ("#ff7f0e", "Mid (Mavic-class)"),
    ("#2ca02c", "Long (Evo-class)"),
    ("#d62728", "Heavy (M300-class)"),
]

FIELD_FACE = "#e8f0e0"
ROAD_COLOR = "dimgray"
# Obstacles: mid-gray fill, black edge and cross hatch, so that they read as
# dark blocks at gallery scale and as hatched no-fly areas when zoomed.
OBSTACLE_STYLE = dict(facecolor="#8c8c8c", edgecolor="black", hatch="xxxx")
ZOOM_COLOR = "#b03030"

# Line styles of the flight paths, shared by the plot and by the legend.
STYLE_WORK = dict(ls="-")
STYLE_FERRY = dict(ls=(0, (4, 2.2)))
STYLE_DETOUR = dict(ls=(0, (1, 1.3)))
# Font size of the notes inside the map panels of the case-study figure.
NOTE_SIZE = 6.0


def _exp_fleet_ids():
    """DB ids of the EXP fleet in class order (scout -> heavy), matched by name; [] if any is absent."""
    try:
        from mainapp.models import Drone

        ids = []
        for _, label in _FLEET_PALETTE:
            d = Drone.objects.filter(name="EXP " + label).order_by("-id").first()
            if d is None:
                return []
            ids.append(d.id)
        return ids
    except Exception:
        return []


# Drone ids are database ids: 223..227 in the shipped result files. Records
# produced after re-creating the campaigns in a fresh database carry the new
# ids; resolve_drone_colors() picks the right set.
_SHIPPED_FLEET_IDS = [223, 224, 225, 226, 227]


def resolve_drone_colors():
    """Map the drone ids that the route constructor reports to (colour, label)."""
    db_ids = _exp_fleet_ids()
    return dict(zip(db_ids or _SHIPPED_FLEET_IDS, _FLEET_PALETTE))


def km_xy(lon, lat, lon0, lat0):
    """Equirectangular local km coordinates around (lon0, lat0)."""
    return (lon - lon0) * 111.2 * math.cos(math.radians(lat0)), (lat - lat0) * 111.2


def campaign_geo(cd):
    """Local-km converter for a campaign: conv([[lon, lat], ...]) -> [(x, y), ...]."""
    lats = [pt[1] for fd in cd["fields_data"] for pt in fd["field"]]
    lons = [pt[0] for fd in cd["fields_data"] for pt in fd["field"]]
    lon0, lat0 = min(lons), min(lats)

    def conv(pts):
        return [km_xy(p[0], p[1], lon0, lat0) for p in pts]

    return conv


def draw_campaign(ax, cd, conv, field_lw=0.8, road_lw=2.0, hole_lw=0.6, field_faces=None):
    """Fields, obstacles and service roads; field_faces maps a field index to a fill colour."""
    for field_idx, fd in enumerate(cd["fields_data"]):
        xy = conv(fd["field"])
        face = (field_faces or {}).get(field_idx, FIELD_FACE)
        ax.add_patch(MplPolygon(xy, closed=True, facecolor=face, edgecolor="black", lw=field_lw, zorder=1))
        for hole in fd["holes"]:
            ax.add_patch(MplPolygon(conv(hole), closed=True, lw=hole_lw, zorder=2, **OBSTACLE_STYLE))
        rxy = conv(fd["road"])
        ax.plot([p[0] for p in rxy], [p[1] for p in rxy], color=ROAD_COLOR, lw=road_lw, solid_capstyle="butt", zorder=3)
    ax.set_aspect("equal")
    ax.autoscale_view()


def fields_bbox(cd, conv, field_indices, pad):
    """Bounding box (x0, y0, x1, y1) in km of the given fields with their roads."""
    pts = []
    for i in field_indices:
        fd = cd["fields_data"][i]
        pts += conv(fd["field"]) + conv(fd["road"])
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad


def scale_bar(ax, length_km, label):
    """Scale bar in the lower right corner of a zoom panel (which has no ticks)."""
    x0, x1 = ax.get_xlim()
    y0, y1 = ax.get_ylim()
    xr = x1 - 0.06 * (x1 - x0)
    yb = y0 + 0.045 * (y1 - y0)
    ax.plot([xr - length_km, xr], [yb, yb], color="black", lw=1.4, solid_capstyle="butt", zorder=8)
    ax.text(xr - length_km - 0.03 * (x1 - x0), yb, label, fontsize=5.5, ha="right", va="center", zorder=8)


# Which two corners of the zoom frame are joined to which corners of the zoom
# panel, by the side on which the panel lies. Corners are (x, y) in {0, 1}^2.
_LEADERS = {
    "right": [((1, 1), (0, 1)), ((1, 0), (0, 0))],
    "left": [((0, 1), (1, 1)), ((0, 0), (1, 0))],
    "above": [((0, 1), (0, 0)), ((1, 1), (1, 0))],
    "below": [((0, 0), (0, 1)), ((1, 0), (1, 1))],
}


def add_zoom(fig, ax, axz, cd, conv, bbox, side, bar_km, hole_lw=0.8):
    """Draw the zoom panel axz for the region bbox of ax and link the two."""
    x0, y0, x1, y1 = bbox
    y0 -= 0.12 * (y1 - y0)  # free band under the roads for the scale bar
    draw_campaign(axz, cd, conv, field_lw=0.9, road_lw=2.6, hole_lw=hole_lw)
    axz.set_xlim(x0, x1)
    axz.set_ylim(y0, y1)
    axz.set_xticks([])
    axz.set_yticks([])
    for spine in axz.spines.values():
        spine.set_edgecolor(ZOOM_COLOR)
        spine.set_linewidth(0.8)
    scale_bar(axz, bar_km, f"{bar_km:g} km")
    ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fill=False, edgecolor=ZOOM_COLOR, lw=0.8, zorder=9))
    for (cx, cy), corner in _LEADERS[side]:
        fig.add_artist(
            ConnectionPatch(
                xyA=(x0 + cx * (x1 - x0), y0 + cy * (y1 - y0)),
                coordsA=ax.transData,
                xyB=corner,
                coordsB=axz.transAxes,
                color=ZOOM_COLOR,
                lw=0.5,
                alpha=0.8,
                zorder=9,
            )
        )


def fig_campaign_gallery(outdir=FIG_DIR):
    from scripts.ga_multi_common import load_campaign

    plt.rcParams.update({"font.size": 8, "hatch.linewidth": 0.5})
    fig = plt.figure(figsize=(7.16, 4.9))
    outer = fig.add_gridspec(
        3, 1, height_ratios=[1.0, 1.45, 0.86], left=0.045, right=0.99, top=0.96, bottom=0.07, hspace=0.36
    )
    row0 = outer[0].subgridspec(1, 5, wspace=0.34)
    # middle row: three campaigns, each as a pair (main panel | zoom panel)
    row1 = outer[1].subgridspec(1, 3, width_ratios=[1.5, 2.0, 2.0], wspace=0.17)
    pair_mixed = row1[0].subgridspec(1, 2, width_ratios=[0.5, 1.15], wspace=0.05)
    pair_holes = row1[1].subgridspec(1, 2, width_ratios=[1.0, 1.0], wspace=0.05)
    pair_c15 = row1[2].subgridspec(1, 2, width_ratios=[1.0, 0.95], wspace=0.05)
    row2 = outer[2].subgridspec(2, 2, width_ratios=[1.0, 1.75], wspace=0.11, hspace=1.25)

    def panel(role, slot, anchor="C", xlabel=True):
        ax = fig.add_subplot(slot)
        cd = load_campaign(MANIFEST[role])
        conv = campaign_geo(cd)
        draw_campaign(ax, cd, conv)
        ax.set_title(f"{DISPLAY.get(role, role)}, N = {cd['num_fields']}", fontsize=8, loc="left", pad=3)
        ax.tick_params(labelsize=6, length=2.5, pad=1.5)
        if xlabel:
            ax.set_xlabel("km", fontsize=6.5, labelpad=0.5)
        ax.margins(0.08)
        ax.set_anchor(anchor)
        return ax, cd, conv

    # --- compact campaigns -------------------------------------------------
    panel("C2close", row0[0, 0])
    ax, cd, conv = panel("C3tri", row0[0, 1])
    # the parcels are ~1 km wide on a 26 km triangle: zoom on one of them
    # inside the empty centre of the panel
    axz = ax.inset_axes([0.25, 0.12, 0.50, 0.60])
    add_zoom(fig, ax, axz, cd, conv, fields_bbox(cd, conv, [1], 0.3), "right", 0.5)
    panel("C3big", row0[0, 2])
    panel("C5varied", row0[0, 3])
    panel("C5size", row0[0, 4])

    # --- campaigns with small parcels: main panel plus zoom panel ----------
    # The zoomed fields lie on the right of each main panel, so the leaders
    # do not cross other parcels.
    ax, cd, conv = panel("C5mixed", pair_mixed[0, 0], anchor="E")
    axz = fig.add_subplot(pair_mixed[0, 1])
    axz.set_anchor("W")
    add_zoom(fig, ax, axz, cd, conv, fields_bbox(cd, conv, [2, 3], 0.3), "right", 1.0)

    ax, cd, conv = panel("C5holes", pair_holes[0, 0], anchor="E")
    axz = fig.add_subplot(pair_holes[0, 1])
    axz.set_anchor("W")
    most_holes = max(range(cd["num_fields"]), key=lambda i: len(cd["fields_data"][i]["holes"]))
    add_zoom(fig, ax, axz, cd, conv, fields_bbox(cd, conv, [most_holes], 0.22), "right", 0.5, hole_lw=1.0)

    ax, cd, conv = panel("C15scatter", pair_c15[0, 0], anchor="E")
    axz = fig.add_subplot(pair_c15[0, 1])
    axz.set_anchor("W")
    add_zoom(fig, ax, axz, cd, conv, fields_bbox(cd, conv, [10, 12, 14], 0.35), "right", 1.0)

    # --- wide campaigns ----------------------------------------------------
    panel("C10grid", row2[:, 0])
    panel("C2far", row2[0, 1])
    panel("C3line", row2[1, 1])

    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    fig.savefig(outdir / "fig8_campaigns.png", dpi=300)
    plt.close(fig)
    print(f"-> {outdir / 'fig8_campaigns.png'}")


def best_canonical_rec(role, results=RESULTS):
    """Best canonical joint-GA record of a campaign (None if there is none yet)."""
    best = None
    results = Path(results)
    if not results.exists():
        return None
    with open(results, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except ValueError:  # a line that is still being written
                continue
            if "error" in r or r.get("best_ind") is None:
                continue
            if (
                r["role"] == role
                and r["method"] == "ga"
                and r["ablation"] == "full"
                and r["crossover"] == "ox"
                and r.get("mutation", "inversion") == "inversion"
                and r.get("truck_speed") is None
                and r.get("variant", "base") == "base"
                and (best is None or r["best_fit"] < best["best_fit"])
            ):
                best = r
    return best


def reconstruct_routes(cd, ind, order):
    """Re-run the deterministic route constructor for the recorded best plan.

    Returns per visited field: dict(field_idx, waypoints, car_waypoints).
    """
    from mainapp.service_routing import get_route
    from scripts.ga_common import make_pyproj_transformer

    tr = make_pyproj_transformer()
    all_drones = cd["drones_list"]
    out = []
    for field_idx in order:
        fd = cd["fields_data"][field_idx]
        drones = [all_drones[i] for i in ind["drones"][field_idx]]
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
            car_move=ind["car_points"][field_idx],
            direction=ind["directions"][field_idx],
            start=ind["starts"][field_idx],
            field=[pt[:] for pt in fd["field"]],
            grid_step=cd["campaign"].grid_step,
            road=[pt[:] for pt in fd["road"]],
            drones=drones,
            pyproj_transformer=tr,
            avoidance_config=avoidance_config,
        )
        if fd["holes"]:
            kwargs["holes"] = [[pt[:] for pt in hole] for hole in fd["holes"]]
            kwargs["simple_holes_traversal"] = True
        _grid, waypoints, car_wps, _ = get_route(anchored_grid=True, **kwargs)
        out.append({"field_idx": field_idx, "waypoints": waypoints, "car_waypoints": car_wps})
    return out


def classify_segments(flight):
    """Kind of every segment of a sortie: "work", "ferry" or "detour".

    A sortie is [launch stop, ..., landing stop]; grid points are working
    waypoints (spray_on), the two stops and the corner points of obstacle
    detours are not. Everything before the first and after the last working
    waypoint is a ferry leg; between them a segment is a working segment if
    both of its ends are working waypoints and part of a detour otherwise.
    """
    work = [i for i, w in enumerate(flight) if w["spray_on"]]
    if not work:
        return ["ferry"] * (len(flight) - 1)
    first, last = work[0], work[-1]
    kinds = []
    for i in range(len(flight) - 1):
        if i < first or i >= last:
            kinds.append("ferry")
        elif flight[i]["spray_on"] and flight[i + 1]["spray_on"]:
            kinds.append("work")
        else:
            kinds.append("detour")
    return kinds


def _arrowhead(ax, run, color, size, frac=0.5):
    """Arrowhead on the polyline run (a list of points) at the fraction frac of its length, along the flight."""
    lens = [math.hypot(run[i + 1][0] - run[i][0], run[i + 1][1] - run[i][1]) for i in range(len(run) - 1)]
    half, acc, mid = sum(lens) * frac, 0.0, None
    for i, seg in enumerate(lens):
        if acc + seg >= half and seg > 1e-9:
            mid = i
            break
        acc += seg
    if mid is None:
        return
    p, q = run[mid], run[mid + 1]
    dx, dy, length = q[0] - p[0], q[1] - p[1], lens[mid]
    t = (half - acc) / length
    mx, my = p[0] + t * dx, p[1] + t * dy
    eps = 1e-3  # km: only the head is drawn, the stem is the path itself
    ax.annotate(
        "",
        xy=(mx + dx / length * eps, my + dy / length * eps),
        xytext=(mx - dx / length * eps, my - dy / length * eps),
        arrowprops=dict(
            arrowstyle="-|>",
            fc=color,
            ec="black",
            lw=0.25,
            mutation_scale=size,
            shrinkA=0,
            shrinkB=0,
            joinstyle="miter",
        ),
        zorder=5,
    )


def _straight_runs(pts, kinds, kind):
    """Maximal straight stretches of segments of one kind, as (first, last) segment indices."""
    runs = []
    for i, k in enumerate(kinds):
        if k != kind:
            continue
        heading = math.atan2(pts[i + 1][1] - pts[i][1], pts[i + 1][0] - pts[i][0])
        if runs and runs[-1][1] == i - 1:
            turn = abs((heading - runs[-1][2] + math.pi) % (2 * math.pi) - math.pi)
            if turn < math.radians(8):
                runs[-1] = (runs[-1][0], i, heading)
                continue
        runs.append((i, i, heading))
    return [(a, b) for a, b, _ in runs]


def _direction_arrows(ax, pts, kinds, color, size, min_len, quantiles):
    """Arrowheads on the launch leg, on the return leg and on a few sweep lines.

    Inside the sweep an arrowhead sits in the middle of the flight line that
    contains the given quantile of the working length. Row changes and other
    short stretches are skipped in favour of the nearest full flight line. On
    the two ferry legs the arrowhead sits nearer to the field than to the truck
    stop, where the legs of several sorties converge.
    """

    def run_len(run):
        return sum(math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) for i in range(run[0], run[1] + 1))

    work = [i for i, k in enumerate(kinds) if k == "work"]
    ferry_runs = _straight_runs(pts, kinds, "ferry")
    legs = (
        ([r for r in ferry_runs if not work or r[1] < work[0]], 0.65),
        ([r for r in ferry_runs if work and r[0] > work[-1]], 0.35),
    )
    for leg, frac in legs:
        if leg:
            a, b = max(leg, key=run_len)
            if run_len((a, b)) >= min_len:
                _arrowhead(ax, pts[a : b + 2], color, size, frac)

    lines = _straight_runs(pts, kinds, "work")
    if not lines:
        return
    full = max(min_len, 0.5 * max(run_len(r) for r in lines))
    total = sum(run_len(r) for r in lines)
    chosen = []
    for q in quantiles:
        acc = 0.0
        for n, run in enumerate(lines):
            acc += run_len(run)
            if acc >= q * total:
                near = sorted(range(len(lines)), key=lambda m: abs(m - n))
                pick = next((lines[m] for m in near if run_len(lines[m]) >= full), None)
                if pick is not None and pick not in chosen:
                    chosen.append(pick)
                break
    for a, b in chosen:
        _arrowhead(ax, pts[a : b + 2], color, size, 0.62)


def draw_plan(
    ax,
    cd,
    conv,
    routes,
    order,
    drone_colors,
    show_transit=True,
    lw=0.7,
    arrow_size=5,
    arrow_min_len=0.15,
    arrow_quantiles=(0.2, 0.5, 0.8),
):
    draw_campaign(ax, cd, conv, hole_lw=0.8)
    used_ids = set()
    for fr in routes:
        for flight in fr["waypoints"]:
            if not flight:
                continue
            did = flight[0]["drone"]["id"]
            used_ids.add(did)
            color = drone_colors.get(did, ("#7f7f7f", str(did)))[0]
            pts = conv([[w["lon"], w["lat"]] for w in flight])
            kinds = classify_segments(flight)
            for i, kind in enumerate(kinds):
                if kind == "work":
                    style = dict(lw=lw, alpha=0.95, **STYLE_WORK)
                elif kind == "ferry":
                    style = dict(lw=lw * 0.75, alpha=0.85, **STYLE_FERRY)
                else:
                    style = dict(lw=lw * 1.15, alpha=1.0, **STYLE_DETOUR)
                ax.plot(
                    [pts[i][0], pts[i + 1][0]],
                    [pts[i][1], pts[i + 1][1]],
                    color=color,
                    zorder=4,
                    solid_capstyle="round",
                    **style,
                )
            _direction_arrows(ax, pts, kinds, color, arrow_size, arrow_min_len, arrow_quantiles)
        # truck stops
        for x, y in conv(fr["car_waypoints"]):
            ax.plot(x, y, marker="s", color="black", ms=2.5, zorder=6)
    if show_transit:
        for k in range(len(order)):
            fd = cd["fields_data"][order[k]]
            centre = [
                sum(p[0] for p in fd["field"]) / len(fd["field"]),
                sum(p[1] for p in fd["field"]) / len(fd["field"]),
            ]
            ax.annotate(
                str(k + 1),
                conv([centre])[0],
                fontsize=7,
                fontweight="bold",
                ha="center",
                va="center",
                color="black",
                zorder=7,
                bbox=dict(boxstyle="circle,pad=0.15", fc="white", ec="black", lw=0.8, alpha=0.9),
            )
            if k + 1 < len(order):
                a = conv([cd["fields_data"][order[k]]["road"][-1]])[0]
                b = conv([cd["fields_data"][order[k + 1]]["road"][0]])[0]
                ax.annotate(
                    "",
                    xy=b,
                    xytext=a,
                    arrowprops=dict(arrowstyle="->", color="black", lw=1.0, ls="--", alpha=0.7),
                    zorder=5,
                )
    ax.set_aspect("equal")
    return used_ids


def _frame_field(ax, cd, conv, field_idx, pad):
    x0, y0, x1, y1 = fields_bbox(cd, conv, [field_idx], pad)
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)


def _field_area(fd):
    pts = fd["field"]
    return abs(
        sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))
    )


def fig_example_plan(main_role="C5size", zoom_role="C5holes", big_role="C3big", outdir=FIG_DIR, results=RESULTS):
    from scripts.ga_multi_common import load_campaign

    rec_main = best_canonical_rec(main_role, results)
    rec_zoom = best_canonical_rec(zoom_role, results)
    rec_big = best_canonical_rec(big_role, results)
    if rec_main is None or rec_zoom is None:
        print("no canonical records yet -- skipping fig9")
        return
    drone_colors = resolve_drone_colors()

    ncols = 3 if rec_big is not None else 2
    ratios = [1.5, 1, 1] if rec_big is not None else [1.5, 1]
    plt.rcParams.update({"font.size": 8, "xtick.labelsize": 7, "ytick.labelsize": 7, "hatch.linewidth": 0.5})
    fig, axes = plt.subplots(1, ncols, figsize=(7.16, 3.35), gridspec_kw={"width_ratios": ratios})
    ax1, ax2 = axes[0], axes[1]

    # (a) full campaign plan
    cd = load_campaign(MANIFEST[main_role])
    conv = campaign_geo(cd)
    routes = reconstruct_routes(cd, rec_main["best_ind"], rec_main["best_order"])
    used = draw_plan(
        ax1,
        cd,
        conv,
        routes,
        rec_main["best_order"],
        drone_colors,
        lw=0.6,
        arrow_size=6,
        arrow_min_len=0.2,
        arrow_quantiles=(0.25, 0.75),
    )
    ax1.set_title(
        f"(a) {DISPLAY.get(main_role, main_role)}: best plan, ${rec_main['best_fit']:.0f}",
        fontsize=8,
        loc="left",
    )
    ax1.set_xlabel("km")
    ax1.set_ylabel("km")

    # (b) zoom: the obstacle field with the most obstacles
    cdz = load_campaign(MANIFEST[zoom_role])
    convz = campaign_geo(cdz)
    zoom_field = max(range(len(cdz["fields_data"])), key=lambda i: len(cdz["fields_data"][i]["holes"]))
    routesz = reconstruct_routes(cdz, rec_zoom["best_ind"], rec_zoom["best_order"])
    routesz = [r for r in routesz if r["field_idx"] == zoom_field]
    usedz = draw_plan(
        ax2,
        cdz,
        convz,
        routesz,
        [zoom_field],
        drone_colors,
        show_transit=False,
        lw=0.9,
        arrow_size=7.5,
        arrow_min_len=0.12,
    )
    _frame_field(ax2, cdz, convz, zoom_field, 0.2)
    ax2.set_title(f"(b) {DISPLAY.get(zoom_role, zoom_role)}: obstacle field", fontsize=8, loc="left")
    ax2.set_xlabel("km")

    # (c) the largest field of the big campaign: several drones cover one field concurrently
    usedb = set()
    if rec_big is not None:
        ax3 = axes[2]
        cdb = load_campaign(MANIFEST[big_role])
        convb = campaign_geo(cdb)
        big_field = max(range(len(cdb["fields_data"])), key=lambda i: _field_area(cdb["fields_data"][i]))
        routesb = reconstruct_routes(cdb, rec_big["best_ind"], rec_big["best_order"])
        routesb = [r for r in routesb if r["field_idx"] == big_field]
        usedb = draw_plan(
            ax3,
            cdb,
            convb,
            routesb,
            [big_field],
            drone_colors,
            show_transit=False,
            lw=0.8,
            arrow_size=7.5,
            arrow_min_len=0.25,
        )
        _frame_field(ax3, cdb, convb, big_field, 0.28)
        ax3.set_title(f"(c) {DISPLAY.get(big_role, big_role)}: ~780 ha field", fontsize=8, loc="left")
        ax3.set_xlabel("km")

    # Two-row key under the panels: what the colours mean (drone classes and
    # the map symbols), then what the line styles mean.
    seen = used | usedz | usedb
    colour_key = [
        Line2D([], [], color=drone_colors[d][0], lw=2, label=drone_colors[d][1]) for d in drone_colors if d in seen
    ]
    colour_key += [
        Line2D([], [], color="black", marker="s", ls="none", ms=3.5, label="Truck stop"),
        Line2D([], [], color=ROAD_COLOR, lw=2.0, label="Service road"),
        MplPolygon([[0, 0]], closed=True, lw=0.6, label="Obstacle", **OBSTACLE_STYLE),
    ]
    style_key = [
        Line2D([], [], color="black", lw=1.1, label="Working segment", **STYLE_WORK),
        Line2D([], [], color="black", lw=0.85, label="Ferry leg (truck stop to sweep and back)", **STYLE_FERRY),
        Line2D([], [], color="black", lw=1.25, label="Obstacle detour", **STYLE_DETOUR),
        Line2D([], [], color="black", mec="black", mew=0.25, marker=">", ls="none", ms=3.5, label="Flight direction"),
        Line2D([], [], color="black", lw=1.0, ls="--", alpha=0.7, marker=">", ms=3, label="Truck transit"),
    ]
    fig.tight_layout(pad=0.4, rect=(0, 0.115, 1, 1))
    key_style = dict(
        fontsize=6.3, loc="lower center", frameon=False, handlelength=2.6, columnspacing=1.3, handletextpad=0.5
    )
    fig.legend(handles=colour_key, ncol=len(colour_key), bbox_to_anchor=(0.5, 0.052), **key_style)
    fig.legend(handles=style_key, ncol=len(style_key), bbox_to_anchor=(0.5, 0.0), **key_style)
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    fig.savefig(outdir / "fig9_example_plan.png", dpi=300)
    plt.close(fig)
    print(f"-> {outdir / 'fig9_example_plan.png'}")


# --- Real-boundary case study -------------------------------------------------


def _tint(color, share=0.4):
    """Blend a "#rrggbb" colour with white (share of the colour that is kept)."""
    rgb = (int(color[i : i + 2], 16) for i in (1, 3, 5))
    return "#{:02x}{:02x}{:02x}".format(*(round(255 - share * (255 - c)) for c in rgb))


def _centroid(xy):
    return sum(p[0] for p in xy) / len(xy), sum(p[1] for p in xy) / len(xy)


def _clip_segment(a, b, box):
    """Part of the segment a-b inside box = (x0, y0, x1, y1), or None (Liang-Barsky)."""
    x0, y0, x1, y1 = box
    dx, dy = b[0] - a[0], b[1] - a[1]
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, a[0] - x0), (dx, x1 - a[0]), (-dy, a[1] - y0), (dy, y1 - a[1])):
        if abs(p) < 1e-12:
            if q < 0:
                return None
            continue
        if p < 0:
            t0 = max(t0, q / p)
        else:
            t1 = min(t1, q / p)
    if t0 >= t1:
        return None
    return (a[0] + t0 * dx, a[1] + t0 * dy), (a[0] + t1 * dx, a[1] + t1 * dy)


def best_decomposed_rec(role, results):
    """Best record of the decomposed planner (method "cc") of a campaign, or None.

    Base-variant runs at the standard budget of 40 generations are preferred;
    runs at another budget are used only when there is no such run.
    """
    results = Path(results)
    if not results.exists():
        return None
    recs = []
    with open(results, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except ValueError:  # a line that is still being written
                continue
            if "error" in r or r.get("best_ind") is None:
                continue
            if r["role"] == role and r["method"] == "cc" and r.get("variant", "base") == "base":
                recs.append(r)
    recs = [r for r in recs if r.get("ngen") == 40] or recs
    return min(recs, key=lambda r: r["best_fit"]) if recs else None


def development_plan(role):
    """A quick decomposed-planner run (10 generations of 20 plans) to draw a figure before the results exist."""
    from scripts.exp_run import run_one

    return run_one(
        dict(
            max_working_speed=7,
            borderline_time=8,
            max_time=14,
            mutation_chance=0.1,
            role=role,
            campaign_id=MANIFEST[role],
            method="cc",
            crossover="ox",
            mutation="inversion",
            ablation="fixed_order",
            truck_speed=None,
            seed=0,
            ngen=10,
            pop=20,
            variant="base",
        )
    )


def zoom_fields(cd, conv, max_gap_km=1.5):
    """Parcels of the zoom panel of the case study.

    The most compact triple of parcels (smallest largest distance between
    centroids), plus every parcel with an obstacle whose bounding box lies
    within max_gap_km of that triple.
    """
    n = cd["num_fields"]
    if n <= 3:
        return list(range(n))
    cents = [_centroid(conv(fd["field"])) for fd in cd["fields_data"]]

    def spread(triple):
        return max(math.dist(cents[i], cents[j]) for i, j in itertools.combinations(triple, 2))

    zoom = list(min(itertools.combinations(range(n), 3), key=spread))
    x0, y0, x1, y1 = fields_bbox(cd, conv, zoom, 0.0)
    for i, fd in enumerate(cd["fields_data"]):
        if fd["holes"] and i not in zoom:
            bx0, by0, bx1, by1 = fields_bbox(cd, conv, [i], 0.0)
            if max(bx0 - x1, x0 - bx1, by0 - y1, y0 - by1, 0.0) <= max_gap_km:
                zoom.append(i)
    return zoom


def dominant_drone(flights, conv):
    """Id of the drone that flies the largest working length among the sorties of one field."""
    worked = {}
    for flight in flights:
        pts = conv([[w["lon"], w["lat"]] for w in flight])
        kinds = classify_segments(flight)
        length = sum(math.dist(pts[i], pts[i + 1]) for i, k in enumerate(kinds) if k == "work")
        did = flight[0]["drone"]["id"]
        worked[did] = worked.get(did, 0.0) + length
    return max(worked, key=worked.get) if worked else None


def _text_box(xy, text, fontsize, km_per_inch, ha="center", pad=0.012):
    """Approximate extent of a one-line label as a shapely box; xy is its anchor (vertical centre), km."""
    w = (0.6 * fontsize * len(text) / 72 + 2 * pad) * km_per_inch
    h = (1.25 * fontsize / 72 + 2 * pad) * km_per_inch
    x0 = xy[0] - {"left": 0.0, "center": w / 2, "right": w}[ha]
    return shapely_box(x0, xy[1] - h / 2, x0 + w, xy[1] + h / 2)


def _placement_score(geom, blockers, enough):
    """Score of a label position: its clearance from the blockers, capped at enough;
    if it covers some of them, minus their total weight (in units of enough)."""
    covered = sum(weight for g, weight in blockers if geom.intersects(g))
    if covered:
        return -covered * enough
    return min([geom.distance(g) for g, _ in blockers] + [enough])


def _axes_box(ax):
    """Limits of the axes as (x0, y0, x1, y1)."""
    (x0, x1), (y0, y1) = sorted(ax.get_xlim()), sorted(ax.get_ylim())
    return x0, y0, x1, y1


def _transit_legs(cd, conv, order):
    """Straight transit legs of a visit order: (road exit of a field, road entry of the next one), km."""
    fields = cd["fields_data"]
    return [(conv([fields[a]["road"][-1]])[0], conv([fields[b]["road"][0]])[0]) for a, b in zip(order, order[1:])]


def obstacle_notes(ax, cd, conv, order, field_indices, km_per_inch):
    """Point at the obstacles of the given fields with a short note; returns the geometries of the notes.

    An obstacle of a few tens of metres is a few pixels wide in a campaign
    panel. The note goes to the side where it keeps clear of the parcels,
    of the roads and of the transit arrows, inside the limits of the axes
    (which have to be set before the call).
    """
    panel = shapely_box(*_axes_box(ax))
    fields = cd["fields_data"]
    others = [(ShapelyPolygon(conv(fd["field"])), 2.0) for fd in fields]
    others += [(LineString(conv(fd["road"])), 1.0) for fd in fields]
    others += [(LineString(leg), 2.0) for leg in _transit_legs(cd, conv, order) if math.dist(*leg) > 1e-9]
    enough = 0.14 * km_per_inch
    placed = []
    for f in field_indices:
        for hole in fields[f]["holes"]:
            spot = _centroid(conv(hole))
            best = None
            # offsets of the note in inches; the far ones are used only when the near ones are taken
            for dx, dy in ((0.14, 0.05), (-0.14, -0.05), (0.14, -0.05), (-0.14, 0.05), (0.14, 0.2), (-0.14, -0.2)):
                note = (spot[0] + dx * km_per_inch, spot[1] + dy * km_per_inch)
                ha = "left" if dx > 0 else "right"
                geom = _text_box(note, "obstacle", NOTE_SIZE, km_per_inch, ha=ha)
                if not panel.contains(geom):
                    continue
                score = _placement_score(geom, others + [(g, 3.0) for g in placed], enough)
                score -= enough * (abs(dy) > 0.1)
                if best is None or score > best[0] + 1e-9:
                    best = (score, note, ha, geom)
            if best is None:
                continue
            _, note, ha, geom = best
            ax.annotate(
                "obstacle",
                spot,
                xytext=note,
                fontsize=NOTE_SIZE,
                ha=ha,
                va="center",
                zorder=8,
                arrowprops=dict(arrowstyle="-", lw=0.5, color="black", shrinkA=0.5, shrinkB=2.0),
            )
            placed += [geom, LineString([spot, note])]
    return placed


def draw_transit(ax, cd, conv, order, label_min_len, km_per_inch, number_size=6.5, blockers=()):
    """Visit order and inter-field transit of a plan, on axes whose limits are already set.

    A dashed arrow joins the road exit of a field with the road entry of the
    next one. It shows the order of the visits, not the route of the truck.
    Where the campaign carries road-network distances, an arrow whose visible
    part is at least label_min_len km long is labelled with the driving distance
    (math.inf: no labels).
    Circled numbers beside the parcels give the visit order.

    Labels and numbers are placed greedily at the candidate position with the
    largest clearance from the parcels, the roads, the arrows, the labels placed
    before and the shapely geometries given in blockers (areas, such as text
    boxes, weigh more than lines when something has to be covered). A number
    that has to move away from its parcel is tied to it with a thin leader.
    """
    box = _axes_box(ax)
    road_km = cd.get("road_km")
    fields = cd["fields_data"]
    polys = [ShapelyPolygon(conv(fd["field"])) for fd in fields]
    # (geometry, weight): text and numbers 3, lines 1
    blockers = [(g, 3.0 if g.geom_type == "Polygon" else 1.0) for g in blockers]
    blockers += [(LineString(conv(fd["road"])), 1.0) for fd in fields]
    enough = 0.14 * km_per_inch  # more clearance than this does not make a position better

    arrows = {}  # leg index -> visible part of the arrow
    for k, (a, b) in enumerate(_transit_legs(cd, conv, order)):
        if math.dist(a, b) < 1e-9:
            continue
        ax.add_patch(
            FancyArrowPatch(
                a,
                b,
                arrowstyle="->",
                mutation_scale=6,
                lw=0.9,
                ls="--",
                color="black",
                alpha=0.7,
                shrinkA=1.5,
                shrinkB=1.5,
                zorder=5,
            )
        )
        seen = _clip_segment(a, b, box)
        if seen is not None and math.dist(*seen) > 1e-9:
            arrows[k] = seen

    for k, (p, q) in arrows.items():
        length = math.dist(p, q)
        if road_km is None or length < label_min_len:
            continue
        text = f"{road_km[order[k]][order[k + 1]]:.1f} km"
        x0, y0, x1, y1 = _text_box((0.0, 0.0), text, NOTE_SIZE, km_per_inch).bounds
        half_w, half_h = (x1 - x0) / 2, (y1 - y0) / 2
        nx, ny = -(q[1] - p[1]) / length, (q[0] - p[0]) / length
        if ny < 0:
            nx, ny = -nx, -ny
        off = half_w * abs(nx) + half_h * abs(ny) + 0.01 * km_per_inch  # the label clears its own arrow
        others = blockers + [(g, 2.0) for g in polys]
        # a label on or next to another arrow would be read as the distance of that arrow
        near = 0.04 * km_per_inch
        others += [(LineString(seg).buffer(near), 2.0) for j, seg in arrows.items() if j != k]
        best = None
        for t in sorted((i / 20 for i in range(3, 18)), key=lambda t: abs(t - 0.5)):
            for side in (1, -1):
                cx = p[0] + t * (q[0] - p[0]) + side * off * nx
                cy = p[1] + t * (q[1] - p[1]) + side * off * ny
                if cx - half_w < box[0] or cx + half_w > box[2] or cy - half_h < box[1] or cy + half_h > box[3]:
                    continue
                geom = shapely_box(cx - half_w, cy - half_h, cx + half_w, cy + half_h)
                score = _placement_score(geom, others, enough) - 0.3 * enough * abs(t - 0.5)
                if best is None or score > best[0] + 1e-9:
                    best = (score, cx, cy, geom)
        if best is None:
            continue
        ax.text(
            best[1],
            best[2],
            text,
            ha="center",
            va="center",
            fontsize=NOTE_SIZE,
            zorder=8,
            bbox=dict(boxstyle="round,pad=0.1", fc="white", ec="none", alpha=0.85),
        )
        blockers.append((best[3], 3.0))

    blockers += [(LineString(seg), 1.0) for seg in arrows.values()]
    panel = shapely_box(*box)
    for k, f in enumerate(order):
        if not panel.contains(polys[f].centroid):
            continue
        radius = (0.085 if k + 1 < 10 else 0.115) * number_size / 6.5 * km_per_inch
        other_polys = [g for j, g in enumerate(polys) if j != f]
        others = blockers + [(g, 2.0) for g in other_polys]
        inner = polys[f].buffer(-0.04 * km_per_inch)  # a leader ends inside the parcel
        if inner.is_empty:
            inner = polys[f].representative_point()
        best = None
        for ring, gap in enumerate((1.45, 2.6, 4.0)):
            outline = polys[f].buffer(gap * radius).exterior
            for step in range(32):
                c = outline.interpolate(step / 32, normalized=True)
                if c.x - radius < box[0] or c.x + radius > box[2] or c.y - radius < box[1] or c.y + radius > box[3]:
                    continue
                # a ring farther from the parcel wins only when it is clearly freer
                score = _placement_score(c.buffer(radius), others, enough) - 0.35 * enough * ring
                leader = None
                if ring:
                    foot = nearest_points(inner, c)[0]
                    leader = LineString([(c.x, c.y), (foot.x, foot.y)])
                    crossed = sum(w for g, w in blockers if w > 1 and leader.intersects(g))
                    crossed += sum(2.0 for g in other_polys if leader.intersects(g))
                    score -= crossed * enough
                if best is None or score > best[0] + 1e-9:
                    best = (score, c, leader)
        if best is None:
            continue
        _, c, leader = best
        if leader is not None:
            (x0, y0), (x1, y1) = leader.coords
            ax.plot([x0, x1], [y0, y1], color="black", lw=0.45, zorder=6.5)
            ax.plot(x1, y1, marker="o", color="black", ms=1.3, zorder=6.5)
            blockers.append((leader, 1.0))
        ax.text(
            c.x,
            c.y,
            str(k + 1),
            fontsize=number_size,
            fontweight="bold",
            ha="center",
            va="center",
            color="black",
            zorder=7,
            bbox=dict(boxstyle="circle,pad=0.15", fc="white", ec="black", lw=0.7, alpha=0.92),
        )
        blockers.append((c.buffer(radius), 3.0))


def fig_real_case(role=REAL_ROLE, outdir=FIG_DIR, results=REAL_RESULTS, dev_plan=False):
    if role not in MANIFEST:
        print(f"campaign {role} is not in the manifest -- skipping fig10")
        return
    from scripts.ga_multi_common import load_campaign

    rec = best_decomposed_rec(role, results)
    if rec is None and dev_plan:
        print(f"no decomposed-planner record in {results}: drawing a quick development plan instead")
        rec = development_plan(role)
    if rec is None:
        print(f"no decomposed-planner record in {results} -- skipping fig10 (--dev_plan draws a quick plan)")
        return

    cd = load_campaign(MANIFEST[role])
    conv = campaign_geo(cd)
    order = rec["best_order"]
    routes = reconstruct_routes(cd, rec["best_ind"], order)
    drone_colors = resolve_drone_colors()
    zoom = zoom_fields(cd, conv)

    # Both panels have the same height; their widths follow from the extents.
    box_a = fields_bbox(cd, conv, range(cd["num_fields"]), 0.75)
    box_b = fields_bbox(cd, conv, zoom, 0.28)
    asp_a = (box_a[2] - box_a[0]) / (box_a[3] - box_a[1])
    asp_b = (box_b[2] - box_b[0]) / (box_b[3] - box_b[1])
    fig_w, legend_w, margins = 7.16, 1.5, 1.3  # inches; margins: tick labels, axis labels, gaps
    height = (fig_w - legend_w - margins) / (asp_a + asp_b)
    fig_h = height + 0.66
    plt.rcParams.update({"font.size": 8, "xtick.labelsize": 7, "ytick.labelsize": 7, "hatch.linewidth": 0.5})
    fig = plt.figure(figsize=(fig_w, fig_h))
    gs = fig.add_gridspec(
        1,
        3,
        width_ratios=[asp_a * height, asp_b * height, legend_w],
        left=0.5 / fig_w,
        right=0.995,
        bottom=0.4 / fig_h,
        top=1 - 0.26 / fig_h,
        wspace=0.19,
    )
    ax1, ax2, ax_key = (fig.add_subplot(gs[0, i]) for i in range(3))

    # (a) the whole campaign: parcels tinted by the drone class that flies them
    faces = {}
    for fr in routes:
        did = dominant_drone(fr["waypoints"], conv)
        if did in drone_colors:
            faces[fr["field_idx"]] = _tint(drone_colors[did][0])
    draw_campaign(ax1, cd, conv, field_lw=0.7, road_lw=1.7, hole_lw=0.5, field_faces=faces)
    for fr in routes:
        for x, y in conv(fr["car_waypoints"]):
            ax1.plot(x, y, marker="s", color="black", ms=1.6, zorder=6)
    ax1.set_xlim(box_a[0], box_a[2])
    ax1.set_ylim(box_a[1], box_a[3])
    scale_a = (box_a[3] - box_a[1]) / height
    ax1.add_patch(
        Rectangle(
            (box_b[0], box_b[1]),
            box_b[2] - box_b[0],
            box_b[3] - box_b[1],
            fill=False,
            edgecolor=ZOOM_COLOR,
            lw=0.8,
            zorder=9,
        )
    )
    tag = (box_b[0] - 0.03 * scale_a, box_b[3] - 0.07 * scale_a)
    ax1.text(*tag, "(b)", color=ZOOM_COLOR, fontsize=6.5, ha="right", va="center", zorder=9)
    blockers = [shapely_box(*box_b).exterior, _text_box(tag, "(b)", 6.5, scale_a, ha="right")]
    blockers += obstacle_notes(ax1, cd, conv, order, range(cd["num_fields"]), scale_a)
    draw_transit(ax1, cd, conv, order, label_min_len=1.2, km_per_inch=scale_a, blockers=blockers)
    ax1.set_title(
        f"(a) {DISPLAY.get(role, 'R12-real')}: decomposed plan, ${rec['best_fit']:.0f}", fontsize=8, loc="left"
    )
    ax1.set_xlabel("km")
    ax1.set_ylabel("km")

    # (b) zoom: full routes on neighbouring parcels
    routes_b = [fr for fr in routes if fr["field_idx"] in zoom]
    draw_plan(ax2, cd, conv, routes_b, order, drone_colors, show_transit=False, lw=0.9, arrow_size=7, arrow_min_len=0.1)
    ax2.set_xlim(box_b[0], box_b[2])
    ax2.set_ylim(box_b[1], box_b[3])
    scale_b = (box_b[3] - box_b[1]) / height
    blockers = []
    for fr in routes_b:
        for flight in fr["waypoints"]:
            if len(flight) > 1:
                blockers.append(LineString(conv([[w["lon"], w["lat"]] for w in flight])))
    blockers += obstacle_notes(ax2, cd, conv, order, zoom, scale_b)
    # no distance labels here: the legs that leave the panel are labelled in (a)
    draw_transit(ax2, cd, conv, order, label_min_len=math.inf, km_per_inch=scale_b, blockers=blockers)
    for spine in ax2.spines.values():
        spine.set_edgecolor(ZOOM_COLOR)
    ax2.set_title(f"(b) Zoom: routes on {len(zoom)} parcels", fontsize=8, loc="left")
    ax2.set_xlabel("km")

    # shared key in the third column
    used = {flight[0]["drone"]["id"] for fr in routes for flight in fr["waypoints"] if flight}
    kinds = {k for fr in routes_b for flight in fr["waypoints"] for k in classify_segments(flight)}
    handles = [
        (
            Patch(facecolor=_tint(drone_colors[d][0]), edgecolor="black", lw=0.6),
            Line2D([], [], color=drone_colors[d][0], lw=2),
        )
        for d in drone_colors
        if d in used
    ]
    labels = [drone_colors[d][1] for d in drone_colors if d in used]
    extra = [
        (Line2D([], [], color="black", lw=1.1, **STYLE_WORK), "Working segment"),
        (Line2D([], [], color="black", lw=0.85, **STYLE_FERRY), "Ferry leg (truck stop\nto sweep and back)"),
    ]
    if "detour" in kinds:
        extra.append((Line2D([], [], color="black", lw=1.25, **STYLE_DETOUR), "Obstacle detour"))
    extra += [
        (Line2D([], [], color="black", mec="black", mew=0.25, marker=">", ls="none", ms=3.5), "Flight direction"),
        (Line2D([], [], color="black", marker="s", ls="none", ms=3.5), "Truck stop"),
        (Line2D([], [], color=ROAD_COLOR, lw=2.0), "Service road"),
        (MplPolygon([[0, 0]], closed=True, lw=0.6, **OBSTACLE_STYLE), "Obstacle"),
        (
            Line2D([], [], color="black", marker="o", mfc="white", mec="black", mew=0.7, ls="none", ms=6.5),
            "Visit order",
        ),
        (
            Line2D([], [], color="black", lw=1.0, ls="--", alpha=0.7, marker=">", ms=3),
            "Transit between fields\n(arrow: order of visits;\nlabel: driving distance\non the road network)",
        ),
        (Patch(facecolor="none", edgecolor=ZOOM_COLOR, lw=0.8), "Area of panel (b)"),
    ]
    handles += [h for h, _ in extra]
    labels += [text for _, text in extra]
    ax_key.axis("off")
    ax_key.legend(
        handles,
        labels,
        handler_map={tuple: HandlerTuple(ndivide=None, pad=0.4)},
        loc="center left",
        bbox_to_anchor=(-0.08, 0.5),
        fontsize=6.3,
        frameon=False,
        handlelength=2.6,
        handletextpad=0.6,
        labelspacing=0.75,
        borderaxespad=0.0,
    )

    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    fig.savefig(outdir / "fig12_real_case.png", dpi=300)
    plt.close(fig)
    print(f"-> {outdir / 'fig12_real_case.png'} (plan: {rec['method']}, seed {rec['seed']}, ngen {rec['ngen']})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--outdir", default=str(FIG_DIR), help="directory for the PNG files")
    ap.add_argument("--results", default=str(RESULTS), help="result file with the canonical GA records")
    ap.add_argument("--real_results", default=str(REAL_RESULTS), help="result file of the real-boundary case study")
    ap.add_argument("--only", choices=["gallery", "plan", "real"], default=None, help="draw only one of the figures")
    ap.add_argument(
        "--dev_plan",
        action="store_true",
        help="fig10: if there is no decomposed-planner record yet, draw a quick development plan",
    )
    args = ap.parse_args()
    if args.only in (None, "gallery"):
        fig_campaign_gallery(args.outdir)
    if args.only in (None, "plan"):
        fig_example_plan(outdir=args.outdir, results=args.results)
    if args.only in (None, "real"):
        fig_real_case(outdir=args.outdir, results=args.real_results, dev_plan=args.dev_plan)


if __name__ == "__main__":
    main()
