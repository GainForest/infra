import argparse
import contextlib
import datetime
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sitefacts import clips, look, run, web, work
from sitefacts.tables import Held, LeftOut

FOREST, OTHER = "did:plc:madeupforest", "did:plc:madeupother"
FIELD = json.dumps({"type": "Polygon", "coordinates": [[[10, 1], [10.01, 1], [10.01, 1.01], [10, 1]]]})
POINT = json.dumps({"type": "Point", "coordinates": [10, 1]})


def record(account: str, key: str, boundary: str = FIELD) -> dict:
    return {"uri": f"at://{account}/{look.KIND}/{key}", "value": {"locationType": "geojson", "location": {"string": boundary}}}


class FakeTables:
    """The database's rules as spec/SiteFacts.tla has them."""

    def __init__(self):
        self.rows, self.out = {}, set()

    def left_out(self):
        return set(self.out)

    def held(self):
        return {at: Held(row["boundary"], row["pipeline"], row["whole"], tuple(row["clips"])) for at, row in self.rows.items()}

    def publish(self, account, site, row):
        if account in self.out:
            raise LeftOut
        self.rows[account, site] = row

    def take_down(self, account, site):
        self.rows.pop((account, site), None)


class Runs(unittest.TestCase):
    """Whole runs, over a made-up index, app, map and database."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.tables, self.store = FakeTables(), clips.Folder(str(self.folder / "clips"), "https://clips.example")
        self.records, self.shown, self.unread = [record(FOREST, "ridge"), record(OTHER, "shore")], None, set()
        self.worked = 0

    def of(self, layer, area):
        self.worked += 1
        if layer.name in self.unread:
            raise web.Failed("HTTP 503")
        drawn = layer.classes is not None
        return work.Made({"name": layer.name, "value": 1, "around": False}, [] if drawn else None, b"clip" if drawn else None)

    def shows(self, accounts):
        there = {}
        for one in self.records:
            site = look.site_of(one)
            there.setdefault(site.account, set()).add(site.key)
        return {account: (self.shown or there).get(account, set()) for account in accounts}

    def go(self, only=None, plan=False, anyway=False) -> tuple[int, list[dict]]:
        said = io.StringIO()
        with (
            mock.patch.object(look, "records", lambda: self.records), mock.patch.object(look, "shown", self.shows), mock.patch.object(work, "of", self.of),
            mock.patch.object(run, "Tables", lambda: self.tables), mock.patch.object(clips, "store", lambda: self.store), contextlib.redirect_stdout(said),
        ):
            code = run.go(argparse.Namespace(only=only, plan=plan, anyway=anyway), self.folder)
        return code, [json.loads(line) for line in said.getvalue().splitlines()]

    def up(self) -> set[str]:
        return {site for _, site in self.tables.rows}

    def test_every_site_is_worked_out_once(self):
        self.assertEqual(self.go()[0], 0)
        self.assertEqual(self.up(), {"ridge", "shore"})
        named = {key for row in self.tables.rows.values() for key in row["clips"]}
        self.assertEqual(set(self.store.held()), named)
        self.assertEqual({layer["clip"] for layer in self.tables.rows[FOREST, "ridge"]["layers"]}, {f"https://clips.example/{key}" for key in self.tables.rows[FOREST, "ridge"]["clips"]})
        before = self.worked
        self.go()
        self.assertEqual(self.worked, before)

    def test_a_plan_publishes_nothing(self):
        self.go(plan=True)
        self.assertEqual((self.up(), self.worked), (set(), 0))

    def test_a_new_boundary_is_worked_out_again_and_the_old_clips_go(self):
        self.go()
        old = set(self.tables.rows[FOREST, "ridge"]["clips"])
        self.records[0] = record(FOREST, "ridge", FIELD.replace("1.01", "1.02"))
        self.go()
        new = set(self.tables.rows[FOREST, "ridge"]["clips"])
        self.assertFalse(old & new)
        self.assertFalse(old & set(self.store.held()))
        self.assertTrue(new <= set(self.store.held()))

    def test_a_site_that_is_deleted_hidden_or_a_point_now_has_nothing_up(self):
        for change in (lambda: self.records.pop(0), lambda: setattr(self, "shown", {OTHER: {"shore"}}), lambda: self.records.__setitem__(0, record(FOREST, "ridge", POINT))):
            self.setUp()
            self.go()
            change()
            self.go()
            self.assertEqual(self.up(), {"shore"})
            self.assertEqual(set(self.store.held()), set(self.tables.rows[OTHER, "shore"]["clips"]))

    def test_an_app_that_does_not_say_takes_nothing_down(self):
        self.go()
        with mock.patch.object(self, "shows", lambda accounts: dict.fromkeys(accounts)):
            self.assertEqual(self.go()[0], 1)
        self.assertEqual(self.up(), {"ridge", "shore"})

    def test_most_of_it_gone_at_once_is_taken_for_a_fault(self):
        self.records = [record(FOREST, f"site{n}") for n in range(20)]
        self.go()
        self.records = self.records[:5]
        code, said = self.go()
        self.assertEqual((code, len(self.up())), (1, 20))
        self.assertIn("not_taken_down", {line["what"] for line in said})
        self.go(anyway=True)
        self.assertEqual(len(self.up()), 5)

    def test_one_account_alone_leaves_the_others_as_they_are(self):
        self.go()
        self.records = [record(FOREST, "ridge")]
        self.go(only=FOREST)
        self.assertEqual(self.up(), {"ridge", "shore"})

    def test_a_map_that_could_not_be_read_is_tried_again_and_takes_the_place_of_nothing_whole(self):
        self.unread = {"rain"}
        self.assertEqual(self.go()[0], 1)
        row = self.tables.rows[FOREST, "ridge"]
        self.assertEqual((row["whole"], "rain" in {fact["name"] for fact in row["facts"]}), (False, False))
        self.go()
        self.assertIs(self.tables.rows[FOREST, "ridge"], row)
        self.unread = set()
        self.assertEqual(self.go()[0], 0)
        self.assertTrue(self.tables.rows[FOREST, "ridge"]["whole"])

    def test_a_community_left_out_has_nothing_made_and_its_clips_are_swept(self):
        self.go()
        clip = self.tables.rows[FOREST, "ridge"]["clips"][0]
        self.tables.out.add(FOREST)
        del self.tables.rows[FOREST, "ridge"]
        self.go()
        self.assertEqual(self.up(), {"shore"})
        # One that no row names may be of a run still going, for a day.
        self.assertIn(clip, self.store.held())
        with mock.patch.object(run, "ORPHAN", datetime.timedelta(0)):
            self.go()
        self.assertNotIn(clip, self.store.held())


class Listed(unittest.TestCase):
    def test_a_boundary_is_named_as_the_app_names_it(self):
        self.assertEqual(look.site_of(record(FOREST, "a")).boundary[:5], "text:")
        file = {"uri": f"at://{FOREST}/{look.KIND}/b", "value": {"location": {"blob": {"ref": {"$link": "bafyone"}}}}}
        self.assertEqual(look.site_of(file), look.Site(FOREST, "b", "bafyone"))
        # gainforest-app, src/data/sites.test.ts, holds the same text and the same hash.
        same = '{"type":"Polygon","coordinates":[[[1,1],[2,1],[2,2],[1,1]]]}'
        self.assertEqual(look.site_of(record(FOREST, "c", same)).boundary, "text:cbb12b2efd8c672061f4ac4fc1db3911610a261479a8cbe862cc1ea94e27cf10")

    def test_what_has_no_boundary_is_passed_over(self):
        for value in ({}, {"location": {"uri": "https://example.org"}}, {"locationType": "coordinate-decimal", "location": {"string": "1,2"}}, "nothing"):
            self.assertIsNone(look.site_of({"uri": f"at://{FOREST}/{look.KIND}/a", "value": value}))

    def test_an_index_that_gives_fewer_than_it_has_stops_the_run(self):
        page = {"totalCount": 2, "pageInfo": {"hasNextPage": False}, "edges": [{"node": record(FOREST, "a")}]}
        with mock.patch.object(look, "page_of", lambda question: page), self.assertRaises(web.Failed):
            look.records()

    def test_no_file_is_asked_of_a_server_that_is_not_ours(self):
        directory = lambda url, *rest, **more: json.dumps({"service": [{"id": "#atproto_pds", "serviceEndpoint": "https://certified.one.example.org"}]}).encode()
        with mock.patch.object(web, "ask", directory), self.assertRaises(web.Gone):
            look.server_of(FOREST)
