import dataclasses
import math
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy
import rasterio
from shapely import union_all
from shapely.geometry import box

from sitefacts import catalogue, outline, web, window, work
from sitefacts.catalogue import LAYERS, canopy, copernicus, hansen, worldcover

BY_NAME = {layer.name: layer for layer in LAYERS}
STEP = 0.00025


class Files(unittest.TestCase):
    """The names of the files a site is in, which each map writes in its own way."""

    def test_each_map_names_its_squares_as_it_does(self):
        nemus = (-68.0, -8.2, -67.9, -8.1)
        self.assertEqual([url.rsplit("/", 1)[1] for url in worldcover(nemus)], ["ESA_WorldCover_10m_2021_v200_S09W069_Map.tif"])
        self.assertEqual([url.rsplit("_lossyear_", 1)[1] for url in hansen(nemus)], ["00N_070W.tif"])
        self.assertEqual([url.rsplit("/", 1)[1] for url in copernicus(nemus)], ["Copernicus_DSM_COG_10_S09_00_W068_00_DEM.tif"])
        self.assertEqual([url.rsplit("/", 1)[1] for url in canopy(nemus)], ["2100131.tif"])

    def test_a_site_over_an_edge_is_in_both(self):
        self.assertEqual(len(worldcover((2.9, 1, 3.1, 1.1))), 2)
        self.assertEqual(len(canopy((-0.1, -0.1, 0.1, 0.1))), 4)


