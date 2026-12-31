import json
import math
import random
import unittest
from unittest import mock

import shapely
from rasterio.errors import CRSError

from sitefacts import outline
from sitefacts.outline import MARGIN_METRES, Unusable, area_in, hectares, moved, with_margin


def around(lon: float, lat: float, metres: float, corners: int) -> list[list[float]]:
    up, along = metres / 111_320, metres / (111_320 * math.cos(math.radians(lat)))
    ring = [[lon + along * math.cos(turn), lat + up * math.sin(turn)] for turn in (2 * math.pi * n / corners for n in range(corners))]
    return [*ring, ring[0]]


def text(*rings: list, **more: object) -> str:
    return json.dumps({"type": "Polygon", "coordinates": list(rings), **more})


FIELD = [[10, 1], [10.01, 1], [10.01, 1.01], [10, 1.01], [10, 1]]


class Outline(unittest.TestCase):
    def refused(self, boundary: str) -> str:
        with self.assertRaises(Unusable) as why:
            area_in(boundary)
        return str(why.exception)

    def test_an_area_is_read_in_whatever_it_is_wrapped(self):
        plain = json.loads(text(FIELD))
        wrapped = {"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": {"type": "GeometryCollection", "geometries": [plain, {"type": "Point", "coordinates": [1, 2]}]}}]}
        self.assertAlmostEqual(hectares(area_in(json.dumps(wrapped))), hectares(area_in(text(FIELD))))
        # 0.01 degree is about 1.11 km near the equator.
        self.assertAlmostEqual(hectares(area_in(text(FIELD))), 123, delta=1)

    def test_heights_and_overlapping_parts_count_once(self):
        high = {"type": "MultiPolygon", "coordinates": [[[[*corner, 7] for corner in FIELD]], [FIELD]]}
        self.assertAlmostEqual(hectares(area_in(json.dumps(high))), hectares(area_in(text(FIELD))))

    def test_a_file_in_a_utm_zone_is_read_in_metres(self):
        ring = [[500_000, 100_000], [501_000, 100_000], [501_000, 101_000], [500_000, 101_000], [500_000, 100_000]]
        crs = {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::32632"}}
        self.assertAlmostEqual(hectares(area_in(text(ring, crs=crs))), 100, delta=0.5)
        self.assertEqual(self.refused(text(ring)), "not in degrees")

    def test_a_circle_round_a_place_that_is_kept_vague_is_never_taken(self):
        for metres, corners in ((10_000, 32), (10_000, 64), (500, 12)):
            for lat in (0.5, 58):
                self.assertEqual(self.refused(text(around(10, lat, metres, corners))), "a circle round a place")

    def test_a_circle_among_other_areas_is_not_taken_either(self):
        both = {"type": "MultiPolygon", "coordinates": [[around(10, 1, 10_000, 32)], [[[20, 1], [20.1, 1], [20.1, 1.1], [20, 1]]]]}
        self.assertEqual(self.refused(json.dumps(both)), "a circle round a place")

    def test_what_is_no_area_too_large_or_spread_is_refused(self):
        self.assertEqual(self.refused('{"type": "Point", "coordinates": [1, 2]}'), "no area")
        self.assertEqual(self.refused("<kml/>"), "not an area that can be read")
        self.assertEqual(self.refused(text([[10, 1], [12, 1], [12, 3], [10, 3], [10, 1]])), "too large")
        far = {"type": "MultiPolygon", "coordinates": [[FIELD], [[[60, 1], [60.01, 1], [60.01, 1.01], [60, 1]]]]}
        self.assertEqual(self.refused(json.dumps(far)), "spread too far")

    def test_whatever_somebody_writes_is_an_area_or_is_refused(self):
        for written in ("[" * 10_000 + "]" * 10_000, '{"type":"Feature","geometry":' * 5_000 + "null" + "}" * 5_000, FIELD_WITH % ("1" + "0" * 400), FIELD_WITH % "NaN", FIELD_WITH % "Infinity", FIELD_WITH % '"a"', FIELD_WITH % "null", "", "null", "7", '"text"'):
            self.assertIn(self.refused(written), ("not an area that can be read", "no area", "not in degrees"), written[:60])

    def test_one_written_far_outside_its_zone_is_refused(self):
        crs = {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::32632"}}
        for east in (2e7, 1e12):
            ring = [[east, 100_000], [east + 1000, 100_000], [east + 1000, 101_000], [east, 100_000]]
            self.assertEqual(self.refused(text(ring, crs=crs)), "not in its zone")

    def test_a_machine_that_cannot_work_with_zones_at_all_blames_no_boundary(self):
        crs = {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::32632"}}
        for error in (RuntimeError("no such file: proj.db"), CRSError("no such file: proj.db")):
            with mock.patch.object(outline, "moved", side_effect=error), self.assertRaises(RuntimeError):
                area_in(text([[500_000, 100_000], [501_000, 100_000], [501_000, 101_000], [500_000, 100_000]], crs=crs))

    def test_the_margin_is_a_kilometre_every_way_at_any_latitude(self):
        for lat in (0.5, -35, 62):
            field = area_in(text([[one, two + lat] for one, two in FIELD]))
            wide = with_margin(field)
            here = f"+proj=aeqd +lat_0={field.centroid.y} +lon_0={field.centroid.x} +datum=WGS84 +units=m"
            inner, outer = moved(field, outline.DEGREES, here), moved(wide, outline.DEGREES, here)
            away = [inner.distance(shapely.Point(corner)) for corner in outer.exterior.coords]
            self.assertAlmostEqual(min(away), MARGIN_METRES, delta=12)
            self.assertAlmostEqual(max(away), MARGIN_METRES, delta=12)

    def test_plots_far_apart_have_a_margin_each_and_nothing_between(self):
        chance = random.Random(1)
        for _ in range(200):
            corners = [(10 + chance.random() * 3, 1 + chance.random() * 3) for _ in range(chance.randint(2, 5))]
            plots = [shapely.box(x, y, x + 0.01, y + 0.01) for x, y in corners]
            wide = with_margin(shapely.unary_union(plots))
            self.assertTrue(wide.is_valid)
            self.assertAlmostEqual(wide.symmetric_difference(shapely.unary_union([with_margin(one) for one in plots])).area, 0, delta=1e-7)

    def test_the_margin_is_as_wide_at_both_ends_of_a_tall_site(self):
        for south, north in ((60, 63.99), (-63.99, -60)):
            wide = with_margin(shapely.box(10, south, 10.01, north))
            for lat in (south + 0.05, (south + north) / 2, north - 0.05):
                left, _, right, _ = wide.intersection(shapely.box(0, lat, 20, lat + 1e-6)).bounds
                for metres in ((10 - left) * 111_320 * math.cos(math.radians(lat)), (right - 10.01) * 111_320 * math.cos(math.radians(lat))):
                    self.assertAlmostEqual(metres, MARGIN_METRES, delta=12)


FIELD_WITH = '{"type":"Polygon","coordinates":[[[%s,1],[2,1],[2,2],[1,1]]]}'
