"""The private dataset, through the Hub's own library and a Hub that stands in for the real one (stand_in_hub.py)."""
import contextlib
import dataclasses
import io
import json
import logging
import os
import pathlib
import re
import tempfile
import unittest
from unittest import mock

from soundclocks import dataset, hub, listen, look, run, sound, status, web
from soundclocks.look import Recorder, Recording
from soundclocks.state import PIPELINE, Settled, State
from tests.stand_in_hub import TOKEN, StandInHub
from tests.test_run import DID, FakeEar, FakeTables

OTHER = "did:plc:othermadeup"
BIRD, OWL = "Pycnonotus barbatus_Common Bulbul", "Strix woodfordii_African Wood-Owl"


def recording(account: str, key: str, day="2026-12-20") -> Recording:
    return Recording(key, f"{account} bafk{key}", f"https://www.gainforest.app/api/audiomoth/recordings?key={key}", f"{key}.WAV", day, 65)


def recorder(key: str, *keys: str, account=DID, spot=(0.3, 32.5), day="2026-12-20") -> Recorder:
    return Recorder(account, key, "Ridge above the school", spot, tuple(recording(account, one, day) for one in keys))


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, self.hub, self.out, self.lines = pathlib.Path(folder.name), StandInHub(), set(), []
        self.addCleanup(self.hub.close)
        self.state, self.said = self.new_state("one"), io.StringIO()
        listener = logging.StreamHandler(self.said)
        logging.getLogger("huggingface_hub").addHandler(listener)
        self.addCleanup(logging.getLogger("huggingface_hub").removeHandler, listener)
        for patch in (mock.patch.dict(os.environ, {"HF_TOKEN": TOKEN, "HF_ENDPOINT": self.hub.address, "SOUNDCLOCKS_STATE": str(self.folder)}), mock.patch.object(hub, "PAUSES", (0, 0)), mock.patch("huggingface_hub.utils._http.time.sleep")):
            patch.start()
            self.addCleanup(patch.stop)

    def new_state(self, name: str) -> State:
        state = State(self.folder / f"{name}.sqlite")
        self.addCleanup(state.db.close)
        return state

    def settle(self, *recorders: Recorder, **came):
        """Everything of some recorders worked out, each recording with a bird of its own score."""
        values = {"loudness": (1, 2, 3, 4, 757_845), "rate": 48_000, "voice": False, **came}
        self.state.settle({one.content: Settled(**{"heard": ((BIRD, 0.5 + n / 1000, 3.0), (OWL, 0.9, 57.0)), **values}) for each in recorders for n, one in enumerate(each.recordings)})

    def go(self, *mine: Recorder, there=None, torn=frozenset()) -> dict:
        """The end of a run over these recorders. Its last line."""
        everything = {(one.account, each.key) for one in mine for each in one.recordings}
        self.lines, self.hub.asked = [], []
        shown = tuple(one for one in mine if one.account not in self.out)
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            dataset.listed(list(shown), there or {(one.account, one.key) for one in mine}, everything | torn, torn)
            dataset.keep(lambda event, **more: self.lines.append({"event": event, **more}), self.state, lambda: self.out)
        text = json.dumps(self.lines) + errors.getvalue() + self.said.getvalue()
        for name in (TOKEN, DID, OTHER, "Strix", "Ridge", "http://", "https://", "0.3"):
            self.assertNotIn(name, text)
        return self.lines[-1] if self.lines else None

    def rows(self) -> dict[str, dict]:
        """What somebody who loads the dataset gets, by recording."""
        return {row["recording"]: row for data in self.hub.data().values() for row in dataset.unpacked(data)}

    def assertInStep(self, line: dict, **more):
        self.assertEqual({name: line.get(name) for name in ("event", "in_step", *more)}, {"event": "dataset", "in_step": True, **more})
        self.assertEqual(set(self.hub.large), {what for kind, what in self.hub.head.values() if kind == "lfs"}, "the Hub keeps what the newest version names, and nothing else")


