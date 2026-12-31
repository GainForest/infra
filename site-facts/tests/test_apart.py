import json
import random
import time
import unittest
from unittest import mock

from sitefacts import apart

FIELD = json.dumps({"type": "Polygon", "coordinates": [[[10, 1], [10.01, 1], [10.01, 1.01], [10, 1]]]})


def scribble(corners: int) -> str:
    """One line through made-up places, which crosses itself all over: a few kilobytes, and hours of work."""
    chance = random.Random(1)
    ring = [[10 + chance.random(), 1 + chance.random()] for _ in range(corners)]
    return json.dumps({"type": "Polygon", "coordinates": [[*ring, ring[0]]]})


class Apart(unittest.TestCase):
    def looker(self, seconds: float = apart.SECONDS) -> apart.Looker:
        looker = apart.Looker(seconds)
        self.addCleanup(looker.end)
        return looker

    def test_it_says_what_the_outline_says(self):
        looker = self.looker()
        self.assertEqual([looker.why(FIELD), looker.why("<kml/>"), looker.why('{"type": "Point", "coordinates": [1, 2]}')], ["", "not an area that can be read", "no area"])

    def test_a_boundary_that_would_take_hours_is_given_up_and_the_next_is_looked_at(self):
        looker, began = self.looker(1), time.monotonic()
        self.assertEqual(looker.why(scribble(5_000)), "takes too long to work out")
        self.assertLess(time.monotonic() - began, 60)
        self.assertEqual(looker.why(FIELD), "")

    def test_late_once_is_not_held_against_it(self):
        looker = self.looker()
        looker.start()
        with mock.patch.object(looker, "seconds", 20):
            looker.process.kill()
            self.assertEqual(looker.why(FIELD), "")

    def test_a_process_that_falls_over_every_time_is_not_held_against_the_boundary(self):
        looker, start = self.looker(), apart.Looker.start

        def falls(self):
            start(self)
            self.process.kill()
            self.process.join()

        with mock.patch.object(apart.Looker, "start", falls), self.assertRaises(apart.Broken):
            looker.why(FIELD)
        self.assertEqual(looker.why(FIELD), "")

    def test_one_that_cannot_be_started_leaves_nothing_behind(self):
        looker = self.looker()
        with mock.patch("multiprocessing.context.SpawnProcess.start", side_effect=OSError("no more processes")), self.assertRaises(OSError):
            looker.why(FIELD)
        looker.end()
        self.assertEqual(looker.why(FIELD), "")
