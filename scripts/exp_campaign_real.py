"""Add the real-boundary campaign R12real (case study with real parcels).

Twelve agricultural parcels south of Astana, Kazakhstan (about 50.88-51.00 N,
71.33-71.49 E), taken from OpenStreetMap: the parcel boundaries are
landuse=farmland ways, every service road is the stretch of the nearest mapped
road that runs alongside the parcel, and the truck distances between the
fields are driving distances over the road network (OSRM), not straight lines.
Fleet, grid step, prices and truck speed are those of the synthetic campaigns.

Data. The processed data are stored in experiments/real_case/ and the campaign
is built from these files, without network access:
    fields.geojson   parcel polygons and service-road polylines
    road_km.json     road-network and geodesic distance matrices
    osm_raw.json     the OpenStreetMap elements as downloaded
With --fetch the script downloads the pinned OpenStreetMap elements again
(Overpass API), repeats the processing, queries the OSRM table service and
rewrites the three files. OpenStreetMap changes over time, so a new download
can differ from the stored snapshot. experiments/real_case/README.md describes
the selection rules and the processing.

Additive and idempotent: only touches the campaign EXP:R12real and its fields
EXP:real-XX, sets the key R12real in scripts/exp_manifest.json and the key
EXP:R12real in scripts/exp_road_km.json (read by ga_multi_common.load_campaign).

Run: venv39/Scripts/python.exe scripts/exp_campaign_real.py
     venv39/Scripts/python.exe scripts/exp_campaign_real.py --fetch
"""

import argparse
import datetime
import json
import math
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "swarmown.settings")
import django

django.setup()

from django.contrib.auth.models import User  # noqa: E402
from shapely.geometry import LineString, Polygon  # noqa: E402
from shapely.ops import substring  # noqa: E402

from mainapp.models import Campaign, CampaignField, Field  # noqa: E402
from mainapp.utils import calc_vincenty  # noqa: E402
from scripts.exp_campaigns import (  # noqa: E402
    EXP_USER,
    GRID_STEP,
    HOURLY_PRICE,
    MANIFEST_PATH,
    START_PRICE,
    TRUCK_SPEED,
    get_fleet,
)

HERE = Path(__file__).resolve().parent
DATA_DIR = HERE.parent / "experiments" / "real_case"
FIELDS_PATH = DATA_DIR / "fields.geojson"
MATRIX_PATH = DATA_DIR / "road_km.json"
RAW_PATH = DATA_DIR / "osm_raw.json"
ROAD_KM_PATH = HERE / "exp_road_km.json"

ROLE = "R12real"
CAMPAIGN_NAME = f"EXP:{ROLE}"
FIELD_PREFIX = "real-"
ATTRIBUTION = "© OpenStreetMap contributors, ODbL 1.0"

# (OpenStreetMap way id of the parcel, way id of its service road), in
# ascending order of the parcel id. This is also the default (storage) order of
# the fields in the campaign. The list is the result of the selection rules in
# experiments/real_case/README.md, applied to the data of 2026-12-08.
SELECTED = [
    (681592127, 1194684032),
    (693483475, 1221899320),
    (693498091, 1357683146),
    (693498092, 1357683146),
    (693498096, 618567316),
    (693498105, 1101277900),
    (694201253, 999812962),
    (694201302, 1193507866),
    (727363965, 1196659725),
    (727365909, 999812962),
    (727450494, 1411051239),
    (727450495, 1411051239),
]
# The only mapped obstacle inside the selected parcels: a power-line tower
# (OpenStreetMap node), kept as a square no-fly zone around the node.
TOWERS = {694201302: 11563862312}  # parcel way id -> node id
TOWER_HALF_SIDE_M = 20.0

OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]
OSRM_ENDPOINT = "https://router.project-osrm.org"
USER_AGENT = "field-coverage-research/1.0 (python-urllib)"