class Rows(Case):
    def test_a_first_run_sends_what_the_machine_has(self):
        ridge, river = recorder("ridge", "a", "b"), recorder("river", "c", account=OTHER, spot=None)
        self.settle(ridge, river)
        self.state.settle({f"{DID} bafkb": Settled(why="not a WAV file")})
        self.assertInStep(self.go(ridge, river), rows=3, files=2, sent=3, withdrawn=0, waiting=0)
        rows = self.rows()
        self.assertEqual({name: str(value) for name, value in rows["a"].items()}, {
            "recording": "a", "account": DID, "recorder": "ridge", "content": "bafka", "recorded_at": "2026-12-20 01:05:00+00:00", "latitude": "0.3", "longitude": "32.5",
            "model": "BirdNET", "model_version": "3.0", "pipeline": PIPELINE, "window_seconds": "3.0", "score_floor": "0.5", "voice_floor": "0.01", "every_species": str(dataset.tells(self.state)),
            "why_no_result": "None", "sample_rate": "48000", "voice": "False", "loudness": "[1, 2, 3, 4, 757845]", "loudness_method": "pmn-2",
            "heard": str([{"scientific": "Pycnonotus barbatus", "english": "Common Bulbul", "score": 0.5, "second": 3.0}, {"scientific": "Strix woodfordii", "english": "African Wood-Owl", "score": 0.9, "second": 57.0}])})
        self.assertEqual([rows["b"][name] for name in ("why_no_result", "loudness", "heard", "voice", "sample_rate")], ["not a WAV file", None, None, None, None])
        self.assertIsNone(rows["c"]["latitude"])

    def test_no_sound_no_address_and_no_name_in_a_path(self):
        self.settle(recorder("ridge", "a"))
        self.go(recorder("ridge", "a"))
        for path, data in self.hub.data().items():
            self.assertRegex(path, r"^data/birdnet-3\.0-1/[0-9a-f]{20}/2026-12-[0-9a-f]{20}\.parquet$")
            self.assertNotIn("http", str(dataset.unpacked(data)))
        self.assertEqual(self.hub.head["README.md"][1], dataset.CARD.read_bytes())

    def test_a_run_with_nothing_new_writes_nothing(self):
        self.settle(recorder("ridge", "a"))
        self.go(recorder("ridge", "a"))
        self.assertInStep(self.go(recorder("ridge", "a")), rows=1, sent=0, old_deleted=0)
        self.assertEqual(self.hub.writes(), [])

    def test_only_the_file_with_something_new_is_sent_and_the_old_one_is_deleted(self):
        ridge, river = recorder("ridge", "a"), recorder("river", "c")
        self.settle(ridge, river)
        self.go(ridge, river)
        more = recorder("ridge", "a", "b")
        self.settle(more)
        self.assertInStep(self.go(more, river), rows=3, files=2, sent=1, withdrawn=0, old_deleted=1)
        self.assertEqual(self.hub.writes(), ["upload", "commit", "forget"])

    def test_a_month_has_its_own_file(self):
        both = dataclasses.replace(recorder("ridge"), recordings=(recording(DID, "a", "2026-11-30"), recording(DID, "b", "2026-12-01")))
        self.settle(both)
        self.assertInStep(self.go(both), files=2)

    def test_many_changes_go_in_several_commits(self):
        many = [recorder(f"spot{n}", f"key{n}") for n in range(7)]
        self.settle(*many)
        with mock.patch.object(dataset, "COMMIT", 3):
            self.assertInStep(self.go(*many), rows=7)
        self.assertEqual(self.hub.writes().count("commit"), 3)

    def test_a_row_says_whether_every_species_was_kept(self):
        # The table of the job that keeps them all.
        self.state.db.execute("create table if not exists whole (content text, pipeline text, primary key (content, pipeline))")
        self.settle(recorder("ridge", "a", "b"))
        with self.state.db:
            self.state.db.execute("delete from whole")
            self.state.db.execute("insert into whole values (?, ?)", (f"{DID} bafka", PIPELINE))
        self.go(recorder("ridge", "a", "b"))
        self.assertEqual({key: row["every_species"] for key, row in self.rows().items()}, {"a": True, "b": False})

    def test_two_models_have_rows_of_their_own(self):
        other = dataclasses.replace(dataset.MODELS[PIPELINE], name="Perch", version="2", folder="perch-2-1", loudness=None)
        self.settle(recorder("ridge", "a", "b"))
        self.go(recorder("ridge", "a", "b"))
        with mock.patch.dict(dataset.MODELS, {"perch-2 1": other}), mock.patch.dict(dataset.PIPELINES, {"perch-2-1": "perch-2 1"}):
            with self.state.db:
                self.state.db.execute("insert into settled select content, 'perch-2 1', loudness, rate, voice, heard, why from settled where content = ?", (f"{DID} bafka",))
            self.assertInStep(self.go(recorder("ridge", "a", "b")), rows=3, sent=1)
        # The first model's own job knows nothing of the other, and what is deleted leaves both.
        self.assertInStep(self.go(recorder("ridge", "a", "b")), rows=3, sent=0)
        self.assertInStep(self.go(recorder("ridge", "b")), rows=1, withdrawn=2)

    def test_the_models_and_the_card_know_what_the_job_does(self):
        model = dataset.MODELS[PIPELINE]
        self.assertEqual((f"{model.name} {model.version}", model.floor, model.voice_floor), (listen.MODEL, listen.CUTOFF, listen.VOICE))
        self.assertEqual(dataset.MOST_GONE, run.MOST_GONE)
        card = dataset.CARD.read_text()
        for folder in dataset.PIPELINES:
            self.assertIn(f"data_files: data/{folder}/*/*.parquet\n", card)
        for name in dataset.schema().names + ["scientific", "english", "score", "second"]:
            self.assertIn(f"`{name}`", card)
        self.assertIn("\nviewer: false\n", card, "or the Hub makes copies of its own, which outlive a deletion")


