import unittest
from unittest import mock

from soundclocks import listen, red_list

BIRD, OTHER = "Pycnonotus barbatus_Common Bulbul", "Turdus pelios_African Thrush"
NEAR, HORNBILL, PARROT = "Pellorneum rostratum_White-chested Babbler", "Bucorvus leadbeateri_Southern Ground-Hornbill", "Nestor notabilis_Kea"


def told(*recordings):
    """What is published of a recorder's recordings, each a dict of label and score."""
    rows = [{"recording": str(n), "named": None if one is None else [[*label.split("_", 1), score, 0.0] for label, score in one.items()]} for n, one in enumerate(recordings)]
    return [row["named"] for row in listen.told(rows)]


def published(label):
    """The status a name that the model was sure of is published with, "LC" where nothing is said, or None where it is not published."""
    [names] = told({label: 0.99})
    return (names[0][4]["status"] if len(names[0]) > 4 else "LC") if names else None


class Gathered(unittest.TestCase):
    def test_has_each_species_once_at_the_second_it_was_surest_of(self):
        rows = [(0, 0.0, BIRD, 0.6), (0, 3.0, BIRD, 0.91234), (0, 6.0, BIRD, 0.7), (1, 0.0, OTHER, 0.5)]
        self.assertEqual(listen.gathered(rows, 3), [(False, ((BIRD, 0.912, 3.0),)), (False, ((OTHER, 0.5, 0.0),)), (False, ())])

    def test_tells_that_a_voice_may_be_in_a_recording_and_never_names_it(self):
        self.assertEqual(listen.gathered([(0, 0.0, listen.HUMAN, 0.02), (1, 0.0, listen.HUMAN, 0.005)], 2), [(True, ()), (False, ())])

    def test_keeps_every_name_so_that_a_changed_list_needs_no_second_listening(self):
        self.assertEqual(listen.gathered([(0, 0.0, PARROT, 0.99)], 1), [(False, ((PARROT, 0.99, 0.0),))])


class Told(unittest.TestCase):
    def status(self, short):
        return {"status": short, "version": listen.LIST["version"], "read": listen.LIST["read"]}

    def test_a_species_at_risk_comes_with_its_category_and_the_red_list_that_says_so_and_a_common_one_with_neither(self):
        self.assertEqual(told({BIRD: 0.6, HORNBILL: 0.9, NEAR: 0.5}), [[["Pycnonotus barbatus", "Common Bulbul", 0.6, 0.0], ["Bucorvus leadbeateri", "Southern Ground-Hornbill", 0.9, 0.0, self.status("VU")], ["Pellorneum rostratum", "White-chested Babbler", 0.5, 0.0, self.status("NT")]]])
        self.assertRegex(listen.LIST["version"], r"^\d{4}-\d+$")
        self.assertRegex(listen.LIST["read"], r"^\d{4}-\d{2}-\d{2}$")

    def test_every_species_is_there_from_0_5_with_its_score_whatever_its_status(self):
        for label, status in ((HORNBILL, "VU"), (PARROT, "EN"), ("Pycnonotus zeylanicus_Straw-headed Bulbul", "CR"), (NEAR, "NT"), ("Orcinus orca_Orca", "DD"), ("Troglodytes musculus_Southern House Wren", "unclear"), ("Cicadatra atra_Black Sorrow Cicada", "none")):
            self.assertEqual(told({label: listen.CUTOFF}), [[[*label.split("_"), listen.CUTOFF, 0.0, self.status(status)]]], label)

    def test_says_again_what_was_published_before_with_the_category_of_now(self):
        old = {"status": "EN", "version": "2020-1", "read": "2020-01-01"}
        self.assertEqual(listen.told([{"named": [["Bucorvus leadbeateri", "Southern Ground-Hornbill", 0.9, 0.0, old]]}]), [{"named": [["Bucorvus leadbeateri", "Southern Ground-Hornbill", 0.9, 0.0, self.status("VU")]]}])

    def test_names_nothing_where_nobody_said_where_the_recorder_stands(self):
        self.assertEqual(told(None), [None])