# Processing parameters (km unless stated otherwise).
SIMPLIFY_FIELD = 0.010  # Douglas-Peucker tolerance for the parcel boundary
SIMPLIFY_ROAD = 0.005  # and for the service road
MAX_FIELD_VERTICES = 20
ROAD_CORRIDOR = 0.25  # the road stretch within this distance of the parcel
ROAD_MIN_LENGTH = 0.2
ROAD_MAX_LENGTH = 1.5

# Local equirectangular projection (km) for the geometric processing; the
# region is about 15 km across, so the distortion is negligible.
LAT0 = 50.94
KX = 111.32 * math.cos(math.radians(LAT0))
KY = 110.57


def to_xy(lat, lon):
    return (lon * KX, lat * KY)


def to_latlon(x, y):
    return [round(y / KY, 7), round(x / KX, 7)]


# --- Download ---------------------------------------------------------------


def _http_json(url, data=None, timeout=180):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def overpass_query():
    way_ids = sorted({i for pair in SELECTED for i in pair})
    node_ids = sorted(TOWERS.values())
    return (
        "[out:json][timeout:60];\n(\n"
        f"  way(id:{','.join(str(i) for i in way_ids)});\n"
        f"  node(id:{','.join(str(i) for i in node_ids)});\n"
        ");\nout geom;"
    )


def fetch_osm(rounds=5):
    """Download the pinned ways and nodes. Returns the reduced raw data."""
    body = urllib.parse.urlencode({"data": overpass_query()}).encode()
    answer, last_error = None, None
    for attempt in range(rounds):
        for endpoint in OVERPASS_ENDPOINTS:
            try:
                answer = _http_json(endpoint, data=body)
                break
            except Exception as error:  # public servers fail in many ways
                last_error = error
                print(f"  Overpass request failed at {endpoint}: {error!r}")
        if answer is not None:
            break
        time.sleep(20 * (attempt + 1))
    if answer is None:
        raise RuntimeError(f"no Overpass server answered: {last_error!r}")

    ways, nodes = {}, {}
    for element in answer["elements"]:
        if element["type"] == "way":
            ways[element["id"]] = {
                "tags": element.get("tags", {}),
                "geometry": [[p["lat"], p["lon"]] for p in element["geometry"]],
            }
        elif element["type"] == "node":
            nodes[element["id"]] = {"tags": element.get("tags", {}), "lat": element["lat"], "lon": element["lon"]}
    missing = [i for pair in SELECTED for i in pair if i not in ways] + [i for i in TOWERS.values() if i not in nodes]
    if missing:
        raise RuntimeError(f"OpenStreetMap elements not found any more: {sorted(set(missing))}")
    return {
        "attribution": ATTRIBUTION,
        "fetched": datetime.date.today().isoformat(),
        "osm_timestamp": answer.get("osm3s", {}).get("timestamp_osm_base"),
        "overpass_query": overpass_query(),
        "ways": {str(k): v for k, v in sorted(ways.items())},
        "nodes": {str(k): v for k, v in sorted(nodes.items())},
    }


# --- Processing -------------------------------------------------------------


def simplify_field(latlon):
    """Parcel boundary as a valid simple polygon with at most 20 vertices."""
    polygon = Polygon([to_xy(lat, lon) for lat, lon in latlon])
    if not polygon.is_valid:
        raise ValueError("parcel boundary is not a valid polygon")
    tolerance = SIMPLIFY_FIELD
    simple = polygon.simplify(tolerance, preserve_topology=True)
    while len(simple.exterior.coords) - 1 > MAX_FIELD_VERTICES:
        tolerance += 0.005
        simple = polygon.simplify(tolerance, preserve_topology=True)
    if not simple.is_valid or simple.geom_type != "Polygon":
        raise ValueError("simplified parcel boundary is not a valid polygon")
    return simple