class Worked(unittest.TestCase):
    """A made-up map on this disk, read the way the real ones are over the web."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "map.tif"
        # No question to a server, and the file read from the disk.
        for name, stand_in in (("is_there", lambda url: True), ("SETTINGS", {})):
            patch = mock.patch.object(window, name, stand_in)
            patch.start()
            self.addCleanup(patch.stop)
        real = rasterio.open
        patch = mock.patch.object(window.rasterio, "open", lambda path, *rest, **more: real(str(path).removeprefix("/vsicurl/"), *rest, **more))
        patch.start()
        self.addCleanup(patch.stop)

    def layer(self, name: str, values: numpy.ndarray, nodata: float | None = None):
        high, wide = values.shape
        with rasterio.open(self.path, "w", driver="GTiff", width=wide, height=high, count=1, dtype=values.dtype, crs="EPSG:4326", transform=rasterio.Affine(STEP, 0, 10, 0, -STEP, 1), nodata=nodata) as file:
            file.write(values, 1)
        return dataclasses.replace(BY_NAME[name], files=lambda _: [str(self.path)])

    def site(self, left: int, top: int, wide: int, high: int):
        """A site of whole pixels of the map."""
        return box(10 + left * STEP, 1 - (top + high) * STEP, 10 + (left + wide) * STEP, 1 - top * STEP)

    def test_a_fact_is_of_the_outline_and_not_of_the_kilometre_round_it(self):
        values = numpy.full((400, 400), 12, "uint8")
        # A quarter of the site lost its trees; everything round it did too.
        values[100:200, 100:200] = 0
        values[100:150, 100:150] = 3
        made = work.of(self.layer("tree-loss", values), self.site(100, 100, 100, 100))
        self.assertEqual({key: made.fact[key] for key in ("name", "value", "around")}, {"name": "tree-loss", "value": 25.0, "around": False})
        self.assertEqual(made.fact["years"], {"first": 2001, "shares": [0, 0, 25.0, *[0] * 22]})

    def test_nought_is_a_pixel_that_lost_nothing(self):
        made = work.of(self.layer("tree-loss", numpy.zeros((400, 400), "uint8")), self.site(100, 100, 50, 50))
        self.assertEqual((made.fact["value"], made.fact["around"], made.fact["years"]), (0.0, False, {"first": 2001, "shares": [0] * 25}))
        self.assertIsNone(made.clip)

    def test_the_years_add_up_to_what_was_lost_in_all(self):
        # Nemus, as it was counted by hand: pixels lost in six of the years, of 537,986.
        by_hand = {7: 3_010, 12: 3_436, 20: 4_975, 21: 6_417, 22: 3_578, 25: 2_526}
        values = numpy.zeros(537_986, "uint8")
        values[:sum(by_hand.values())] = numpy.repeat(list(by_hand), list(by_hand.values()))
        found = BY_NAME["tree-loss"].fact(values)
        self.assertEqual({2000 + year: round(found["years"]["shares"][year - 1], 2) for year in by_hand}, {2007: 0.56, 2012: 0.64, 2020: 0.92, 2021: 1.19, 2022: 0.67, 2025: 0.47})
        chance = numpy.random.default_rng(1)
        for _ in range(200):
            values = (chance.integers(1, 26, 40_000) * (chance.random(40_000) < chance.random() ** 4)).astype("uint8")
            found = BY_NAME["tree-loss"].fact(values)
            self.assertEqual(len(found["years"]["shares"]), 25)
            self.assertAlmostEqual(sum(found["years"]["shares"]), float((values > 0).mean() * 100), delta=1e-5)
            self.assertLessEqual(abs(sum(found["years"]["shares"]) - found["value"]), 0.1)

    def test_the_years_keep_what_was_counted_where_the_value_is_rounded_for_a_reader(self):
        for lost, value, counted in ((1, 0.1, 0.01), (9_999, 99.9, 99.99)):
            found = BY_NAME["tree-loss"].fact(numpy.repeat(numpy.array([7, 0], "uint8"), (lost, 10_000 - lost)))
            self.assertEqual(found["value"], value)
            self.assertAlmostEqual(sum(found["years"]["shares"]), counted, places=6)

    def test_the_height_of_the_land_has_its_layers_colours_also_where_nothing_is_drawn(self):
        land = self.layer("elevation", numpy.repeat(numpy.arange(1100, 1180, 0.2, "float32"), 400).reshape(400, 400))
        drawn, small = (work.of(land, self.site(100, 100, size, size)) for size in (50, 3))
        self.assertEqual(drawn.fact["legend"], drawn.legend)
        self.assertEqual((small.fact["around"], small.clip), (True, None))
        self.assertEqual(small.fact["legend"][0]["colour"], "#2c7a4b")

    def test_a_little_is_never_told_as_none_nor_nearly_all_as_all(self):
        self.assertEqual([catalogue.share(part) for part in (0, 1e-7, 0.0004, 0.0006, 0.9994, 0.9999999, 1)], [0, 0.1, 0.1, 0.1, 99.9, 99.9, 100])

    def test_a_year_the_map_did_not_have_before_is_no_silent_part_of_another(self):
        with self.assertRaises(ValueError):
            BY_NAME["tree-loss"].fact(numpy.array([0, 26], "uint8"))

    def test_a_site_too_small_for_a_map_has_one_value_for_around_it_and_no_layer(self):
        values = numpy.full((400, 400), 90, "uint8")
        layer = self.layer("intactness", values.astype("float32") / 100)
        self.assertEqual(work.of(layer, self.site(100, 100, 9, 11)).fact["value"], 90)
        fact = work.of(layer, self.site(100, 100, 9, 11)).fact
        self.assertTrue(fact["around"])
        # Its colours come with the fact, since there is no layer to have them from.
        self.assertEqual([(one["low"], one["high"]) for one in fact["legend"]], [(0, 50), (50, 60), (60, 70), (70, 80), (80, 90), (90, 100)])
        self.assertIsNone(work.of(layer, self.site(100, 100, 9, 11)).clip)
        whole = work.of(layer, self.site(100, 100, 10, 10))
        self.assertEqual((whole.fact["around"], whole.clip is not None), (False, True))

    def test_nothing_is_said_where_the_map_knows_less_than_half_of_the_site(self):
        values = numpy.zeros((400, 400), "uint8")
        values[100:200, 100:140] = 10
        self.assertIsNone(work.of(self.layer("tree-cover", values), self.site(100, 100, 100, 100)).fact)
        values[100:200, 100:180] = 10
        self.assertEqual(work.of(self.layer("tree-cover", values), self.site(100, 100, 100, 100)).fact["value"], 100)

    def test_mangroves_are_trees_too(self):
        values = numpy.full((400, 400), 30, "uint8")
        values[100:200, 100:130], values[100:200, 130:150] = 10, 95
        self.assertEqual(work.of(self.layer("tree-cover", values), self.site(100, 100, 100, 100)).fact["value"], 50)

    def test_a_clip_is_only_the_window_and_holds_its_colours(self):
        values = numpy.zeros((400, 400), "uint8")
        values[120:140, 120:140] = 23
        made = work.of(self.layer("tree-loss", values), self.site(100, 100, 100, 100))
        self.assertEqual(made.legend[-1], {"colour": "#8f1238", "low": 21, "high": 25})
        with self.drawn(made.clip) as clip:
            margin = math.ceil(outline.MARGIN_METRES / 111_320 / STEP)
            self.assertAlmostEqual(clip.width, 100 + 2 * margin, delta=2)
            self.assertEqual((clip.dtypes, clip.nodata, clip.tags(ns="IMAGE_STRUCTURE")["LAYOUT"]), (("uint8",), 0, "COG"))
            self.assertEqual(clip.colormap(1)[5], (0x8F, 0x12, 0x38, 255))
            self.assertEqual(sorted(numpy.unique(clip.read(1))), [0, 5])

    def drawn(self, clip: bytes) -> rasterio.DatasetReader:
        self.path.with_name("clip.tif").write_bytes(clip)
        clip = rasterio.open(self.path.with_name("clip.tif"))
        self.addCleanup(clip.close)
        return clip

    def test_only_the_site_and_a_kilometre_round_it_are_drawn_and_not_the_corners_of_the_box(self):
        clip = self.drawn(work.of(self.layer("tree-loss", numpy.full((400, 400), 5, "uint8")), self.site(150, 150, 100, 100)).clip)
        colours, reach = clip.read(1), outline.MARGIN_METRES / 111_320 / STEP
        self.assertEqual([colours[0, 0], colours[0, -1], colours[-1, 0], colours[-1, -1]], [0, 0, 0, 0])
        rows, columns = numpy.nonzero(colours)
        middles = numpy.array([clip.xy(row, column) for row, column in zip(rows, columns)])
        # How far each drawn pixel is from the site, in pixels. Near the equator a degree is as long both ways.
        away = [numpy.maximum(0, abs(at - middle) / STEP - 50) for at, middle in ((middles[:, 0], 10 + 200 * STEP), (middles[:, 1], 1 - 200 * STEP))]
        self.assertLess(numpy.hypot(*away).max(), reach + 0.01)
        self.assertGreater(numpy.hypot(*away).max(), reach - 1.5)
        self.assertEqual(int((away[0] + away[1] == 0).sum()), 100 * 100)

    def test_the_land_between_two_plots_is_not_drawn(self):
        plots = union_all([self.site(60, 60, 20, 20), self.site(320, 320, 20, 20)])
        clip = self.drawn(work.of(self.layer("tree-loss", numpy.full((400, 400), 5, "uint8")), plots).clip)
        self.assertEqual([next(clip.sample([(10 + at * STEP, 1 - at * STEP)]))[0] for at in (70, 200, 330)], [1, 0, 1])

    def test_a_file_that_cannot_be_read_is_no_answer_and_no_sea(self):
        layer = self.layer("tree-loss", numpy.zeros((10, 10), "uint8"))
        self.path.write_bytes(b"not a map")
        with self.assertRaises(web.Failed):
            work.of(layer, self.site(1, 1, 5, 5))


class Catalogue(unittest.TestCase):
    def test_every_layer_says_where_it_is_from_and_none_forbids_commercial_use(self):
        for layer in LAYERS:
            source = layer.source
            self.assertTrue(all((source.title, source.years, source.licence, source.credit)), layer.name)
            self.assertTrue(source.licence_url.startswith("https://") and source.page.startswith("https://"), layer.name)
            self.assertNotIn("NC", source.licence)

    def test_the_steps_of_height_begin_at_the_lowest_land(self):
        for low, high in ((0, 4), (3, 60), (150, 230), (-5, 2_900)):
            classes = BY_NAME["elevation"].classes(numpy.linspace(low, high, 1000))
            self.assertTrue(classes[0].low <= low + (high - low) * 0.02 and 1 <= len(classes) <= 7, (low, high))
            self.assertEqual(sorted(one.low for one in classes), [one.low for one in classes])