class Private(Case):
    def test_nothing_is_written_unless_the_hub_says_that_it_is_private(self):
        self.settle(recorder("ridge", "a"))
        for private in (False, None):
            self.hub.private = private
            self.assertEqual(self.go(recorder("ridge", "a"))["event"], "dataset_refused")
            self.assertEqual(self.hub.writes(), [])
            self.assertEqual(self.hub.private, private, "who can see it is a person's to change")

    def test_it_is_asked_again_before_each_write(self):
        self.settle(recorder("ridge", "a"))
        self.go(recorder("ridge", "a"))
        self.settle(recorder("ridge", "a", "b"))

        def public():
            self.hub.private = False

        # After it was read, and right before the commit.
        packed, old = dataset.packed, hub.Listing.old
        with mock.patch.object(dataset, "packed", side_effect=lambda rows: public() or packed(rows)):
            self.assertEqual((self.go(recorder("ridge", "a", "b"))["event"], self.hub.writes()), ("dataset_refused", []))
        # Right before the deletion.
        self.hub.private = True
        with mock.patch.object(hub.Listing, "old", lambda listing: public() or old(listing)):
            self.assertEqual((self.go(recorder("ridge", "a", "b"))["event"], self.hub.writes()), ("dataset_refused", ["upload", "commit"]))

    def test_no_code_makes_a_dataset_or_changes_who_sees_one(self):
        for file in pathlib.Path(hub.__file__).parent.glob("*.py"):
            self.assertIsNone(re.search(r"create_repo|update_repo|visibility|private\s*=\s*False", file.read_text()), file.name)

    def test_without_a_token_nothing_is_asked(self):
        status.follow(self.folder)
        self.addCleanup(setattr, status, "_folder", None)
        with mock.patch.dict(os.environ, {"HF_TOKEN": ""}):
            self.assertIsNone(self.go(recorder("ridge", "a")))
        self.assertEqual((self.hub.asked, status.status(self.folder)["dataset"]["problem"]), ([], "there is no HF_TOKEN in job.env"))