def service_road(road_latlon, field_polygon):
    """The stretch of the road way that runs alongside the parcel.

    The way is clipped to a corridor of 250 m around the parcel; of several
    pieces the one closest to the parcel is kept. A stretch longer than 1.5 km
    is cut to 1.5 km centred on the point closest to the parcel centroid. The
    stretch is oriented west to east, or south to north when it deviates less
    than 20 degrees from the meridian.
    """
    line = LineString([to_xy(lat, lon) for lat, lon in road_latlon])
    near = line.intersection(field_polygon.buffer(ROAD_CORRIDOR))
    pieces = [g for g in getattr(near, "geoms", [near]) if g.geom_type == "LineString" and g.length > 0]
    if not pieces:
        raise ValueError("the road does not come within 250 m of the parcel")
    piece = min(pieces, key=lambda g: (round(g.distance(field_polygon), 6), -g.length))
    if piece.length > ROAD_MAX_LENGTH:
        centre = piece.project(field_polygon.centroid)
        start = min(max(centre - ROAD_MAX_LENGTH / 2.0, 0.0), piece.length - ROAD_MAX_LENGTH)
        piece = substring(piece, start, start + ROAD_MAX_LENGTH)
    piece = piece.simplify(SIMPLIFY_ROAD, preserve_topology=False)
    if piece.length < ROAD_MIN_LENGTH:
        raise ValueError(f"road stretch of {piece.length * 1000:.0f} m is shorter than 200 m")
    coords = list(piece.coords)
    dx = coords[-1][0] - coords[0][0]
    dy = coords[-1][1] - coords[0][1]
    meridional = abs(dx) < abs(dy) * math.tan(math.radians(20.0))
    if (meridional and dy < 0) or (not meridional and dx < 0):
        coords.reverse()
    return LineString(coords)


def path_km(latlon):
    return sum(calc_vincenty(latlon[i], latlon[i + 1]) or 0.0 for i in range(len(latlon) - 1))


def process(raw):
    """Turn the downloaded elements into the GeoJSON feature collection."""
    features = []
    for index, (field_id, road_id) in enumerate(SELECTED, start=1):
        name = f"{FIELD_PREFIX}{index:02d}"
        field_way = raw["ways"][str(field_id)]
        road_way = raw["ways"][str(road_id)]
        polygon = simplify_field(field_way["geometry"])
        road = service_road(road_way["geometry"], polygon)

        ring = [to_latlon(x, y) for x, y in polygon.exterior.coords]  # closed
        rings = [[[lon, lat] for lat, lon in ring]]
        holes_info = []
        if field_id in TOWERS:
            node = raw["nodes"][str(TOWERS[field_id])]
            cx, cy = to_xy(node["lat"], node["lon"])
            h = TOWER_HALF_SIDE_M / 1000.0
            square = Polygon([(cx - h, cy - h), (cx + h, cy - h), (cx + h, cy + h), (cx - h, cy + h)])
            if not polygon.contains(square):
                raise ValueError(f"the tower zone is not inside parcel {field_id}")
            hole = [to_latlon(x, y) for x, y in square.exterior.coords]
            rings.append([[lon, lat] for lat, lon in hole])
            holes_info.append(
                {
                    "source": f"OpenStreetMap node {TOWERS[field_id]} (power={node['tags'].get('power', 'tower')})",
                    "shape": f"square of {2 * TOWER_HALF_SIDE_M:.0f} m around the node",
                }
            )
        road_latlon = [to_latlon(x, y) for x, y in road.coords]
        road_length = path_km(road_latlon)
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "kind": "field",
                    "name": name,
                    "osm_way_id": field_id,
                    "landuse": field_way["tags"].get("landuse"),
                    "area_ha": round(polygon.area * 100.0, 1),
                    "vertices": len(ring) - 1,
                    "holes": holes_info,
                    "road_osm_way_id": road_id,
                    "road_highway": road_way["tags"].get("highway"),
                    "road_length_km": round(road_length, 3),
                    "road_distance_m": round(road.distance(polygon) * 1000.0),
                },
                "geometry": {"type": "Polygon", "coordinates": rings},
            }
        )
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "kind": "road",
                    "field": name,
                    "osm_way_id": road_id,
                    "highway": road_way["tags"].get("highway"),
                    "length_km": round(road_length, 3),
                },
                "geometry": {"type": "LineString", "coordinates": [[lon, lat] for lat, lon in road_latlon]},
            }
        )
    return {
        "type": "FeatureCollection",
        "name": ROLE,
        "attribution": ATTRIBUTION,
        "fetched": raw["fetched"],
        "osm_timestamp": raw.get("osm_timestamp"),
        "features": features,
    }


