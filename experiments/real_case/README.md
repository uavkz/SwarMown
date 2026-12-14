# Real-boundary case study: campaign R12real

Twelve real agricultural parcels south of Astana, Kazakhstan (50.88–51.00° N, 71.33–71.49° E, about 12 × 16 km), with their mapped access roads and with driving distances over the road network. The campaign is built by `scripts/exp_campaign_real.py` and is registered as `R12real` in `scripts/exp_manifest.json` (campaign name `EXP:R12real`, fields `EXP:real-01` … `EXP:real-12`). Fleet, grid step (200 m), prices and truck speed (40 km/h) are those of the synthetic campaigns.

Map data © OpenStreetMap contributors, available under the Open Database License (ODbL 1.0), https://www.openstreetmap.org/copyright. Downloaded on 2026-12-08 (OpenStreetMap data timestamp 2026-12-08T07:36:38Z).

## Files

| File | Content |
|---|---|
| `fields.geojson` | The 12 parcels (polygons, WGS 84, `[lon, lat]`) and their service roads (line strings), with OpenStreetMap ids, areas and road lengths. The inner ring of `real-08` is the obstacle. |
| `road_km.json` | `road_km`: directed 12 × 12 matrix of driving distances in km, entry `[a][b]` from the road exit of field a (last point of its road) to the road entry of field b (first point). `geodesic_km`: the same pairs as straight (geodesic) distances, for comparison. |
| `osm_raw.json` | The OpenStreetMap ways and nodes as downloaded, before processing, and the Overpass query. |
| `candidates.json` | All 29 parcels of 15–150 ha in the search area with the outcome of the selection rules. |

`scripts/exp_road_km.json` holds a copy of `road_km` under the key `EXP:R12real`; `ga_multi_common.load_campaign` reads it, and the evaluator and the ordering study then use road-network transit instead of geodesic transit.

## Rebuilding

```
venv39/Scripts/python.exe scripts/exp_campaign_real.py           # from the stored files, no network
venv39/Scripts/python.exe scripts/exp_campaign_real.py --fetch   # download again, reprocess, rewrite the files
```

The script is additive and idempotent: it deletes and recreates only this campaign and its fields. OpenStreetMap and the routing server change over time, so `--fetch` can give data that differ from the stored snapshot; the experiments of the paper use the stored files.

## Selection rules

1. Search area: parcels whose centroid lies in 50.84–51.06° N, 71.24–71.56° E. This is the farmland belt directly south of the area of the synthetic campaigns (51.10° N, 71.40° E). Parcel-level mapping exists there, so no other region was needed.
2. Candidates: closed OpenStreetMap ways tagged `landuse=farmland` or `landuse=meadow` with an area of 15 to 150 ha. 29 ways qualify (28 farmland, 1 meadow).
3. Access road: the nearest way with `highway` in {track, service, unclassified, tertiary, residential, living_street, secondary, road} and without `access=private|no` must pass within 200 m of the parcel boundary. Trunk and primary roads, links, footways and paths are not accepted as service roads. 13 candidates pass.
4. Road stretch: the part of that way within 250 m of the parcel must be at least 200 m long. One more candidate fails (130 m).

Exactly 12 parcels satisfy all rules, and all 12 are used; there was no further manual choice. `candidates.json` lists every candidate with the measured values and the decision. The parcels are stored in ascending order of their OpenStreetMap way id, which is the default (storage) order of the campaign.

Discovery queries (Overpass QL):

```
[out:json][timeout:120];
( way["landuse"~"^(farmland|meadow)$"](50.8,71.0,51.4,71.9); );
out geom;

[out:json][timeout:120];
way["highway"](50.84,71.24,51.06,71.56);
out geom;
```

Query of the builder (`--fetch`), which pins the selected elements by id:

```
[out:json][timeout:60];
(
  way(id:618567316,681592127,693483475,693498091,693498092,693498096,693498105,694201253,694201302,727363965,727365909,727450494,727450495,999812962,1101277900,1193507866,1194684032,1196659725,1221899320,1357683146,1411051239);
  node(id:11563862312);
);
out geom;
```

Overpass endpoints: `https://overpass-api.de/api/interpreter` and the mirror `https://maps.mail.ru/osm/tools/overpass/api/interpreter`. On the download day the main server was at capacity and the mirror answered.

## Processing

All geometric steps use a local equirectangular projection centred at 50.94° N (x = lon · 111.32 · cos 50.94° km, y = lat · 110.57 km); the area is about 15 km across, so the distortion is negligible.