class Listening(unittest.TestCase):
    def test_asks_for_every_name_so_that_no_trace_of_a_voice_is_cut_off(self):
        model = mock.MagicMock()
        with mock.patch.dict("sys.modules", birdnet=mock.MagicMock(load=lambda kind, *_: model)):
            listen.Ear(1)
        asked = model.predict_session.call_args.kwargs
        self.assertEqual((asked["top_k"], asked["custom_confidence_thresholds"]), (None, {listen.HUMAN: listen.VOICE}))


class Shown(unittest.TestCase):
    def test_is_every_species_with_its_status_whatever_that_is_and_whoever_is_after_it(self):
        expected = {
            BIRD: "LC", "Strix woodfordii_African Wood Owl": "LC", "Ara macao_Scarlet Macaw": "LC", "Copsychus malabaricus_White-rumped Shama": "LC",
            NEAR: "NT", HORNBILL: "VU", PARROT: "EN", "Pycnonotus zeylanicus_Straw-headed Bulbul": "CR", "Orcinus orca_Orca": "DD", "Troglodytes musculus_Southern House Wren": "unclear", "Cicadatra atra_Black Sorrow Cicada": "none",
        }
        self.assertEqual({label: published(label) for label in expected}, expected)

    def test_is_nothing_that_is_no_wildlife_species(self):
        for label in ("Homo sapiens_Human", "Siren_Siren", "Gun_Gun", "Chainsaw_Chainsaw", "No such_Any name", "_"):
            self.assertIsNone(published(label), label)

    def test_is_red_junglefowl_only_where_it_is_wild_and_not_a_farm_chicken(self):
        places = {
            "Asia/Kolkata": (28.6, 77.2), "Asia/Bangkok": (21.0, 105.8), "Asia/Jakarta": (-7.0, 110.0), "Asia/Manila": (9.8, 118.7), "Asia/Shanghai": (22.0, 100.8),
            "Africa/Kampala": (0.3, 32.5), "America/Manaus": (-3.1, -60.0), "Asia/Colombo": (7.0, 80.7), "Asia/Jayapura": (-2.5, 140.7), "Asia/Kuching": (1.5, 110.3), "Europe/Zurich": (47.4, 8.5),
        }
        self.assertEqual([zone for zone, spot in places.items() if not listen.farmed(zone, spot)], list(places)[:5])
        # The north of China has the same time zone as the south. Where nobody said where the recorder stands, it is not named either.
        self.assertEqual((listen.farmed("Asia/Shanghai", (39.9, 116.4)), listen.farmed(None, None)), ({"Gallus gallus"}, {"Gallus gallus"}))
        rows = [{"named": [["Pycnonotus barbatus", "Common Bulbul", 0.9, 0.0], ["Gallus gallus", "Red Junglefowl", 0.9, 0.0]]}]
        self.assertEqual([len(listen.told(rows, farmed=farmed)[0]["named"]) for farmed in ({"Gallus gallus"}, frozenset())], [1, 2])

    def test_is_all_but_what_is_held_back(self):
        rows = [{"named": [["Pycnonotus barbatus", "Common Bulbul", 0.9, 0.0], ["Turdus pelios", "African Thrush", 0.9, 0.0]]}]
        self.assertEqual(listen.told(rows, lambda latin: latin == "Turdus pelios"), [{"named": [["Pycnonotus barbatus", "Common Bulbul", 0.9, 0.0]]}])

    def test_the_list_knows_which_species_are_sought(self):
        on_a_list = {red_list.binomial(line) for path in red_list.LISTS.glob("*.txt") for line in path.read_text(encoding="utf-8").splitlines() if not line.startswith("#")}
        sought = set(listen.LIST["sought"])
        self.assertEqual({name for name in listen.SPECIES if red_list.binomial(name) in on_a_list} - sought, set())
        self.assertLessEqual({"Nestor notabilis", "Copsychus malabaricus"}, sought)
        self.assertLessEqual(sought, set(listen.SPECIES))


if __name__ == "__main__":
    unittest.main()