class Failing(Case):
    def test_whatever_fails_the_next_run_brings_it_in_step(self):
        for step in ("info", "large", "ask", "batch", "upload", "commit", "forget", "refs"):
            for fault in (403, 500, "lost"):
                with self.subTest(step=step, fault=fault):
                    keys = [f"{step}{fault}{n}" for n in range(3)]
                    self.settle(recorder("ridge", *keys[:2]))
                    self.assertInStep(self.go(recorder("ridge", *keys[:2])))
                    self.settle(recorder("ridge", *keys[1:]))
                    self.hub.faults[step] = fault
                    line = self.go(recorder("ridge", *keys[1:]))
                    self.assertEqual(line["event"], "dataset_failed", line)
                    self.assertTrue({keys[1]} <= set(self.rows()), "what was there and still is stays readable")
                    self.hub.faults.clear()
                    self.assertInStep(self.go(recorder("ridge", *keys[1:])), rows=2)
                    self.assertEqual(set(self.rows()), set(keys[1:]))

    def test_a_half_upload_changes_nothing(self):
        two = recorder("ridge", "a"), recorder("river", "c")
        self.settle(*two)
        self.hub.before["upload"] = lambda: self.hub.faults.update(upload=403)
        self.assertEqual(self.go(*two)["event"], "dataset_failed")
        self.assertEqual(self.hub.data(), {})
        self.hub.faults.clear()
        self.assertInStep(self.go(*two), rows=2)

    def test_a_commit_of_somebody_else_is_never_written_over(self):
        self.settle(recorder("ridge", "a"))
        self.hub.before["upload"] = lambda: self.hub.commit({**self.hub.head, "notes.txt": ("git", b"by hand")})
        line = self.go(recorder("ridge", "a"))
        self.assertEqual((line["event"], line["why"]), ("dataset_failed", "sending: HTTP 412"))
        self.assertInStep(self.go(recorder("ridge", "a")), rows=1)

    def test_a_file_whose_content_the_hub_lost_is_sent_again(self):
        self.settle(recorder("ridge", "a"))
        self.go(recorder("ridge", "a"))
        self.hub.large.clear()
        self.assertInStep(self.go(recorder("ridge", "a")), rows=1)

    def test_copies_the_hub_made_are_told(self):
        self.settle(recorder("ridge", "a"))
        self.hub.copies = ["parquet"]
        self.assertIn("support has to delete them", self.go(recorder("ridge", "a"))["why"])

    def test_a_mistake_of_this_code_stops_no_run(self):
        self.settle(recorder("ridge", "a"))
        with mock.patch.object(dataset, "packed", side_effect=ValueError(f"{DID} at 0.3")):
            self.assertEqual(self.go(recorder("ridge", "a")), {"event": "dataset_failed", "why": "ValueError"})


class Leaving(Case):
    def setUp(self):
        super().setUp()
        self.all = [recorder("ridge", "a", "b"), recorder("river", "c"), recorder("farm", "d", "e", account=OTHER)]
        self.settle(*self.all)
        self.go(*self.all)
        self.before = dict(self.hub.large)

    def assertNowhere(self, *keys: str):
        for data in self.hub.large.values():
            self.assertFalse({row["recording"] for row in dataset.unpacked(data)} & set(keys))
        named = {what for one in self.hub.versions for kind, what in one.files.values() if kind == "lfs"}
        self.assertEqual(named & set(self.before) - set(self.hub.large), set(), "no earlier version names what is gone")

    def test_a_deleted_recording(self):
        self.assertInStep(self.go(recorder("ridge", "b"), *self.all[1:]), rows=4, withdrawn=1, sent=1)
        self.assertNowhere("a")

    def test_a_deleted_recorder(self):
        self.assertInStep(self.go(*self.all[1:]), rows=3, withdrawn=2, sent=0)
        self.assertNowhere("a", "b")

    def test_a_community_that_is_left_out_even_while_the_run_goes_on(self):
        self.out = {OTHER}
        self.assertInStep(self.go(*self.all), rows=3)
        self.assertNowhere("d", "e")

    def test_a_deletion_that_failed_half_way_is_finished_by_the_next_run(self):
        self.hub.faults["forget"] = 500
        self.assertEqual(self.go(*self.all[1:])["event"], "dataset_failed")
        self.hub.faults.clear()
        self.assertInStep(self.go(*self.all[1:]), withdrawn=0, old_deleted=1)
        self.assertNowhere("a", "b")

    def test_an_index_that_lost_much_takes_nothing_away(self):
        many = [recorder(f"spot{n}", f"key{n}") for n in range(30)]
        self.settle(*many)
        self.assertInStep(self.go(*self.all, *many), rows=35)
        line = self.go(*self.all, *many[:20])
        self.assertEqual((line["event"], line["rows"], self.lines[0]["in_step"], len(self.rows())), ("dataset_held", 10, False, 35))
        # What is new is sent all the same, and a community that asked to be left out leaves.
        self.out, new = {OTHER}, recorder("ridge", "a", "b", "new")
        self.settle(new)
        self.assertEqual(self.go(new, *self.all[1:], *many[:20])["event"], "dataset_held")
        self.assertEqual((set(self.rows()) >= {"new", "key29"}, "d" in self.rows()), (True, False))
        # Somebody looked, and they were deleted indeed.
        with mock.patch.dict(os.environ, {dataset.LET_GO: "1"}):
            self.assertInStep(self.go(new, self.all[1], *many[:20]), withdrawn=10)
        self.assertNowhere("key29", "d")

    def test_many_recordings_of_one_recorder_at_once(self):
        big = recorder("big", *(f"n{n}" for n in range(300)))
        self.settle(big)
        self.go(*self.all, big)
        self.assertEqual(self.go(*self.all, recorder("big", "n0"))["event"], "dataset_held")
        self.assertInStep(self.go(*self.all, recorder("big", *(f"n{n}" for n in range(250)))), withdrawn=50)

    def test_a_community_that_leaves_with_much_counts_once(self):
        farm = [recorder(f"farm{n}", *(f"f{n}-{m}" for m in range(20)), account=OTHER) for n in range(9)]
        self.settle(*farm)
        self.go(*self.all, *farm)
        self.assertInStep(self.go(*self.all[:2]), rows=3)

    def test_what_the_index_could_not_give_stays(self):
        # A recording it could not give, and a recorder of which it could give nothing: one of its two recordings is deleted.
        self.assertInStep(self.go(recorder("ridge", "a"), self.all[1], torn=frozenset({(DID, "b"), (OTHER, "d")}), there={(DID, "ridge"), (DID, "river"), (OTHER, "farm")}), rows=4, withdrawn=1)
        self.assertEqual(set(self.rows()), {"a", "b", "c", "d"})

    def test_a_recording_that_is_at_another_recorder_now(self):
        self.assertInStep(self.go(recorder("ridge", "a"), recorder("river", "b", "c"), self.all[2]), rows=5, withdrawn=0)
        self.assertEqual(self.rows()["b"]["recorder"], "river")

    def test_a_recorder_that_moved(self):
        self.go(recorder("ridge", "a", "b", spot=(1.0, 33.0)), *self.all[1:])
        self.assertEqual(self.rows()["a"]["latitude"], 1.0)
        self.assertInStep(self.lines[-1], rows=5, withdrawn=0)