def field_specs(collection):
    """Per field: name, corners, holes and road as [lat, lon] lists."""
    roads = {
        f["properties"]["field"]: [[lat, lon] for lon, lat in f["geometry"]["coordinates"]]
        for f in collection["features"]
        if f["properties"]["kind"] == "road"
    }
    specs = []
    for f in collection["features"]:
        if f["properties"]["kind"] != "field":
            continue
        rings = f["geometry"]["coordinates"]
        specs.append(
            {
                "name": f["properties"]["name"],
                "properties": f["properties"],
                "corners": [[lat, lon] for lon, lat in rings[0][:-1]],
                "holes": [[[lat, lon] for lon, lat in ring[:-1]] for ring in rings[1:]],
                "road": roads[f["properties"]["name"]],
            }
        )
    return specs


# --- Road-network distances -------------------------------------------------


def fetch_matrix(specs):
    """Driving distances from every road exit to every road entry (OSRM)."""
    n = len(specs)
    exits = [s["road"][-1] for s in specs]
    entries = [s["road"][0] for s in specs]
    coords = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in exits + entries)
    url = (
        f"{OSRM_ENDPOINT}/table/v1/driving/{coords}"
        f"?sources={';'.join(str(i) for i in range(n))}"
        f"&destinations={';'.join(str(i) for i in range(n, 2 * n))}"
        "&annotations=distance"
    )
    answer = _http_json(url, timeout=120)
    if answer.get("code") != "Ok":
        raise RuntimeError(f"OSRM table service failed: {answer.get('code')} {answer.get('message')}")
    snap_exit = [s["distance"] for s in answer["sources"]]
    snap_entry = [d["distance"] for d in answer["destinations"]]
    road_km = [[0.0] * n for _ in range(n)]
    geodesic_km = [[0.0] * n for _ in range(n)]
    for a in range(n):
        for b in range(n):
            if a == b:
                continue
            metres = answer["distances"][a][b]
            if metres is None:
                raise RuntimeError(f"OSRM found no route from field {a} to field {b}")
            # the legs between the road end points and the routable network
            # (snapping distances) are added as straight lines
            road_km[a][b] = round((metres + snap_exit[a] + snap_entry[b]) / 1000.0, 4)
            geodesic_km[a][b] = round(calc_vincenty(exits[a], entries[b]) or 0.0, 4)
    return {
        "campaign": CAMPAIGN_NAME,
        "fields": [s["name"] for s in specs],
        "convention": "entry [a][b]: from the road exit of field a to the road entry of field b, km",
        "road_km": road_km,
        "geodesic_km": geodesic_km,
        "osrm": {
            "endpoint": OSRM_ENDPOINT,
            "service": "table/v1/driving, annotations=distance",
            "fetched": datetime.date.today().isoformat(),
            "snap_exit_m": [round(x, 1) for x in snap_exit],
            "snap_entry_m": [round(x, 1) for x in snap_entry],
        },
        "attribution": ATTRIBUTION,
    }