- Parcel boundary: Douglas–Peucker simplification with a tolerance of 10 m, topology preserved; the result has 4 to 16 vertices and is a valid simple polygon. Areas in the table are those of the simplified polygons.
- Service road: the access way is clipped to a corridor of 250 m around the parcel; of several pieces the one closest to the parcel is kept. A stretch longer than 1.5 km is cut to 1.5 km centred on the point nearest to the parcel centroid (this applies to `real-07`). The stretch is simplified with a tolerance of 5 m and oriented west to east, or south to north when it deviates less than 20° from the meridian (`real-05`). The first point is the road entry, the last point the road exit. Roads are polylines with 2 to 5 points; the route constructor places truck stops along the polyline by arc length.
- Obstacle: the only mapped obstacle inside the selected parcels is a power-line tower in `real-08` (OpenStreetMap node 11563862312, 31 m from the parcel boundary; two power lines cross the parcel). It is kept as a square no-fly zone of 40 m × 40 m around the node. No water, wood or building polygon lies inside any of the parcels.
- Road-network distances: OSRM demo server, `https://router.project-osrm.org/table/v1/driving/{coordinates}?sources=…&destinations=…&annotations=distance`, car profile, sources = the 12 road exits, destinations = the 12 road entries. The distance between a road end point and the routable network (at most 0.1 m here, because the end points lie on mapped ways) is added as a straight line. Transit time in the planner is this distance divided by the truck speed of the campaign.

## The campaign

| Field | Area, ha | Vertices | Road, km | Road class | Parcel way | Road way | Note |
|---|---|---|---|---|---|---|---|
| real-01 | 42.4 | 4 | 1.096 | residential | 681592127 | 1194684032 | tagged `landuse=meadow` |
| real-02 | 28.6 | 13 | 0.829 | service | 693483475 | 1221899320 | |
| real-03 | 31.4 | 11 | 0.527 | service | 693498091 | 1357683146 | half of a circular parcel |
| real-04 | 31.3 | 11 | 0.335 | service | 693498092 | 1357683146 | the other half, same road way |
| real-05 | 33.5 | 11 | 0.457 | service | 693498096 | 618567316 | |
| real-06 | 42.8 | 16 | 1.409 | service | 693498105 | 1101277900 | |
| real-07 | 73.2 | 7 | 1.503 | track | 694201253 | 999812962 | road cut to 1.5 km |
| real-08 | 18.4 | 5 | 0.319 | service | 694201302 | 1193507866 | power-line tower as obstacle |
| real-09 | 100.3 | 12 | 0.382 | service | 727363965 | 1196659725 | |
| real-10 | 123.4 | 7 | 1.204 | track | 727365909 | 999812962 | |
| real-11 | 15.3 | 4 | 0.764 | track | 727450494 | 1411051239 | |
| real-12 | 15.5 | 4 | 0.746 | track | 727450495 | 1411051239 | adjacent to real-11, same track |

Total area 556.1 ha. The roads lie 8 to 96 m from the parcel boundaries.

Road network against straight lines (132 ordered pairs):

| Quantity | Value |
|---|---|
| Sum of road-network distances / sum of geodesic distances | 1.90 |
| Ratio per pair: median, minimum, maximum | 1.54, 1.00, 5.01 |
| Optimal open tour on the road network (Held–Karp) | 63.1 km, 1.577 h at 40 km/h |
| Nearest-neighbour tour on the road network | 1.775 h (+12.6%) |
| Default (storage) order on the road network | 2.440 h (+54.7%) |
| Optimal tour computed from geodesic distances | 0.779 h on straight lines |
| That geodesic-optimal order driven on the road network | 1.972 h (+25.0% over the road-network optimum) |

The two northern parcels `real-11` and `real-12` are 4 to 5 km from `real-07` in a straight line but 22 km by road, which is where the largest ratios come from.

## Caveats

- The prices and the fleet are the synthetic ones of the paper; only the geometry and the distances are real.
- `real-01` is tagged as a meadow next to a residential street at the edge of a settlement; it is a regular four-sided parcel and was kept because it passes the rules.
- The tower zone is a modelling choice (a safety square around a point object), not a mapped polygon.
- OSRM distances come from the public demo server with its standard car profile and reflect the OpenStreetMap road data at the time of the query. Tracks and service roads are part of that profile, so every road end point is on the routable network.
- The coverage grid counts points on the boundary as well, so a parcel has more grid points than its area divided by 4 ha (the same holds for the synthetic parcels).
