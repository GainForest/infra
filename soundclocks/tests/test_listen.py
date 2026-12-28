import unittest
from unittest import mock

from soundclocks import listen, may_show

BIRD, OTHER = "Pycnonotus barbatus_Common Bulbul", "Turdus pelios_African Thrush"
NEAR, HORNBILL, PARROT = "Pellorneum rostratum_White-chested Babbler", "Ocyceros griseus_Malabar Grey Hornbill", "Psittacus erithacus_Grey Parrot"


def told(*recordings):
    """What is published of a recorder's recordings, each a dict of label and score."""
    rows = [{"recording": str(n), "named": None if one is None else [[*label.split("_", 1), score, 0.0] for label, score in one.items()]} for n, one in enumerate(recordings)]
    return [row["named"] for row in listen.told(rows)]


def published(label):
    """Whether a name that the model was sure of is published."""
    return told({label: 0.99}) != [[]]


class Gathered(unittest.TestCase):
    def test_has_each_species_once_at_the_second_it_was_surest_of(self):
        rows = [(0, 0.0, BIRD, 0.6), (0, 3.0, BIRD, 0.91234), (0, 6.0, BIRD, 0.7), (1, 0.0, OTHER, 0.5)]
        self.assertEqual(listen.gathered(rows, 3), [(False, ((BIRD, 0.912, 3.0),)), (False, ((OTHER, 0.5, 0.0),)), (False, ())])

    def test_tells_that_a_voice_may_be_in_a_recording_and_never_names_it(self):
        self.assertEqual(listen.gathered([(0, 0.0, listen.HUMAN, 0.02), (1, 0.0, listen.HUMAN, 0.005)], 2), [(True, ()), (False, ())])

    def test_keeps_what_may_not_be_shown_so_that_a_changed_list_needs_no_second_listening(self):
        self.assertEqual(listen.gathered([(0, 0.0, PARROT, 0.99)], 1), [(False, ((PARROT, 0.99, 0.0),))])


class Told(unittest.TestCase):
    def status(self, short):
        return {"status": short, "version": listen.LIST["version"], "read": listen.LIST["read"]}

    def test_a_species_at_risk_comes_with_its_category_and_the_red_list_that_says_so_and_a_common_one_with_neither(self):
        self.assertEqual(told({BIRD: 0.6, HORNBILL: 0.9, NEAR: 0.5}), [[["Pycnonotus barbatus", "Common Bulbul", 0.6, 0.0], ["Ocyceros griseus", "Malabar Grey Hornbill", 0.9, 0.0, self.status("VU")], ["Pellorneum rostratum", "White-chested Babbler", 0.5, 0.0, self.status("NT")]]])
        self.assertRegex(listen.LIST["version"], r"^\d{4}-\d+$")
        self.assertRegex(listen.LIST["read"], r"^\d{4}-\d{2}-\d{2}$")

    def test_a_threatened_species_needs_one_guess_of_0_8_at_the_recorder_and_then_all_its_guesses_are_there(self):
        self.assertEqual(told({HORNBILL: 0.79}, {HORNBILL: 0.6}), [[], []])
        self.assertEqual([len(one) for one in told({HORNBILL: 0.8}, {HORNBILL: 0.5}, {})], [1, 1, 0])

    def test_says_again_what_was_published_before_with_the_category_of_now(self):
        old = {"status": "EN", "version": "2020-1", "read": "2020-01-01"}
        self.assertEqual(listen.told([{"named": [["Ocyceros griseus", "Malabar Grey Hornbill", 0.9, 0.0, old]]}]), [{"named": [["Ocyceros griseus", "Malabar Grey Hornbill", 0.9, 0.0, self.status("VU")]]}])

    def test_names_nothing_where_nobody_said_where_the_recorder_stands(self):
        self.assertEqual(told(None), [None])


class Listening(unittest.TestCase):
    def test_asks_for_every_name_so_that_no_trace_of_a_voice_is_cut_off(self):
        model = mock.MagicMock()
        with mock.patch.dict("sys.modules", birdnet=mock.MagicMock(load=lambda kind, *_: model)):
            listen.Ear(1)
        asked = model.predict_session.call_args.kwargs
        self.assertEqual((asked["top_k"], asked["custom_confidence_thresholds"]), (None, {listen.HUMAN: listen.VOICE}))


#: Least Concern, all of them, and wanted by trappers.
SOUGHT = {
    "Copsychus malabaricus": "White-rumped Shama", "Gracula religiosa": "Common Hill Myna", "Copsychus saularis": "Oriental Magpie-Robin", "Ara macao": "Scarlet Macaw",
    "Ara ararauna": "Blue-and-yellow Macaw", "Ara chloropterus": "Red-and-green Macaw", "Amazona farinosa": "Mealy Amazon", "Loriculus galgulus": "Blue-crowned Hanging Parrot",
    "Sporophila angolensis": "Chestnut-bellied Seed Finch",
}


class MayShow(unittest.TestCase):
    def test_leaves_no_trace_of_a_common_species_that_trappers_want(self):
        for latin, name in SOUGHT.items():
            self.assertEqual(told({f"{latin}_{name}": 0.99, BIRD: 0.9}), told({BIRD: 0.9}), name)

    def test_shows_the_owls_eagles_and_bulbuls_that_nobody_is_after(self):
        for label in ("Strix woodfordii_African Wood Owl", "Icthyophaga vocifer_African Fish Eagle", BIRD):
            self.assertTrue(published(label), label)

    def test_shows_no_name_that_is_on_a_list_of_what_is_sought(self):
        on_a_list = {may_show.binomial(name) for path in may_show.LISTS.glob("*.txt") for line in path.read_text(encoding="utf-8").splitlines() if not line.startswith("#")
                     for name in [line.split("\t")[0], *"".join(line.split("\t")[2:]).split("; ")]}
        self.assertGreater(len(on_a_list), 1500)
        self.assertEqual({name for name in listen.SHOWN if may_show.binomial(name) in on_a_list}, set())

    def test_shows_a_species_at_risk_that_nobody_is_after(self):
        for latin, status in {"Pellorneum rostratum": "NT", "Ocyceros griseus": "VU", "Zosterornis nigrorum": "EN"}.items():
            self.assertEqual(listen.LIST["at_risk"].get(latin), status, latin)

    def test_leaves_no_trace_of_one_that_poachers_want_whatever_its_category_or_of_what_is_no_species(self):
        sought = ["Psittacus erithacus", "Buceros bicornis", "Pongo abelii", "Hylobates lar", "Ailurus fulgens", "Harpia harpyja", "Pycnonotus zeylanicus"]
        for latin in [*sought, "Homo sapiens", "Siren", "No such", ""]:
            self.assertFalse(published(f"{latin}_Any name"), latin)


if __name__ == "__main__":
    unittest.main()
