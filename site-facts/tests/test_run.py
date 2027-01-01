import argparse
import contextlib
import datetime
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from botocore.exceptions import ClientError, EndpointConnectionError

from sitefacts import clips, look, run, web, work
from sitefacts.tables import Held, LeftOut, names_of

FOREST, OTHER = "did:plc:madeupforest", "did:plc:madeupother"
FIELD = json.dumps({"type": "Polygon", "coordinates": [[[10, 1], [10.01, 1], [10.01, 1.01], [10, 1]]]})
AWAY = FIELD.replace("[10, 1]", "[20, 1]").replace("[10.01", "[20.01")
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

    def named(self, account, site):
        return names_of(self.rows[account, site])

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
        self.breaks: Exception | None = None

    def of(self, layer, area):
        self.worked += 1
        if self.breaks is not None and round(area.bounds[0]) == 20:
            raise self.breaks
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

    def test_a_fact_that_is_had_at_last_is_published_though_another_is_still_missing(self):
        self.unread = {"rain", "tree-height"}
        self.go()
        names = lambda: {fact["name"] for fact in self.tables.rows[FOREST, "ridge"]["facts"]}
        first = names()
        self.unread = {"tree-height"}
        self.assertEqual(self.go()[0], 1)
        self.assertEqual(names() - first, {"rain"})
        # The other way round nothing new is had, and what is up stays.
        for self.unread in ({"tree-height"}, {"rain"}, {"rain", "tree-height"}):
            row = self.tables.rows[FOREST, "ridge"]
            code, lines = self.go()
            self.assertEqual((code, len(self.said(lines, "kept"))), (1, 2))
            self.assertIs(self.tables.rows[FOREST, "ridge"], row)
        self.unread = set()
        self.assertEqual(self.go()[0], 0)
        self.assertTrue(self.tables.rows[FOREST, "ridge"]["whole"])

    def test_a_process_that_falls_over_takes_nothing_down(self):
        self.go()
        row, self.records[0] = self.tables.rows[FOREST, "ridge"], record(FOREST, "ridge", AWAY)
        with mock.patch.object(run.apart.Looker, "why", side_effect=run.apart.Broken("the other process fell over")):
            self.assertEqual(self.go()[0], 1)
        self.assertIs(self.tables.rows[FOREST, "ridge"], row)
        self.assertEqual(self.go()[0], 0)

    def said(self, lines: list[dict], what: str) -> list[dict]:
        return [line for line in lines if line["what"] == what]

    def test_a_boundary_made_to_break_the_job_costs_no_other_site_anything(self):
        self.records = [record(FOREST, "deep", "[" * 10_000 + "]" * 10_000), record(FOREST, "text", "\ud800"), record(OTHER, "shore")]
        self.assertEqual(self.go()[0], 0)
        self.assertEqual(self.up(), {"shore"})

    def test_a_site_nothing_was_foreseen_of_is_told_of_and_the_others_go_on(self):
        self.records.insert(0, record(FOREST, "odd", AWAY))
        real = run.row_of
        with mock.patch.object(run, "row_of", lambda site, *rest: [][1] if site.key == "odd" else real(site, *rest)):
            code, lines = self.go()
        self.assertEqual((code, self.up()), (1, {"ridge", "shore"}))
        self.assertEqual([(line["site"], line["why"]) for line in self.said(lines, "waits")], [("odd", "IndexError")])
        self.assertEqual(self.go()[0], 0)
        self.assertEqual(self.up(), {"odd", "ridge", "shore"})

    def test_a_map_that_breaks_costs_the_site_its_facts_and_no_other_site(self):
        self.records.insert(0, record(FOREST, "odd", AWAY))
        self.breaks = MemoryError()
        code, lines = self.go()
        self.assertEqual((code, {line["why"] for line in self.said(lines, "unread")}), (1, {"MemoryError"}))
        self.assertEqual((self.tables.rows[FOREST, "odd"]["facts"], self.tables.rows[OTHER, "shore"]["whole"]), ([], True))

    def test_a_boundary_that_could_not_be_looked_at_is_asked_for_again_and_what_is_up_stays(self):
        self.go()
        row = self.tables.rows[FOREST, "ridge"]
        self.records[0] = record(FOREST, "ridge", AWAY)
        for error in (web.Gone("HTTP 404"), web.Failed("cut short"), ZeroDivisionError()):
            real = look.boundary_of
            with mock.patch.object(look, "boundary_of", lambda site: (_ for _ in ()).throw(error) if site.key == "ridge" else real(site)):
                code, lines = self.go()
                # Nothing is lost where the app does not show the site.
                self.shown = {OTHER: {"shore"}, FOREST: {"another"}}
            self.assertEqual((code, self.said(lines, "listed")[0]["missed"], len(self.said(lines, "not_looked_at"))), (1, 1, 1))
            self.assertIs(self.tables.rows[FOREST, "ridge"], row)
            self.shown = None
        self.assertEqual(self.go()[0], 0)
        self.assertNotEqual(self.tables.rows[FOREST, "ridge"]["boundary"], row["boundary"])

    def test_a_boundary_two_accounts_hold_is_had_from_the_one_that_still_has_it(self):
        self.records = [record(FOREST, "ridge"), record(OTHER, "copy")]
        self.records[1]["value"]["location"] = self.records[0]["value"]["location"]
        for without in (FOREST, OTHER):
            with self.subTest(without), tempfile.TemporaryDirectory() as fresh:
                self.folder, self.shown = Path(fresh), {FOREST: {"ridge"}, OTHER: {"copy"}}
                self.shown[without] = set()
                self.tables.rows.clear()
                for error, lines_of_it in ((look.Elsewhere("on no server of ours"), 0), (web.Gone("HTTP 404"), 1)):
                    (self.folder / "boundaries.json").unlink(missing_ok=True)
                    real = look.boundary_of
                    with mock.patch.object(look, "boundary_of", lambda site: (_ for _ in ()).throw(error) if site.account == without else real(site)):
                        code, lines = self.go()
                    self.assertEqual((code, len(self.tables.rows)), (0, 1))
                    self.assertLessEqual(len(self.said(lines, "not_looked_at")), lines_of_it)

    def test_a_missing_boundary_of_a_site_the_app_does_not_show_leaves_nothing_undone(self):
        self.shown = {OTHER: {"shore"}}
        real = look.boundary_of
        with mock.patch.object(look, "boundary_of", lambda site: (_ for _ in ()).throw(web.Gone("HTTP 404")) if site.key == "ridge" else real(site)):
            self.assertEqual(self.go()[0], 0)

    def test_notes_that_were_cut_or_are_no_notes_are_begun_anew(self):
        self.go()
        notes = self.folder / "boundaries.json"
        whole = json.loads(notes.read_text())
        for broken in (notes.read_text()[:20], "", "[]", '{"a": 1}', "[" * 100_000):
            notes.write_text(broken)
            code, lines = self.go()
            self.assertEqual((code, len(self.said(lines, "begun_anew")), self.up()), (0, 1, {"ridge", "shore"}))
            self.assertEqual(json.loads(notes.read_text()), whole)

    def test_a_run_stopped_while_it_writes_leaves_the_notes_as_they_were(self):
        self.go()
        notes = self.folder / "boundaries.json"
        before = notes.read_text()
        self.records.append(record(FOREST, "odd", AWAY))

        def half(path, text):
            path.write_bytes(text[:10].encode())
            raise KeyboardInterrupt

        with mock.patch.object(Path, "write_text", half), self.assertRaises(KeyboardInterrupt):
            self.go()
        self.assertEqual(notes.read_text(), before)

    def test_a_store_that_takes_nothing_stops_only_the_site_it_was_asked_for(self):
        self.records.insert(0, record(FOREST, "odd", AWAY))
        real, folder = self.store.put, clips.folder_of(FOREST, "odd", look.site_of(self.records[0]).boundary)

        def put(key, clip):
            if key.startswith(folder):
                raise web.Failed("the store: InternalError")
            return real(key, clip)

        with mock.patch.object(self.store, "put", put):
            code, lines = self.go()
        self.assertEqual((code, self.up(), self.said(lines, "waits")[0]["why"]), (1, {"ridge", "shore"}, "the store: InternalError"))
        self.assertEqual(self.go()[0], 0)

    def test_the_clips_of_a_hidden_site_go_at_the_next_run_when_the_store_did_not_answer(self):
        self.records = [record(FOREST, f"site{n}") for n in range(3)] + self.records
        self.go()
        hidden = set(self.tables.rows[FOREST, "site0"]["clips"]) | set(self.tables.rows[FOREST, "site1"]["clips"])
        self.shown = {FOREST: {"site2", "ridge"}, OTHER: {"shore"}}
        self.records[4] = record(OTHER, "shore", AWAY)
        with mock.patch.object(self.store, "delete", mock.Mock(side_effect=web.Failed("the store: SlowDown"))):
            code, lines = self.go()
        # Both rows are down and the site after them was worked out, though no clip could be deleted.
        self.assertEqual((code, self.up()), (1, {"site2", "ridge", "shore"}))
        self.assertEqual(len(self.said(lines, "taken_down")), 2)
        self.assertEqual(self.said(lines, "clips_left")[-1]["why"], "the store: SlowDown")
        self.assertTrue(hidden <= set(self.store.held()))
        self.assertEqual(self.go()[0], 0)
        self.assertEqual(set(self.store.held()), {key for row in self.tables.rows.values() for key in row["clips"]})

    def test_a_site_that_is_shown_again_keeps_its_clips_though_they_were_to_go(self):
        self.go()
        clips_of = set(self.tables.rows[FOREST, "ridge"]["clips"])
        self.shown = {OTHER: {"shore"}}
        with mock.patch.object(self.store, "delete", mock.Mock(side_effect=web.Failed("the store: SlowDown"))):
            self.go()
            self.shown = None
            self.go()
        self.assertEqual(self.go()[0], 0)
        self.assertEqual(set(self.tables.rows[FOREST, "ridge"]["clips"]), clips_of)
        self.assertTrue(clips_of <= set(self.store.held()))

    def test_a_row_that_cannot_be_taken_down_or_a_store_that_cannot_be_listed_stops_nothing(self):
        self.records = [record(FOREST, "site0"), *self.records]
        self.go()
        self.shown = {FOREST: set(), OTHER: {"shore"}}
        real = self.tables.take_down

        def take_down(account, site):
            if site == "ridge":
                raise web.Failed("HTTP 500")
            real(account, site)

        with mock.patch.object(self.tables, "take_down", take_down), mock.patch.object(self.store, "held", mock.Mock(side_effect=web.Failed("the store: SlowDown"))):
            code, lines = self.go()
        self.assertEqual((code, self.up()), (1, {"ridge", "shore"}))
        self.assertEqual({line["what"] for line in lines} & {"still_up", "not_swept", "done"}, {"still_up", "not_swept", "done"})
        self.assertEqual((self.go()[0], self.up()), (0, {"shore"}))

    def test_a_layer_says_the_box_it_is_in(self):
        self.go()
        west, south, east, north = self.tables.rows[FOREST, "ridge"]["layers"][0]["box"]
        self.assertTrue(9.9905 < west < 9.9915 and 0.9905 < south < 0.9915 and 10.0185 < east < 10.0195 and 1.0185 < north < 1.0195)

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