class AnotherMachine(Case):
    def setUp(self):
        super().setUp()
        self.ridge = recorder("ridge", "a", "b", "c")
        self.settle(self.ridge)
        self.state.settle({f"{DID} bafkc": Settled(why="shorter than half a minute"), f"{DID} bafkb": Settled((9, 9, 9, 9, 9), 384_000, True, (("Noise", 0.7, 0.0),))})
        self.go(self.ridge)
        self.contents = [one.content for one in self.ridge.recordings]
        self.was = self.state.of(self.contents)
        self.state = self.new_state("another")
        for file in (self.folder / "dataset").rglob("*.parquet"):
            file.unlink()

    def test_takes_back_everything_and_changes_nothing(self):
        there = hub.Hub(TOKEN)
        self.assertEqual(dataset.restore(self.state, there), {"restored": 3, "known": 0, "unread_files": 0})
        self.assertEqual(self.state.of(self.contents), self.was)
        self.assertEqual(dataset.restore(self.state, there), {"restored": 0, "known": 3, "unread_files": 0})
        self.assertInStep(self.go(self.ridge), sent=0, waiting=0)

    def test_a_new_machine_that_was_not_told_to_loses_nothing(self):
        self.state.settle({f"{DID} bafkb": Settled(why="could not be fetched: HTTP 404")})
        self.assertInStep(self.go(self.ridge), rows=3, withdrawn=0, sent=0)
        self.assertEqual(self.rows()["b"]["loudness"], [9, 9, 9, 9, 9])
        # And takes back what it saw there, so it does not listen again.
        self.assertEqual(self.state.of(self.contents)[self.contents[0]], self.was[self.contents[0]])

    def test_a_moved_recording_is_not_lost_by_a_machine_that_does_not_know_it(self):
        moved = recorder("ridge", "a", "c"), recorder("river", "b")
        self.go(*moved)
        self.assertInStep(self.go(*moved), rows=3)

    def test_which_species_were_kept_comes_back_too(self):
        self.state.db.execute("create table if not exists whole (content text, pipeline text, primary key (content, pipeline))")
        dataset.restore(self.state, hub.Hub(TOKEN))
        rows = self.rows().values()
        self.assertEqual(self.state.db.execute("select count(*) from whole").fetchone()[0], sum(row["every_species"] for row in rows))


