import contextlib
import datetime
import io
import unittest
from unittest import mock

import numpy as np

from soundclocks import hold_back, photos, run, web
from soundclocks.look import Recorder, Recording
from soundclocks.state import MOST_DAYS, State
from soundclocks.tables import LeftOut, Refused

DID = "did:plc:madeupforest"
BIRD, PARROT, FAR = "Pycnonotus barbatus_Common Bulbul", "Nestor notabilis_Kea", "Turdus merula_Eurasian Blackbird"
COCK = "Gallus gallus_Red Junglefowl"
HORNBILL = "Bucorvus leadbeateri_Southern Ground-Hornbill"


def recording(key: str) -> Recording:
    return Recording(key, f"content-{key}", f"https://example.org/{key}", f"{key}.WAV", "2026-12-20", 65)


def recorder(*keys: str, spot=(0.3, 32.5)) -> Recorder:
    return Recorder(DID, "ridge", "Ridge", spot, tuple(recording(key) for key in keys))


class FakeEar:
    def __init__(self):
        self.heard = 0

    def hear(self, sounds):
        self.heard += len(sounds)
        return [(False, ((BIRD, 0.9, 3.0), (FAR, 0.8, 6.0))) for _ in sounds]

    def lives_near(self, spot, label):
        return label != FAR


class FakeTables:
    """The database's rules as spec/Soundclock.tla has them."""

    def __init__(self):
        self.up, self.out, self.refuses = {}, set(), False

    def held(self):
        return set(self.up)

    def publish(self, account, key, head, rows):
        if account in self.out:
            raise LeftOut
        if self.refuses:
            raise Refused("HTTP 500")
        self.up[(account, key)] = (head, rows)

    def recordings(self, account, key):
        return self.up[(account, key)][1]

    def head(self, account, key):
        return self.up[(account, key)][0]

    def take_down(self, account, key):
        del self.up[(account, key)]