class Stored(unittest.TestCase):
    """The bucket, over a stand-in that answers as Amazon's library does when something is wrong."""

    def test_every_error_of_the_store_is_one_the_run_goes_on_from(self):
        settings = {"SITE_CLIPS_PUBLIC_URL": "https://clips.example", "SITE_CLIPS_BUCKET": "clips", "SITE_CLIPS_ENDPOINT": "https://r2.example", "SITE_CLIPS_KEY_ID": "made-up", "SITE_CLIPS_SECRET": "made-up"}
        with mock.patch.dict(os.environ, settings):
            bucket = clips.Bucket()
        errors = {"SlowDown": ClientError({"Error": {"Code": "SlowDown", "Message": "made-up"}}, "PutObject"), "EndpointConnectionError": EndpointConnectionError(endpoint_url="https://r2.example")}
        for name, error in errors.items():
            with mock.patch.object(bucket.store, "_make_api_call", side_effect=error):
                for asked in (lambda: bucket.put("a/b.tif", b"clip"), lambda: bucket.delete("a/b.tif"), bucket.held):
                    with self.assertRaises(web.Failed) as why:
                        asked()
                    self.assertEqual(str(why.exception), f"the store: {name}")


class Listed(unittest.TestCase):
    def test_an_answer_of_the_app_that_is_too_long_hides_no_account(self):
        for error, shown in ((web.TooLarge("too large"), None), (web.Failed("HTTP 500"), None), (web.Gone("HTTP 404"), set())):
            with mock.patch.object(web, "ask", side_effect=error):
                self.assertEqual(look.shown_of(FOREST), shown)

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
