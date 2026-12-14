import math
from copy import deepcopy

import numpy as np
from shapely import affinity
from shapely.geometry import Point, box
from shapely.geometry.polygon import Polygon
from shapely.prepared import prep

from mainapp.utils import (
    calc_vincenty_lonlat,
    rotate,
    transform_to_equidistant,
    transform_to_lat_lon,
    waypoints_distance,
)

# Radius of the sphere of the equidistant cylindrical projection EPSG:4087 (m).
_EQUIDISTANT_RADIUS = 6378137.0


# Parts of a sweep strip smaller than this share of a step x step cell get no waypoint.
_MIN_CELL_SHARE = 0.01


def _anchored_lines(polygon, step, angle, pivot):
    """Sweep lines anchored at the boundary of `polygon` (metric frame).

    The polygon is cut into strips of width `step` that run along the sweep
    direction and are placed symmetrically across the polygon, so the strips
    cover it and every flight line (the centre line of a strip) lies inside its
    extent. On each line the waypoints are `step` apart and are placed
    symmetrically along the extent of the part of the polygon that lies in the
    strip. Squares of side `step` centred on the waypoints then cover that part
    completely, for every sweep direction. Where the boundary is oblique to the
    sweep, the first or last waypoint of a line can lie outside the polygon by
    less than `step`; the drone covers the edge of the field from there. Parts
    smaller than _MIN_CELL_SHARE of a cell are ignored.
    """
    turned = affinity.rotate(polygon, -angle, origin=tuple(pivot))
    min_x, min_y, max_x, max_y = turned.bounds
    n_lines = max(1, math.ceil((max_x - min_x) / step - 1e-9))
    x0 = (min_x + max_x) / 2 - (n_lines - 1) * step / 2
    min_area = _MIN_CELL_SHARE * step * step
    lines = []
    for k in range(n_lines):
        x = x0 + k * step
        strip = box(x - step / 2, min_y - step, x + step / 2, max_y + step)
        cut = turned.intersection(strip)
        parts = [g for g in getattr(cut, "geoms", [cut]) if g.geom_type == "Polygon" and g.area >= min_area]
        # extents along the line of the parts, merged where they overlap
        extents = []
        for y_a, y_b in sorted((g.bounds[1], g.bounds[3]) for g in parts):
            if extents and y_a <= extents[-1][1]:
                extents[-1][1] = max(extents[-1][1], y_b)
            else:
                extents.append([y_a, y_b])
        line = []
        for y_a, y_b in extents:
            n_points = max(1, math.ceil((y_b - y_a) / step - 1e-9))
            y0 = (y_a + y_b) / 2 - (n_points - 1) * step / 2
            line.extend([x, y0 + j * step] for j in range(n_points))
        lines.append([rotate(point, pivot, angle) for point in line])
    return lines