class Runs(unittest.TestCase):
    def setUp(self):
        self.state, self.tables, self.ear, self.lost, self.fetched = State(":memory:"), FakeTables(), FakeEar(), {}, []
        self.addCleanup(self.state.db.close)

    def fetch(self, one):
        self.fetched.append(one.key)
        if one.key in self.lost:
            raise self.lost[one.key]
        return b""

    def go(self, found: Recorder, number=27, torn=frozenset(), hold="", zone="Africa/Kampala"):
        with mock.patch.object(web, "recording", side_effect=lambda url: self.fetch(recording(url.rsplit("/", 1)[1]))), \
             mock.patch.object(run.sound, "read_wav", return_value=(np.zeros(4, "<i2"), 48_000)), \
             mock.patch.object(run.sound, "loudness", return_value=[1, 2, 3, 4, 5]), contextlib.redirect_stdout(io.StringIO()):
            it = run.Run(self.state, self.tables, number, self.ear, lambda spot: zone, threads=2, torn=torn, held_back=hold_back.HoldBack(hold))
            it.hold_now()
            it.one(found, "2026-12-30T00:00:00+00:00")
        return it

    def shown(self):
        return [row["recording"] for row in self.tables.up[(DID, "ridge")][1]]

    def test_publish_a_recorder_with_what_lives_where_it_stands(self):
        self.assertTrue(self.go(recorder("one", "two")).whole)
        head, rows = self.tables.up[(DID, "ridge")]
        self.assertEqual((head["zone"], head["model"], head["cutoff"], head["ceiling"], head["round"]), ("Africa/Kampala", "BirdNET 3.0", 0.5, 24_000, 27))
        self.assertEqual(rows[0], {"recording": "one", "file": "one.WAV", "day": "2026-12-20", "minute": 65, "loudness": [1, 2, 3, 4, 5], "voice": False, "named": [["Pycnonotus barbatus", "Common Bulbul", 0.9, 3.0]]})

    def test_never_work_out_a_recording_twice(self):
        self.go(recorder("one", "two"))
        self.go(recorder("one", "two", "three"), 28)
        self.assertEqual((sorted(self.fetched), self.ear.heard, self.shown()), (["one", "three", "two"], 3, ["one", "two", "three"]))

    def test_go_on_after_a_stop_from_the_last_batch(self):
        with mock.patch.object(run, "BATCH", 2), mock.patch.object(self.ear, "hear", side_effect=[[(False, ())] * 4, KeyboardInterrupt]), self.assertRaises(KeyboardInterrupt):
            self.go(recorder("a", "b", "c", "d", "e"))
        self.assertEqual(self.tables.up, {})
        self.go(recorder("a", "b", "c", "d", "e"))
        # "e" was fetched ahead before the stop and listened to by no one, so it is fetched once more, and listened to once.
        self.assertEqual((sorted(self.fetched), self.ear.heard), (["a", "b", "c", "d", "e", "e"], 1))
        self.assertEqual(self.shown(), ["a", "b", "c", "d", "e"])

    def test_leave_what_is_up_while_a_recording_cannot_be_fetched(self):
        self.go(recorder("one"))
        self.lost["two"] = web.Failed("HTTP 503")
        self.assertFalse(self.go(recorder("one", "two", "three"), 28).whole)
        self.assertEqual(self.shown(), ["one"])
        for _ in range(MOST_DAYS):
            self.assertFalse(self.go(recorder("one", "two", "three"), 28).whole)
        for day in range(1, MOST_DAYS):
            with mock.patch.object(run, "now", return_value=run.now() + datetime.timedelta(days=day)):
                last = self.go(recorder("one", "two", "three"), 28)
        self.assertTrue(last.whole)
        self.assertEqual(self.shown(), ["one", "three"])

    def test_go_on_without_a_recording_that_is_gone(self):
        self.lost["two"] = web.Gone("HTTP 404")
        self.assertTrue(self.go(recorder("one", "two")).whole)
        self.assertEqual(self.shown(), ["one"])

    def test_say_so_when_nothing_is_left_to_draw(self):
        self.lost["two"] = web.Gone("HTTP 404")
        self.assertEqual(self.go(recorder("one")).empty, set())
        self.assertEqual(self.go(recorder("two")).empty, {(DID, "ridge")})

    def test_name_nothing_where_nobody_said_where_the_recorder_stands_and_need_no_second_listening_once_somebody_does(self):
        self.go(recorder("one", spot=None))
        head, rows = self.tables.up[(DID, "ridge")]
        self.assertEqual((head["zone"], head["model"], head["cutoff"], rows[0]["named"]), (None, None, None, None))
        self.go(recorder("one"), 28)
        self.assertEqual((len(self.tables.up[(DID, "ridge")][1][0]["named"]), self.ear.heard), (1, 1))

    def test_publish_only_what_changed_or_is_not_up(self):
        self.go(recorder("one"))
        first = self.tables.up[(DID, "ridge")]
        self.go(recorder("one"), 28)
        self.assertIs(self.tables.up[(DID, "ridge")], first)
        self.tables.up.clear()
        self.go(recorder("one"), 29)
        self.assertEqual(self.shown(), ["one"])

    def test_publish_nothing_of_a_community_that_is_left_out(self):
        self.tables.out.add(DID)
        self.assertTrue(self.go(recorder("one")).whole)
        self.assertEqual(self.tables.up, {})

    def test_come_again_when_the_database_would_not_take_one(self):
        self.tables.refuses = True
        self.assertFalse(self.go(recorder("one")).whole)
        self.tables.refuses = False
        self.assertTrue(self.go(recorder("one")).whole)
        self.assertEqual(self.ear.heard, 1)

    def test_keep_a_recording_the_index_could_not_give_and_add_the_new_ones(self):
        self.go(recorder("one", "two"))
        before = self.tables.recordings(DID, "ridge")[0]
        self.go(recorder("two", "three"), torn={(DID, "one"), ("did:plc:another", "two")})
        self.assertEqual(sorted(self.shown()), ["one", "three", "two"])
        self.assertIn(before, self.tables.recordings(DID, "ridge"))
        # One that is not there any more goes, as before.
        self.go(recorder("two", "three"))
        self.assertEqual(self.shown(), ["two", "three"])

    def test_leave_what_is_up_where_the_index_gave_none_that_can_be_drawn(self):
        self.go(recorder("one"))
        self.lost = {"short": web.Gone("HTTP 404")}
        self.assertEqual(self.go(recorder("short"), torn={(DID, "one")}).empty, set())
        self.assertEqual(self.shown(), ["one"])
        self.assertEqual(self.go(recorder("short")).empty, {(DID, "ridge")})

    def names(self):
        return [[name[1] for name in row["named"]] for row in self.tables.up[(DID, "ridge")][1]]

    def test_hold_a_species_back_and_show_it_again_without_listening_again(self):
        with mock.patch.object(self.ear, "hear", return_value=[(False, ((BIRD, 0.9, 0.0), (PARROT, 0.9, 0.0)))]) as hear:
            self.go(recorder("one"))
            self.assertEqual(self.names(), [["Common Bulbul", "Kea"]])
            for hold in ("trade-lists", "Nestor notabilis", f"{DID} trade-lists", f"{DID} Nestor notabilis"):
                self.go(recorder("one"), hold=hold)
                self.assertEqual(self.names(), [["Common Bulbul"]], hold)
                self.go(recorder("one"), hold="did:plc:another trade-lists")
                self.assertEqual(self.names(), [["Common Bulbul", "Kea"]], hold)
        self.assertEqual((hear.call_count, self.fetched), (1, ["one"]))

    def test_hold_a_species_back_while_a_new_recording_cannot_be_fetched(self):
        with mock.patch.object(self.ear, "hear", return_value=[(False, ((BIRD, 0.9, 0.0), (PARROT, 0.9, 0.0)))]):
            self.go(recorder("one"))
        self.lost["two"] = web.Failed("HTTP 503")
        self.assertFalse(self.go(recorder("one", "two"), hold=f"{DID} trade-lists").whole)
        self.assertEqual((self.shown(), self.names()), (["one"], [["Common Bulbul"]]))
        # Nor does a wish wait where nothing of the recorder can be worked out any more, or the index does not give it at all.
        self.go(recorder("one"))
        self.assertEqual(self.names(), [["Common Bulbul", "Kea"]])
        for found in (recorder("two"), Recorder("did:plc:another", "ridge", "", None, ())):
            head = self.tables.up[(DID, "ridge")][0]
            self.go(found, hold="Nestor notabilis")
            self.assertEqual((self.shown(), self.names(), self.tables.up[(DID, "ridge")][0]), (["one"], [["Common Bulbul"]], head))
            self.go(recorder("one"))
        # Without a wish, what is up stays as it is.
        before = self.tables.up[(DID, "ridge")]
        self.go(recorder("one", "two"))
        self.assertIs(self.tables.up[(DID, "ridge")], before)

    def test_take_in_a_changed_status_without_listening_again(self):
        with mock.patch.object(self.ear, "hear", return_value=[(False, ((BIRD, 0.9, 0.0),))]) as hear:
            self.go(recorder("one"))
            with mock.patch.dict(run.listen.SPECIES, {"Pycnonotus barbatus": "NT"}):
                self.go(recorder("one"))
        self.assertEqual((self.tables.up[(DID, "ridge")][1][0]["named"][0][4]["status"], hear.call_count), ("NT", 1))

    def test_name_a_threatened_species_from_0_5_with_its_score_and_nothing_of_it_where_it_is_not_expected(self):
        with mock.patch.object(self.ear, "hear", return_value=[(False, ((HORNBILL, 0.5, 0.0),))]):
            self.go(recorder("one"))
            [name] = self.tables.up[(DID, "ridge")][1][0]["named"]
            self.assertEqual((name[1], name[2], name[4]["status"]), ("Southern Ground-Hornbill", 0.5, "VU"))
            with mock.patch.object(self.ear, "lives_near", return_value=False):
                self.go(recorder("one"))
        self.assertEqual(self.names(), [[]])

    def test_name_red_junglefowl_where_it_is_wild_and_nowhere_else_and_take_it_down_without_listening_again(self):
        with mock.patch.object(self.ear, "hear", side_effect=lambda sounds: [(False, ((BIRD, 0.9, 0.0), (COCK, 0.9, 0.0)))] * len(sounds)) as hear:
            self.go(recorder("one", "two", spot=(18.8, 98.9)), zone="Asia/Bangkok")
            self.assertEqual(self.names(), [["Common Bulbul", "Red Junglefowl"]] * 2)
            # Up already in Africa, as the first version left it: it goes, also from the recording the index could not give.
            self.go(recorder("two"), torn={(DID, "one")})
        self.assertEqual((self.names(), hear.call_count), ([["Common Bulbul"]] * 2, 1))


