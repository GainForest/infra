"""What is told of the job elsewhere: counts, and nothing that names anybody."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from soundclocks import run, status

DID = "did:plc:madeupforest"
#: Every line a run can write, as run.py and dataset.py write them.
LINES = [
    ("began", {}), ("listed", {"round": 27, "recorders": 116, "recordings": 126_530, "new": 40, "without_a_place": 3}),
    ("worked", {"recordings": 30, "left": 10}), ("worked", {"recordings": 9, "left": 0}), ("waits", {"account": DID, "recorder": "ridge", "not_fetched": 2}),
    ("waits", {"account": DID, "recorder": "river", "not_fetched": 1}), ("published", {"account": DID, "recorder": "farm", "recordings": 7, "named": True}),
    ("not_published", {"account": DID, "recorder": "pond", "why": f"HTTP 500 {DID}"}), ("taken_down", {"account": DID, "recorder": "hill"}), ("photo_failed", {"why": "HTTP 500"}),
    ("dataset", {"in_step": True, "rows": 126_527, "files": 132, "bytes": 5_000_000, "sent": 4, "withdrawn": 1, "old_deleted": 4, "waiting": 3}),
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
        self.assertEqual((shown["running"], shown["done_today"], shown["dataset"]["in_step"], shown["dataset"]["rows"]), (False, True, True, 126_527))
        self.assertNotIn(DID, (self.folder / status.FILE).read_text())
        for name in ("ridge", "farm", "HTTP"):
            self.assertNotIn(name, json.dumps(shown))

    def test_a_run_that_failed_and_one_that_was_stopped(self):
        status.follow(self.folder)
        self.go(*LINES, ("done", {"day": "2026-12-01", "whole": True, "minutes": 1}))
        status.follow(self.folder)
        shown = self.go(("began", {}), ("failed", {"why": f"the index: {DID}"}))
        self.assertEqual((shown["run"]["how"], shown["reached"]["day"], shown["dataset"]["in_step"], shown["done_today"]), ("failed", "2026-12-01", True, False))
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

    def test_when_the_dataset_was_last_in_step(self):
        status.follow(self.folder)
        at = self.go(*LINES)["dataset"]["at"]
        for later in ("2027-01-01T00:00:00+00:00", "2027-01-02T00:00:00+00:00"):
            with mock.patch.object(status, "moment", return_value=later):
                shown = self.go(("dataset_failed", {"why": "sending: HTTP 500"}))["dataset"]
            self.assertEqual(shown["at"], later)
            self.assertEqual((shown["in_step"], shown["in_step_at"], shown["problem"], shown["rows"]), (False, at, "sending: HTTP 500", 126_527))
        self.assertNotIn("problem", self.go(LINES[-1])["dataset"])

    def test_the_command_changes_nothing(self):
        got = subprocess.run([sys.executable, "-m", "soundclocks.status"], capture_output=True, text=True, env={**os.environ, "SOUNDCLOCKS_STATE": str(self.folder)}, check=True)
        self.assertEqual(json.loads(got.stdout) | {"at": ""}, {"ok": True, "at": "", "running": False, "done_today": False, "run": None, "reached": None, "dataset": None})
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


if __name__ == "__main__":
    unittest.main()
