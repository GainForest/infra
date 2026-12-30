"""When a run is due: once a day by UTC, whatever the BioBlitz does. Through `main`, as launchd starts it."""
import contextlib
import datetime
import io
import json
import os
import pathlib
import tempfile
import unittest
import warnings
from unittest import mock

import numpy as np

from soundclocks import look, run, web
from soundclocks.state import MOST_DAYS, State
from tests.test_run import DID, FakeEar, FakeTables

CALENDAR = {"rounds": [{"id": 26, "end": "2026-12-27T23:59:59.999Z"}, {"id": 27, "end": "2027-01-03T23:59:59.999Z"}]}


class Ear(FakeEar):
    def __enter__(self):
        return self

    def __exit__(self, *error):
        return None


class Tables(FakeTables):
    """Counts what is written, so a day that writes nothing can be told."""

    def __init__(self):
        super().__init__()
        self.writes = 0

    def left_out(self):
        return self.out

    def pictured(self):
        return set()

    def publish(self, *given):
        super().publish(*given)
        self.writes += 1

    def take_down(self, *given):
        super().take_down(*given)
        self.writes += 1


class Days(unittest.TestCase):
    def setUp(self):
        # `main` keeps its lock and its file open until the process ends, which here is many runs long.
        warnings.simplefilter("ignore", ResourceWarning)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, self.tables, self.ear = pathlib.Path(folder.name), Tables(), Ear()
        self.calendar, self.keys, self.lost, self.fetched, self.listings, self.index_is_down = CALENDAR, ["one"], set(), [], 0, False

    def every(self, kind, fields):
        if self.index_is_down:
            raise web.Failed("the index: HTTP 502")
        if kind == run.RECORDER:
            self.listings += 1
            return [{"uri": f"at://{DID}/app.gainforest.ac.deployment/ridge", "name": "Ridge", "decimalLatitude": None, "decimalLongitude": None}], 0
        return [
            {"uri": f"at://{DID}/app.gainforest.ac.audio/{key}", "name": f"{key}.WAV", "accessUri": f"https://example.org/{key}", "createdAt": "2026-12-28T00:00:00Z",
             "deploymentRef": f"at://{DID}/app.gainforest.ac.deployment/ridge", "metadata": {"recordedAt": "2026-12-27T03:00:00Z"}, "blob": {"file": {"ref": f"content-{key}"}}}
            for key in self.keys
        ], 0

    def ask(self, url):
        if self.calendar is None:
            raise web.Failed("HTTP 503")
        return json.dumps(self.calendar)

    def recording(self, url):
        key = url.rsplit("/", 1)[1]
        self.fetched.append(key)
        if key in self.lost:
            raise web.Failed("HTTP 503")
        return b""

    def at(self, moment, *arguments):
        """A run started at a moment: its exit code, and what it logged."""
        log = io.StringIO()
        with mock.patch.dict(os.environ, {"SOUNDCLOCKS_STATE": str(self.folder)}), mock.patch("sys.argv", ["run", *arguments]), \
             mock.patch.object(run, "now", return_value=look.moment(moment)), mock.patch.object(web, "ask", side_effect=self.ask), \
             mock.patch.object(look, "every", side_effect=self.every), mock.patch.object(run, "Tables", return_value=self.tables), \
             mock.patch.object(run.listen, "Ear", return_value=self.ear), mock.patch.object(web, "recording", side_effect=self.recording), \
             mock.patch.object(run.sound, "read_wav", return_value=(np.zeros(4, "<i2"), 48_000)), mock.patch.object(run.sound, "loudness", return_value=[1, 2, 3, 4, 5]), \
             contextlib.redirect_stdout(log):
            code = run.main()
        return code, [json.loads(line) for line in log.getvalue().splitlines()]

    def shown(self):
        return [row["recording"] for row in self.tables.up[(DID, "ridge")][1]]

    def test_have_one_run_each_by_utc_also_while_no_round_closes(self):
        code, log = self.at("2026-12-30T00:20:00Z")
        self.assertEqual((code, log[-1]["event"], log[-1]["day"], log[-1]["round"], log[-1]["whole"]), (0, "done", "2026-12-30", 26, True))
        self.calendar = None  # The rest of the day asks it nothing.
        for hour in range(1, 24):
            self.assertEqual(self.at(f"2026-12-30T{hour:02}:20:00Z"), (0, []))
        self.calendar = CALENDAR
        self.assertEqual(self.listings, 1)
        self.keys.append("two")
        self.assertEqual(self.at("2026-12-31T00:20:00Z")[1][-1]["round"], 26)
        self.assertEqual((self.listings, self.shown(), self.fetched), (2, ["one", "two"], ["one", "two"]))

    def test_write_nothing_when_nothing_is_new_also_after_another_round_closed(self):
        self.at("2027-01-05T00:20:00Z")
        up = dict(self.tables.up)
        for moment, number in (("2027-01-06T00:20:00Z", 27), ("2027-01-07T00:20:00Z", 27)):
            code, log = self.at(moment)
            self.assertEqual((code, [line["event"] for line in log], log[-1]["round"]), (0, ["listed", "done"], number))
        self.assertEqual((self.tables.writes, self.ear.heard, self.tables.up), (1, 1, up))
        self.assertEqual(self.tables.up[(DID, "ridge")][0]["round"], 26)

    def test_try_what_could_not_be_fetched_again_the_next_day_and_say_that_something_is_left(self):
        self.lost.add("one")
        code, log = self.at("2026-12-30T00:20:00Z")
        self.assertEqual((code, log[-1]["event"], log[-1]["whole"]), (1, "done", False))
        self.assertEqual(self.at("2026-12-30T01:20:00Z"), (0, []))
        self.lost.clear()
        self.assertEqual(self.at("2026-12-31T00:20:00Z")[0], 0)
        self.assertEqual(self.shown(), ["one"])

    def test_take_six_of_them_before_a_recording_counts_as_gone(self):
        self.keys, self.lost = ["one", "two"], {"two"}
        first = look.moment("2026-12-30T00:20:00Z")
        codes = [self.at((first + datetime.timedelta(hours=hour)).isoformat())[0] for hour in range(24 * (MOST_DAYS - 1))]
        self.assertEqual((sum(codes), self.fetched.count("two"), self.tables.up), (MOST_DAYS - 1, MOST_DAYS - 1, {}))
        self.assertEqual(self.at((first + datetime.timedelta(days=MOST_DAYS - 1)).isoformat())[0], 0)
        self.assertEqual((self.shown(), self.fetched.count("two")), (["one"], MOST_DAYS))

    def test_are_not_done_by_a_run_that_failed_or_stopped(self):
        self.calendar = None
        self.assertEqual(self.at("2026-12-29T23:20:00Z")[0], 1)
        self.calendar, self.index_is_down = CALENDAR, True
        for hour in range(3):
            code, log = self.at(f"2026-12-30T{hour:02}:20:00Z")
            self.assertEqual((code, log[-1]["event"]), (1, "failed"))
        self.index_is_down = False
        with mock.patch.object(self.ear, "hear", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.at("2026-12-30T03:20:00Z")
        self.assertEqual(self.at("2026-12-30T04:20:00Z")[1][-1]["event"], "done")
        self.assertEqual(self.at("2026-12-30T05:20:00Z"), (0, []))

    def test_count_a_run_for_the_one_it_began_on(self):
        # Its last step ends past midnight.
        with mock.patch.object(run, "add_photos", side_effect=lambda *_: setattr(run.now, "return_value", look.moment("2026-12-31T02:00:00Z"))):
            self.assertEqual(self.at("2026-12-30T23:50:00Z")[1][-1]["day"], "2026-12-30")
        self.assertEqual(self.at("2026-12-31T02:20:00Z")[1][-1]["event"], "done")

    def test_are_left_open_by_a_run_of_one_account_and_by_a_plan(self):
        self.at("2026-12-30T00:10:00Z", "--now", "--only", DID)
        self.at("2026-12-30T00:15:00Z", "--plan")
        self.assertEqual(self.at("2026-12-30T00:20:00Z")[1][-1]["event"], "done")
        # Both, and a run of everything, go on when the day is done.
        for arguments, last in ((["--now", "--only", DID], "done"), (["--plan"], "listed"), (["--now"], "done")):
            self.assertEqual(self.at("2026-12-30T01:20:00Z", *arguments)[1][-1]["event"], last)

    def test_begin_anew_on_a_machine_that_ran_after_each_round(self):
        state = State(self.folder / "soundclocks.sqlite")
        state.put("round", "26")
        state.db.close()
        self.assertEqual(self.at("2026-12-30T00:20:00Z")[1][-1]["event"], "done")

    def test_fail_aloud_where_the_calendar_has_no_round_for_the_tables(self):
        self.calendar = {"rounds": []}
        code, log = self.at("2026-12-30T00:20:00Z")
        self.assertEqual((code, [line["event"] for line in log], self.listings), (1, ["failed"], 0))


if __name__ == "__main__":
    unittest.main()
