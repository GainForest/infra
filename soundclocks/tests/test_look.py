import datetime
import json
import unittest
from unittest import mock

from soundclocks import look, web

DID, OTHER = "did:plc:madeupforest", "did:plc:madeupother"
STORE = "https://www.gainforest.app/api/audiomoth/recordings?key="


def recorder(key="ridge", did=DID, spot=("0.3", "32.5")):
    return {"uri": f"at://{did}/app.gainforest.ac.deployment/{key}", "name": " Ridge ", "decimalLatitude": spot[0], "decimalLongitude": spot[1]}


def record(key, content="c1", url="a.wav", created="2026-12-20T00:00:00Z", at="2026-12-19T23:59:30Z", of=DID, by=DID):
    return {"uri": f"at://{by}/app.gainforest.ac.audio/{key}", "name": "a.WAV", "accessUri": url and STORE + url, "createdAt": created,
            "deploymentRef": f"at://{of}/app.gainforest.ac.deployment/ridge", "metadata": at and {"recordedAt": at}, "blob": content and {"file": {"ref": content}}}


class Recorders(unittest.TestCase):
    def keys(self, *records):
        return [one.key for found in look.recorders([recorder()], list(records)) for one in found.recordings]

    def test_have_their_recordings_by_the_day_and_minute_in_utc(self):
        [found] = look.recorders([recorder()], [record("one", at="2026-12-20T02:59:30+03:00")])
        self.assertEqual((found.account, found.key, found.title, found.spot), (DID, "ridge", "Ridge", (0.3, 32.5)))
        self.assertEqual([(one.day, one.minute, one.file) for one in found.recordings], [("2026-12-19", 1439, "a.WAV")])

    def test_have_each_file_once(self):
        self.assertEqual(self.keys(record("one"), record("two", url="b.wav", created="2026-12-21T00:00:00Z")), ["one"])

    def test_leave_out_a_recording_whose_file_a_later_upload_replaced(self):
        self.assertEqual(self.keys(record("old", content="c1"), record("new", content="c2", created="2026-12-21T00:00:00Z")), ["new"])

    def test_keep_a_recording_whose_address_somebody_else_wrote_in_a_record_of_theirs(self):
        self.assertEqual(self.keys(record("one"), record("theirs", content=None, created="2026-12-22T00:00:00Z", by=OTHER, of=OTHER)), ["one"])

    def test_share_no_result_with_a_recording_somebody_else_gave_the_same_content_id(self):
        found = look.recorders([recorder(), recorder(did=OTHER)], [record("one"), record("theirs", url="none.wav", by=OTHER, of=OTHER)])
        self.assertEqual(len({one.content for each in found for one in each.recordings}), 2)

    def test_leave_out_a_record_that_cannot_be_used(self):
        self.assertEqual(self.keys(record("a", url=None), record("b", content=None), record("c", at=None), record("d", at="soon"), record("e", by=OTHER)), [])

    def test_have_no_place_where_nobody_said_one(self):
        for spot in ((None, None), ("0", "0"), ("x", "1"), ("91", "0")):
            self.assertIsNone(look.recorders([recorder(spot=spot)], [record("one")])[0].spot, spot)


class Rounds(unittest.TestCase):
    def test_close_two_days_after_their_end(self):
        calendar = {"rounds": [{"id": 25, "end": "2026-12-20T23:59:59.999Z"}, {"id": 26, "end": "2026-12-27T23:59:59.999Z"}]}
        at = lambda text: look.closed_round(calendar, look.moment(text))
        self.assertEqual([at("2026-12-29T23:59:00Z"), at("2026-12-30T00:00:01Z"), at("2026-12-01T00:00:00Z")], [25, 26, None])
        self.assertIsNotNone(at(datetime.datetime.now(datetime.timezone.utc).isoformat()))


class Index(unittest.TestCase):
    def answers(self, total, *uris):
        page = {"pageInfo": {"hasNextPage": False, "endCursor": None}, "edges": [{"node": uri and {"uri": uri}} for uri in uris]}
        return [json.dumps({"data": {"x": one}}).encode() for one in ({"totalCount": total}, page)]

    def every(self, answers):
        with mock.patch.object(web, "ask", side_effect=answers), mock.patch.object(look, "PAUSE", 0):
            return look.every("x", "uri")

    def test_that_gives_fewer_records_than_it_has_is_not_believed(self):
        self.assertEqual(len(self.every(self.answers(2, "a", "b"))[0]), 2)
        with self.assertRaises(web.Failed):
            self.every(self.answers(3, "a", "b"))

    def test_that_cannot_give_one_record_stops_nothing_and_says_so(self):
        self.assertEqual(self.every(self.answers(3, "a", None, "b")), ([{"uri": "a"}, {"uri": "b"}], 1))
        with self.assertRaises(web.Failed):
            self.every(self.answers(4, "a", None, "b"))

    def test_that_cannot_give_a_recorder_is_asked_for_the_names_alone(self):
        with mock.patch.object(look, "every", return_value=([{"uri": "a"}, {"uri": "b"}], 0)) as every:
            self.assertEqual(look.standing([{"uri": "a"}], 0, "x"), {"a"})
            every.assert_not_called()
            self.assertEqual(look.standing([{"uri": "a"}], 1, "x"), {"a", "b"})
            every.assert_called_once_with("x", "uri")

    def test_whose_one_record_lacks_a_field_still_gives_the_page(self):
        count, page = self.answers(2, "a", "b")
        said = {**json.loads(page), "errors": [{"message": "Cannot return null for non-nullable field", "path": ["x", "edges", 1, "node", "blob", "file"]}]}
        self.assertEqual(len(self.every([count, json.dumps(said).encode()])[0]), 2)
        self.assertEqual(look.recorders([recorder()], [record("one", content=None)]), [])

    def test_that_is_busy_is_asked_again_a_few_times(self):
        busy = [web.Failed("HTTP 400"), b'{"data":null,"errors":[{"message":"context deadline exceeded"}]}']
        self.assertEqual(len(self.every(busy + self.answers(1, "a"))[0]), 1)
        with self.assertRaises(web.Failed):
            self.every(busy * 3 + self.answers(1, "a"))


class Fetching(unittest.TestCase):
    def test_asks_the_app_s_own_store_and_no_other_address(self):
        with mock.patch.object(web, "ask", return_value=b"wav") as ask:
            self.assertEqual(web.recording(STORE + "a.wav"), b"wav")
            for url in ("http://www.gainforest.app/api/audiomoth/recordings?key=a", "https://127.0.0.1/api/audiomoth/recordings", "https://www.gainforest.app@evil.example/api/audiomoth/recordings", "https://www.gainforest.app/api/other", "file:///etc/passwd"):
                with self.assertRaises(web.Gone):
                    web.recording(url)
        ask.assert_called_once()


if __name__ == "__main__":
    unittest.main()
