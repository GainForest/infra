"""What is told of the job elsewhere: counts, and nothing that names anybody."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
import warnings
from unittest import mock

import numpy as np

from soundclocks import look, run, sound, status, web
from tests.test_run import FakeEar, FakeTables

DID = "did:plc:madeupforest"
#: Every line a run can write, as run.py writes them.
LINES = [
    ("began", {}), ("listed", {"round": 27, "recorders": 116, "recordings": 126_530, "new": 40, "without_a_place": 3}),
    ("worked", {"recordings": 30, "left": 10}), ("worked", {"recordings": 9, "left": 0}), ("waits", {"account": DID, "recorder": "ridge", "not_fetched": 2}),
    ("waits", {"account": DID, "recorder": "river", "not_fetched": 1}), ("published", {"account": DID, "recorder": "farm", "recordings": 7, "named": True}),
    ("not_published", {"account": DID, "recorder": "pond", "why": f"HTTP 500 {DID}"}), ("taken_down", {"account": DID, "recorder": "hill"}), ("photo_failed", {"why": "HTTP 500"}),
]


class Status(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(setattr, status, "_folder", None)
        self.folder = pathlib.Path(folder.name)

    def go(self, *lines):
        with mock.patch("builtins.print"):
            for event, more in lines:
                run.say(event, **more)
        return status.status(self.folder)

    def test_a_run_in_counts(self):
        status.follow(self.folder)
        with mock.patch.object(status, "alive", return_value=True):
            self.assertEqual((self.go(*LINES)["running"], status.status(self.folder)["done_today"]), (True, False))
        shown = self.go(("done", {"day": status.moment()[:10], "round": 27, "whole": False, "minutes": 52.1}))
        self.assertEqual({name: value for name, value in shown["run"].items() if name not in ("began", "ended", "day")}, {
            "how": "done", "worked": 39, "published": 1, "not_published": 1, "waits": {"recorders": 2, "recordings": 3}, "recorders": 116, "recordings": 126_530, "new": 40, "whole": False, "minutes": 52.1})
        self.assertEqual((shown["running"], shown["done_today"]), (False, True))
        self.assertNotIn(DID, (self.folder / status.FILE).read_text())
        for name in ("ridge", "farm", "HTTP"):
            self.assertNotIn(name, json.dumps(shown))

    def test_a_run_that_failed_and_one_that_was_stopped(self):
        status.follow(self.folder)
        self.go(*LINES, ("done", {"day": "2026-12-01", "whole": True, "minutes": 1}))
        status.follow(self.folder)
        shown = self.go(("began", {}), ("failed", {"why": f"the index: {DID}"}))
        self.assertEqual((shown["run"]["how"], shown["reached"]["day"], shown["done_today"]), ("failed", "2026-12-01", False))
        self.assertNotIn(DID, json.dumps(shown))
        status.follow(self.folder)
        with mock.patch.object(status, "alive", return_value=False):
            self.assertEqual(self.go(("began", {}))["run"]["how"], "stopped")

    def test_a_run_that_ends_while_it_is_looked_at_was_not_stopped(self):
        status.follow(self.folder)
        self.go(("began", {}))

        def ends(pid):
            self.go(("done", {"day": "2026-12-01", "whole": True, "minutes": 1}))
            return False

        with mock.patch.object(status, "alive", ends):
            self.assertEqual(status.status(self.folder)["run"]["how"], "done")

    def test_a_note_that_cannot_be_written_stops_no_run(self):
        status.follow(self.folder / "gone")
        self.assertIsNone(self.go(*LINES)["run"])

    def test_the_command_changes_nothing(self):
        got = subprocess.run([sys.executable, "-m", "soundclocks.status"], capture_output=True, text=True, env={**os.environ, "SOUNDCLOCKS_STATE": str(self.folder)}, check=True)
        self.assertEqual(json.loads(got.stdout) | {"at": ""}, {"ok": True, "at": "", "running": False, "done_today": False, "run": None, "reached": None})
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_a_process_is_a_run_or_it_is_not(self):
        with subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", "soundclocks.run"]) as going:
            self.assertTrue(status.alive(going.pid))
            going.kill()
            going.wait()
            self.assertFalse(status.alive(going.pid))
        # Another process may have the number of a run that is long over.
        with subprocess.Popen(["sleep", "30"]) as other:
            self.assertFalse(status.alive(other.pid))
            other.kill()


class Ear(FakeEar):
    def __enter__(self):
        return self

    def __exit__(self, *error):
        return None


class WholeRun(unittest.TestCase):
    """Through `main`, as launchd starts it."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(setattr, status, "_folder", None)
        self.folder, self.tables = pathlib.Path(folder.name), FakeTables()
        self.tables.left_out = self.tables.pictured = set

    def main(self, *arguments: str) -> dict:
        uri = f"at://{DID}/app.gainforest.ac"

        def every(kind, fields):
            if kind == run.RECORDER:
                return [{"uri": f"{uri}.deployment/ridge", "name": "Ridge", "decimalLatitude": None, "decimalLongitude": None}], 0
            return [{"uri": f"{uri}.audio/{key}", "name": key, "accessUri": f"https://example.org/{key}", "createdAt": "2026-12-28T00:00:00Z", "deploymentRef": f"{uri}.deployment/ridge",
                     "metadata": {"recordedAt": "2026-12-27T03:00:00Z"}, "blob": {"file": {"ref": f"content-{key}"}}} for key in ("a", "b")], 0

        # `main` keeps its lock and its file open until the process ends.
        warnings.simplefilter("ignore", ResourceWarning)
        with mock.patch.dict(os.environ, {"SOUNDCLOCKS_STATE": str(self.folder)}), mock.patch("sys.argv", ["run", *arguments]), \
             mock.patch.object(web, "ask", return_value=json.dumps({"rounds": [{"id": 26, "end": "2026-12-20T00:00:00Z"}]})), mock.patch.object(look, "every", every), \
             mock.patch.object(run, "Tables", lambda: self.tables), mock.patch.object(run.listen, "Ear", lambda workers: Ear()), mock.patch.object(web, "recording", return_value=b""), \
             mock.patch.object(sound, "read_wav", return_value=(np.zeros(4, "<i2"), 48_000)), mock.patch.object(sound, "loudness", return_value=[1, 2, 3, 4, 5]), mock.patch("builtins.print"):
            self.assertEqual(run.main(), 0)
        return status.status(self.folder)

    def test_a_run_over_everybody_is_told(self):
        shown = self.main("--now")
        self.assertEqual([shown["run"][name] for name in ("how", "recorders", "recordings", "new", "worked", "published", "whole")], ["done", 1, 2, 2, 2, 1, True])
        self.assertTrue(shown["done_today"])

    def test_one_community_alone_and_a_plan_are_not(self):
        self.main("--now", "--only", DID)
        self.main("--plan")
        self.assertFalse((self.folder / status.FILE).exists())


if __name__ == "__main__":
    unittest.main()
