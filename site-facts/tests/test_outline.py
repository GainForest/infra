import json
import math
import unittest

from sitefacts.outline import Unusable, area_in, hectares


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