class TakingDown(unittest.TestCase):
    def left(self, held, there):
        """What is still up of `held` once those of `there` are all there is, and what the log says."""
        tables, log = FakeTables(), io.StringIO()
        tables.up = dict.fromkeys(held)
        with contextlib.redirect_stdout(log):
            run.take_down(tables.held(), set(there), tables)
        return set(tables.up), log.getvalue()

    def test_takes_down_a_recorder_that_is_gone(self):
        self.assertEqual(self.left([(DID, "ridge"), (DID, "gone")], [(DID, "ridge"), (DID, "new")])[0], {(DID, "ridge")})

    def test_takes_down_a_large_community_that_left(self):
        others = [(f"did:plc:{n}", "one") for n in range(98)]
        self.assertEqual(self.left([*others, *((DID, str(n)) for n in range(19))], others)[0], set(others))

    def test_leaves_all_up_and_goes_on_where_a_great_many_are_gone(self):
        for held, there in (([(DID, str(n)) for n in range(30)], [(DID, "0")]), ([(DID, str(n)) for n in range(30)], [(DID, "new")]), ([(f"did:plc:{n}", "one") for n in range(30)], [])):
            up, log = self.left(held, there)
            self.assertEqual(up, set(held))
            self.assertIn("not_taken_down", log)


