import contextlib
import importlib.util
import io
import pathlib
import unittest
from unittest import mock

import numpy as np

from soundclocks import web
from soundclocks.look import Recording
from soundclocks.run import sound
from soundclocks.state import PIPELINE, Settled, State

spec = importlib.util.spec_from_file_location("fill_in", pathlib.Path(__file__).parents[1] / "fill-in.py")
fill_in = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fill_in)

BIRD, HORNBILL = ("Pycnonotus barbatus_Common Bulbul", 0.9, 3.0), ("Bucorvus leadbeateri_Southern Ground-Hornbill", 0.85, 6.0)
KEPT = Settled((1, 2, 3, 4, 5), 48_000, True, (BIRD,))


def recording(key: str) -> Recording:
    return Recording(key, f"did:plc:madeupforest {key}", f"https://example.org/{key}", f"{key}.WAV", "2026-12-20", 65)


class FillIn(unittest.TestCase):
    def setUp(self):
        self.state = State(":memory:")
        self.addCleanup(self.state.db.close)
        self.one = recording("one")
        # As the job left it before: what is kept, and nothing that says it is all there was.
        self.state.settle({self.one.content: KEPT})
        with self.state.db:
            self.state.db.execute("delete from whole where pipeline = ?", (PIPELINE,))

    def heard(self):
        return self.state.of([self.one.content])[self.one.content]

    def test_adds_what_the_earlier_run_named_and_leaves_the_rest_of_a_recording_as_it_was(self):
        self.assertEqual(fill_in.from_earlier([self.one], self.state, {"madeup_one": (HORNBILL, BIRD)}), 1)
        self.assertEqual(self.heard(), Settled((1, 2, 3, 4, 5), 48_000, True, (HORNBILL, BIRD)))
        self.assertTrue(self.state.whole(self.one.content))

    def test_takes_nothing_from_an_earlier_run_that_heard_something_else(self):
        other = ("Turdus pelios_African Thrush", 0.7, 0.0)
        for known in ({}, {"madeup_one": (HORNBILL,)}, {"madeup_one": (HORNBILL, (BIRD[0], 0.8, 3.0))}, {"madeup_one": (HORNBILL, BIRD, other)}):
            self.assertEqual(fill_in.from_earlier([self.one], self.state, known), 0)
            self.assertEqual((self.heard(), self.state.whole(self.one.content)), (KEPT, False))

    def test_listens_once_to_the_others_and_leaves_one_that_is_gone(self):
        ear = mock.Mock(hear=mock.Mock(return_value=[(True, (HORNBILL, BIRD))]))
        with mock.patch.object(sound, "read_wav", return_value=(np.zeros(4, "<i2"), 48_000)), mock.patch.object(sound, "loudness", return_value=[1, 2, 3, 4, 5]), contextlib.redirect_stdout(io.StringIO()):
            for gone in (web.Gone("HTTP 404"), web.Failed("HTTP 503")):
                with mock.patch.object(web, "recording", side_effect=gone):
                    self.assertEqual(fill_in.by_listening([self.one], self.state, ear), 0)
                self.assertEqual((self.heard(), self.state.whole(self.one.content)), (KEPT, False))
            with mock.patch.object(web, "recording", return_value=b""):
                self.assertEqual(fill_in.by_listening([self.one], self.state, ear), 1)
        self.assertEqual((self.heard().heard, ear.hear.call_count), ((HORNBILL, BIRD), 1))
        self.assertTrue(self.state.whole(self.one.content))


if __name__ == "__main__":
    unittest.main()