def get_grid(field, step, angle=0, do_transform=True, trans=None, anchored=False):
    """Coverage grid of a field: lines of waypoints, `step` apart, rotated by `angle`.

    Default (historical) layout: a square lattice in the equidistant cylindrical
    projection EPSG:4087, rotated about the centre of the field and clipped to
    the field. That projection is true to scale along the meridians only: an
    east-west distance is stretched by 1 / cos(latitude), so `step` projected
    meters are `step` on the ground from north to south but `step *
    cos(latitude)` from east to west (about 200 m by 126 m at 51 degrees
    north), and the number of lattice points inside a field depends on the
    rotation.

    anchored=True: the longitude axis is rescaled at the mean latitude of the
    field, so that `step` is a distance on the ground in every direction and
    `angle` a true rotation, and the sweep lines are anchored at the field
    boundary (see _anchored_lines). Squares of side `step` centred on the
    waypoints then cover the field for every angle.
    """
    field = deepcopy(field)
    if do_transform:
        transform_to_equidistant(field)
    lon_axis = None
    scale = 1.0
    if anchored:
        # With `trans` the callers pass [lon, lat] points, which the projection
        # helper maps to (northing, easting); without it they pass [lat, lon]
        # points, which map to (easting, northing).
        lon_axis = 1 if trans is not None else 0
        lat_axis = 1 - lon_axis
        mean_lat = sum(p[lat_axis] for p in field) / len(field) / _EQUIDISTANT_RADIUS
        scale = math.cos(mean_lat)
        for p in field:
            p[lon_axis] *= scale
    polygon = Polygon(field)

    min_x = min(p[0] for p in field)
    min_y = min(p[1] for p in field)
    max_x = max(p[0] for p in field)
    max_y = max(p[1] for p in field)

    if anchored:
        pivot_point = [(min_x + max_x) / 2, (min_y + max_y) / 2]
        grid = _anchored_lines(polygon, step, angle, pivot_point)
        for line in grid:
            for point in line:
                point[lon_axis] /= scale
    else:
        prepared_polygon = prep(polygon)
        grid = []
        height = max_y - min_y
        width = max_x - min_x
        min_x -= height
        max_x += height
        min_y -= width
        max_y += width

        for x in np.linspace(min_x, max_x, max(round((max_x - min_x) / step), 1)):
            line = []
            for y in np.linspace(min_y, max_y, max(round((max_y - min_y) / step), 1)):
                line.append([x, y])
            grid.append(line)

        pivot_point = [(min_x + max_x) / 2, (min_y + max_y) / 2]
        for i, line in enumerate(grid):
            line = [rotate(point, pivot_point, angle) for point in line]
            grid[i] = [p for p in line if prepared_polygon.contains(Point(p[0], p[1]))]

    for line in grid:
        if trans is None:
            transform_to_lat_lon(line)
        else:
            for point in line:
                point[0], point[1] = trans.transform(point[1], point[0])

    return grid


def get_car_waypoints(grid, road, how):
    # X/Long, Y/Lat
    if not road:
        raise Exception("No road")
    car_waypoints = []
    if how == "no":
        car_waypoints.append(road[0])
        total_distance = waypoints_distance(road, lat_f=lambda x: x[1], lon_f=lambda x: x[0])
        middle = total_distance / 2
        dist = 0
        prev_point = None
        for point in road:
            if prev_point:
                new_dist = calc_vincenty_lonlat(point, prev_point) * 1000
                if dist + new_dist >= middle:
                    d_x = point[0] - prev_point[0]
                    d_y = point[1] - prev_point[1]
                    ratio = (middle - dist) / new_dist
                    point = [prev_point[0] + d_x * ratio, prev_point[1] + d_y * ratio]
                    break
                dist += new_dist
            prev_point = point
        car_waypoints.append([point[0], point[1]])
        car_waypoints.append(road[-1])
    else:
        raise Exception("Not implemented")
    return car_waypoints


def get_car_waypoints_by_ratio_list(road, ratio_list):
    # X/Long, Y/Lat
    if not road:
        raise Exception("No road")

    # Precompute cumulative distances once
    cumulative = [0.0]
    for j in range(1, len(road)):
        seg = calc_vincenty_lonlat(road[j], road[j - 1]) * 1000
        cumulative.append(cumulative[-1] + seg)
    total_distance = cumulative[-1]

    car_waypoints = []
    for ratio in ratio_list:
        target_point = ratio * total_distance
        # Find segment via cumulative distances
        for j in range(1, len(road)):
            if cumulative[j] >= target_point:
                seg_len = cumulative[j] - cumulative[j - 1]
                frac = (target_point - cumulative[j - 1]) / seg_len if seg_len > 0 else 0
                point = [
                    road[j - 1][0] + (road[j][0] - road[j - 1][0]) * frac,
                    road[j - 1][1] + (road[j][1] - road[j - 1][1]) * frac,
                ]
                break
        else:
            point = [road[-1][0], road[-1][1]]
        car_waypoints.append(point)
    return car_waypoints