class Listing(unittest.TestCase):
    def test_keeps_up_what_the_index_could_not_give(self):
        deployment = lambda key: {"uri": f"at://{DID}/app.gainforest.ac.deployment/{key}", "name": key, "decimalLatitude": None, "decimalLongitude": None}
        state = State(":memory:")
        self.addCleanup(state.db.close)
        for unnamed, unread, there in ((0, 0, set()), (0, 1, {(DID, "ridge")}), (1, 0, {(DID, "ridge"), (DID, "torn")})):
            names = [deployment("ridge"), deployment("torn")]
            answers = [([deployment("ridge")], unnamed), ([], unread), *([(names, 0)] if unnamed else []), ([{"uri": f"at://{DID}/app.gainforest.ac.audio/one"}], 0)]
            with mock.patch.object(run.look, "every", side_effect=answers), contextlib.redirect_stdout(io.StringIO()):
                found = run.listed(state, set(), None)
                self.assertEqual((found[0], found[3]), (there, {(DID, "one")} if unread else set()))


class Photographs(unittest.TestCase):
    def photo(self, license, number=1, host=photos.HOST):
        return {"id": number, "license_code": license, "attribution_name": "Someone", "medium_url": f"{host}photos/{number}/medium.jpg"}

    def test_are_the_first_that_may_be_used_with_whose_it_is(self):
        taxon = {"default_photo": self.photo("cc-by-nc"), "taxon_photos": [{"photo": self.photo(None)}, {"photo": self.photo("cc-by-sa")}, {"photo": self.photo("cc-by", 7)}, {"photo": self.photo("cc0", 8)}]}
        self.assertEqual(photos.chosen("Avis prima", taxon), {"species": "Avis prima", "picture": f"{photos.HOST}photos/7/medium.jpg", "page": "https://www.inaturalist.org/photos/7", "by": "Someone", "license": "CC BY"})

    def test_are_none_where_none_may_be_used(self):
        for photo in (self.photo("cc-by-nc-nd"), self.photo("cc0", host="https://elsewhere.example/"), None):
            self.assertIsNone(photos.chosen("Avis prima", {"default_photo": photo}))


if __name__ == "__main__":
    unittest.main()
