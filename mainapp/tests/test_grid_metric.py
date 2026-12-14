import math

from django.test import SimpleTestCase
from pyproj import Transformer
from shapely import affinity
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from mainapp.services_draw import get_grid
from mainapp.utils import calc_vincenty

EARTH_RADIUS = 6378137.0


class AnchoredGridTest(SimpleTestCase):
    """get_grid(anchored=True): ground metric and boundary-anchored sweep lines."""

    # [lon, lat] at 51 degrees north
    SQUARE = [[71.400, 51.100], [71.4143, 51.100], [71.4143, 51.109], [71.400, 51.109]]  # 1 km x 1 km
    SLIVER = [[71.400, 51.100], [71.4020, 51.100], [71.4040, 51.114], [71.4020, 51.114]]  # 140 m x 1.6 km, oblique
    STEP = 200.0

    def _grid(self, field, angle, anchored=True):
        trans = Transformer.from_crs("epsg:4087", "epsg:4326", always_xy=True)
        return get_grid([p[:] for p in field], self.STEP, angle, trans=trans, anchored=anchored)

    def _coverage(self, field, grid, angle):
        """Share of the field covered by squares of side STEP centred on the waypoints."""
        k = math.cos(math.radians(sum(p[1] for p in field) / len(field)))

        def metric(p):  # the frame of get_grid: (northing, easting on the ground)
            return math.radians(p[1]) * EARTH_RADIUS, math.radians(p[0]) * EARTH_RADIUS * k

        polygon = Polygon([metric(p) for p in field])
        h = self.STEP / 2
        cells = []
        for line in grid:
            for p in line:
                x, y = metric(p)
                cells.append(affinity.rotate(box(x - h, y - h, x + h, y + h), angle, origin=(x, y)))
        return unary_union(cells).intersection(polygon).area / polygon.area

    def test_step_is_a_ground_distance(self):
        for angle in (0, 30, 45, 90):
            line = max(self._grid(self.SQUARE, angle), key=len)
            a, b = line[0], line[1]
            self.assertAlmostEqual(calc_vincenty([a[1], a[0]], [b[1], b[0]]) * 1000.0, self.STEP, delta=1.5)

    def test_cells_cover_the_field_for_every_direction(self):
        for field in (self.SQUARE, self.SLIVER):
            for angle in range(0, 180, 15):
                grid = self._grid(field, angle)
                self.assertGreater(self._coverage(field, grid, angle), 0.995, msg=f"angle {angle}")

    def test_number_of_waypoints_is_bounded_by_the_area(self):
        area_cells = 1000.0 * 1000.0 / self.STEP**2
        for angle in range(0, 180, 15):
            n = sum(len(line) for line in self._grid(self.SQUARE, angle))
            self.assertGreaterEqual(n, area_cells)
            self.assertLessEqual(n, 2.0 * area_cells)

    def test_default_keeps_the_projected_lattice(self):
        lines = [line for line in self._grid(self.SQUARE, 0, anchored=False) if len(line) >= 2]
        a, b = lines[0][0], lines[0][1]
        along = calc_vincenty([a[1], a[0]], [b[1], b[0]]) * 1000.0
        # east-west spacing shrinks by cos(latitude) in the projected lattice
        self.assertLess(along, self.STEP * math.cos(math.radians(51.0)) * 1.15)