class Trying(Case):
    def check(self):
        return dataset.check(hub.Hub(TOKEN))

    def test_a_try_leaves_nothing(self):
        self.settle(recorder("ridge", "a"))
        self.go(recorder("ridge", "a"))
        was = self.hub.data()
        self.assertEqual(self.check(), {"private": True, "for_this_dataset_only": True, "deleted_for_good": 2, "files": 1})
        self.assertEqual((self.hub.data(), len(self.hub.large)), (was, 1))

    def test_a_token_that_reaches_more_is_told(self):
        mine = self.hub.role["fineGrained"]["scoped"]
        for role in ({"role": "write"}, {"role": "fineGrained", "fineGrained": {"scoped": [*mine, {"entity": {"type": "user", "name": "gainforest"}, "permissions": ["repo.write"]}]}},
                     {"role": "fineGrained", "fineGrained": {"scoped": mine, "global": ["discussion.write"]}}):
            self.hub.role = role
            self.assertFalse(self.check()["for_this_dataset_only"])

    def test_a_hub_that_would_not_forget_is_told(self):
        with mock.patch.object(self.hub, "forget"):
            with self.assertRaisesRegex(hub.Failed, "still has old contents"):
                self.check()
        self.hub.in_git = True
        with self.assertRaisesRegex(hub.Failed, "cannot be deleted for good"):
            self.check()

    def test_the_command(self):
        for asked, event, code in (["check"], "dataset_checked", 0), (["restore"], "dataset_restored", 0):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(dataset.main(asked), code)
            self.assertEqual(json.loads(out.getvalue())["event"], event)
        self.hub.private = False
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(dataset.main(["check"]), 1)
        self.assertEqual((json.loads(out.getvalue())["event"], self.hub.writes()[-1:]), ("dataset_refused", ["forget"]))


class Ear(FakeEar):
    def __enter__(self):
        return self

    def __exit__(self, *error):
        return None


class WholeRun(Case):
    """Through `main`, as launchd starts it."""

    def main(self, *arguments: str) -> list[dict]:
        tables = getattr(self, "held", None) or FakeTables()
        self.held, tables.left_out, tables.pictured = tables, lambda: self.out, set
        uri = f"at://{DID}/app.gainforest.ac"

        def every(kind, fields):
            if kind == run.RECORDER:
                return [{"uri": f"{uri}.deployment/ridge", "name": "Ridge", "decimalLatitude": None, "decimalLongitude": None}], 0
            return [{"uri": f"{uri}.audio/{key}", "name": key, "accessUri": f"https://example.org/{key}", "createdAt": "2026-12-28T00:00:00Z", "deploymentRef": f"{uri}.deployment/ridge",
                     "metadata": {"recordedAt": "2026-12-27T03:00:00Z"}, "blob": {"file": {"ref": f"bafk{key}"}}} for key in ("a", "b")], 0

        import numpy as np
        with mock.patch("sys.argv", ["run", *arguments]), mock.patch.object(web, "ask", return_value=json.dumps({"rounds": [{"id": 26, "end": "2026-12-20T00:00:00Z"}]})), \
             mock.patch.object(look, "every", every), mock.patch.object(run, "Tables", lambda: tables), mock.patch.object(run.listen, "Ear", lambda workers: Ear()), \
             mock.patch.object(web, "recording", return_value=b""), mock.patch.object(sound, "read_wav", return_value=(np.zeros(4, "<i2"), 48_000)), \
             mock.patch.object(sound, "loudness", return_value=[1, 2, 3, 4, 5]), mock.patch.object(run, "add_photos"), contextlib.redirect_stdout(io.StringIO()) as out:
            self.code = run.main()
        return [json.loads(line) for line in out.getvalue().splitlines()]

    def test_soundclocks_are_published_whether_or_not_the_hub_is_there(self):
        self.addCleanup(setattr, status, "_folder", None)
        self.hub.faults["info"] = 503
        events = [line["event"] for line in self.main("--now")]
        self.assertEqual((events[-3:], self.code, len(self.held.up)), (["published", "dataset_failed", "done"], 0, 1))
        shown = status.status(self.folder)
        self.assertEqual((shown["done_today"], shown["run"]["how"], shown["dataset"]["in_step"], shown["dataset"]["problem"]), (True, "done", False, "reading the dataset: HTTP 503"))
        self.hub.faults.clear()
        self.assertEqual([line["event"] for line in self.main("--now")], ["listed", "dataset", "done"])
        self.assertEqual((len(self.rows()), status.status(self.folder)["dataset"]["in_step"]), (2, True))

    def test_one_community_alone_and_a_plan_send_nothing(self):
        self.main("--now", "--only", DID)
        self.main("--plan")
        self.assertEqual(self.hub.asked, [])
        self.assertFalse((self.folder / status.FILE).exists())


if __name__ == "__main__":
    unittest.main()
