import unittest
from unittest import mock

from soundclocks import listen, may_show

BIRD, OTHER, AT_RISK = "Pycnonotus barbatus_Common Bulbul", "Turdus pelios_African Thrush", "Psittacus erithacus_Grey Parrot"


class Gathered(unittest.TestCase):
    def test_has_each_species_once_at_the_second_it_was_surest_of(self):
        rows = [(0, 0.0, BIRD, 0.6), (0, 3.0, BIRD, 0.91234), (0, 6.0, BIRD, 0.7), (1, 0.0, OTHER, 0.5)]
        self.assertEqual(listen.gathered(rows, 3), [(False, ((BIRD, 0.912, 3.0),)), (False, ((OTHER, 0.5, 0.0),)), (False, ())])

    def test_tells_that_a_voice_may_be_in_a_recording_and_never_names_it(self):
        self.assertEqual(listen.gathered([(0, 0.0, listen.HUMAN, 0.02), (1, 0.0, listen.HUMAN, 0.005)], 2), [(True, ()), (False, ())])

    def test_leaves_no_trace_of_a_species_at_risk(self):
        self.assertEqual(listen.gathered([(0, 0.0, AT_RISK, 0.99)], 1), listen.gathered([], 1))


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
            self.assertFalse(listen.may_show(f"{latin}_{name}"), name)
            self.assertEqual(listen.gathered([(0, 0.0, f"{latin}_{name}", 0.99), (0, 3.0, BIRD, 0.9)], 1), listen.gathered([(0, 3.0, BIRD, 0.9)], 1), name)

    def test_shows_the_owls_eagles_and_bulbuls_that_nobody_is_after(self):
        for label in ("Strix woodfordii_African Wood Owl", "Icthyophaga vocifer_African Fish Eagle", BIRD):
            self.assertTrue(listen.may_show(label), label)

    def test_shows_no_name_that_is_on_a_list_of_what_is_sought(self):
        on_a_list = {may_show.binomial(name) for path in may_show.LISTS.glob("*.txt") for line in path.read_text(encoding="utf-8").splitlines() if not line.startswith("#")
                     for name in [line.split("\t")[0], *"".join(line.split("\t")[2:]).split("; ")]}
        self.assertGreater(len(on_a_list), 1500)
        self.assertEqual({name for name in listen.SHOWN if may_show.binomial(name) in on_a_list}, set())

    def test_shows_what_is_of_least_concern_and_nothing_else(self):
        self.assertTrue(listen.may_show(BIRD))
        at_risk = ["Psittacus erithacus", "Ceratogymna atrata", "Balearica regulorum", "Buceros rhinoceros", "Buceros bicornis", "Pongo abelii", "Hylobates lar",
                   "Ailurus fulgens", "Harpia harpyja", "Pycnonotus zeylanicus", "Penelopides panini", "Bucorvus leadbeateri", "Loxodonta africana"]
        for latin in [*at_risk, "Homo sapiens", "Siren", "No such", ""]:
            self.assertFalse(listen.may_show(f"{latin}_Any name"), latin)


if __name__ == "__main__":
    unittest.main()