def matrix_summary(matrix):
    n = len(matrix["road_km"])
    ratios = [
        matrix["road_km"][a][b] / matrix["geodesic_km"][a][b]
        for a in range(n)
        for b in range(n)
        if a != b and matrix["geodesic_km"][a][b] > 0.2
    ]
    total_road = sum(sum(row) for row in matrix["road_km"])
    total_geo = sum(sum(row) for row in matrix["geodesic_km"])
    return {
        "pairs": len(ratios),
        "ratio_of_sums": total_road / total_geo,
        "ratio_median": sorted(ratios)[len(ratios) // 2],
        "ratio_min": min(ratios),
        "ratio_max": max(ratios),
    }


# --- Campaign ---------------------------------------------------------------


def _write_json(path, data):
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def build(specs, matrix):
    user, _ = User.objects.get_or_create(username=EXP_USER)
    Campaign.objects.filter(owner=user, name=CAMPAIGN_NAME).delete()
    Field.objects.filter(owner=user, name__startswith=f"EXP:{FIELD_PREFIX}").delete()

    campaign = Campaign.objects.create(
        owner=user,
        name=CAMPAIGN_NAME,
        grid_step=GRID_STEP,
        start_price=START_PRICE,
        hourly_price=HOURLY_PRICE,
        truck_speed_kmh=TRUCK_SPEED,
    )
    campaign.drones.add(*get_fleet())
    for order, spec in enumerate(specs):
        field = Field.objects.create(
            owner=user,
            name=f"EXP:{spec['name']}",
            points_serialized=json.dumps(spec["corners"]),
            road_serialized=json.dumps(spec["road"]),
            holes_serialized=json.dumps(spec["holes"]) if spec["holes"] else "[]",
        )
        CampaignField.objects.create(campaign=campaign, field=field, default_order=order)

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    manifest[ROLE] = campaign.id
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    road_km = json.loads(ROAD_KM_PATH.read_text(encoding="utf-8")) if ROAD_KM_PATH.exists() else {}
    road_km[CAMPAIGN_NAME] = matrix["road_km"]
    ROAD_KM_PATH.write_text(json.dumps(road_km) + "\n", encoding="utf-8")
    return campaign


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--fetch", action="store_true", help="download the OpenStreetMap elements and the OSRM matrix again"
    )
    args = ap.parse_args()

    if args.fetch:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        raw = fetch_osm()
        _write_json(RAW_PATH, raw)
        collection = process(raw)
        _write_json(FIELDS_PATH, collection)
        matrix = fetch_matrix(field_specs(collection))
        _write_json(MATRIX_PATH, matrix)
    else:
        collection = json.loads(FIELDS_PATH.read_text(encoding="utf-8"))
        matrix = json.loads(MATRIX_PATH.read_text(encoding="utf-8"))

    specs = field_specs(collection)
    if [s["name"] for s in specs] != matrix["fields"]:
        raise RuntimeError("fields.geojson and road_km.json list different fields")
    campaign = build(specs, matrix)

    print(f"[{campaign.id}] {CAMPAIGN_NAME}: {len(specs)} fields, data of {collection.get('fetched')}")
    print(
        f"  {'field':8s} {'ha':>6s} {'vert':>4s} {'holes':>5s} {'road km':>7s} {'road class':12s} {'parcel way':>11s} road way"
    )
    for s in specs:
        p = s["properties"]
        print(
            f"  {s['name']:8s} {p['area_ha']:6.1f} {p['vertices']:4d} {len(s['holes']):5d} {p['road_length_km']:7.3f} "
            f"{p['road_highway']:12s} {p['osm_way_id']:11d} {p['road_osm_way_id']}"
        )
    print(f"  total area {sum(s['properties']['area_ha'] for s in specs):.1f} ha")
    summary = matrix_summary(matrix)
    print(
        f"  road network / geodesic distance: {summary['ratio_of_sums']:.2f} over all pairs "
        f"(median {summary['ratio_median']:.2f}, range {summary['ratio_min']:.2f}-{summary['ratio_max']:.2f})"
    )
    snaps = matrix["osrm"]["snap_exit_m"] + matrix["osrm"]["snap_entry_m"]
    print(f"  distance from the road end points to the routable network: max {max(snaps):.0f} m")
    print(f"  manifest key {ROLE} -> {campaign.id}; road matrix -> {ROAD_KM_PATH.name}")


if __name__ == "__main__":
    main()
