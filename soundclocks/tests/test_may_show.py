import json
import pathlib
import tempfile
import unittest
from unittest import mock

from soundclocks import lists, may_show

#: number, name, order, whose synonym it is, category, English name
RED_LIST = [
    ("1", "Kittacincla malabarica", "PASSERIFORMES", "", "Least Concern", "White-rumped Shama"),
    ("2", "Ara macao", "PSITTACIFORMES", "", "Least Concern", "Scarlet Macaw"),
    ("3", "Haliaeetus vocifer", "ACCIPITRIFORMES", "", "Least Concern", "African Fish-eagle"),
    ("4", "Icthyophaga vocifer", "ACCIPITRIFORMES", "3", "", ""),
    ("5", "Psittacus erithacus", "PSITTACIFORMES", "", "Endangered", "Grey Parrot"),
    ("6", "Canis lupus", "CARNIVORA", "", "Least Concern", "Grey Wolf"),
    ("7", "Siren lacertina", "CAUDATA", "", "Least Concern", "Siren"),
]


class Judged(unittest.TestCase):
    def setUp(self):
        made = tempfile.TemporaryDirectory()
        self.addCleanup(made.cleanup)
        folder = pathlib.Path(made.name)
        taxa = [[number, name, "ANIMALIA", "CHORDATA", "", order, "", *name.split(), "", "species", "", "", whose] for number, name, order, whose, _, _ in RED_LIST]
        (folder / "taxon.txt").write_text("".join("\t".join(row) + "\n" for row in taxa))
        (folder / "distribution.txt").write_text("".join(f"{number}\t\tGlobal\t\t\t{category}\n" for number, _, _, _, category, _ in RED_LIST if category))
        (folder / "vernacularname.txt").write_text("".join(f"{number}\teng\t{name}\n" for number, _, _, _, _, name in RED_LIST if name))
        (folder / "lists").mkdir()
        (folder / "lists" / "sold.txt").write_text("# Where it is from.\nKittacincla malabarica\tWhite-rumped Shama\tCopsychus malabaricus\nCanis lupus\n")
        self.known = may_show.red_list(folder)
        self.sought = may_show.Sought(folder / "lists", *self.known[:2])

    def test_leaves_out_what_is_at_risk_a_parrot_on_a_list_or_unknown(self):
        expected = {
            "Haliaeetus vocifer_African Fish Eagle": "may be shown",
            "Icthyophaga vocifer_African Fish Eagle": "may be shown",
            "Psittacus erithacus_Grey Parrot": "Endangered",
            "Ara macao_Scarlet Macaw": "a parrot",
            "Kittacincla malabarica_White-rumped Shama": "on sold",
            "Canis lupus_Gray Wolf": "on sold",
            "Siren_Siren": "no species",
            "Nemo nusquam_Nobody's Bird": "not on the Red List",
        }
        self.assertEqual({label: may_show.judged(label, *self.known, self.sought) for label in expected}, expected)

    def test_knows_a_species_on_a_list_by_any_of_its_names(self):
        for label in ("Copsychus malabaricus_White-rumped Shama", "Copsychus malabaricus_Another Name", "Novus nominatus_White-rumped shama"):
            self.assertNotEqual(may_show.judged(label, *self.known, self.sought), "may be shown", label)
        self.assertEqual(self.sought.lists("Novus nominatus", "Another Name", {"1"}), ["sold"])


class MuchTraded(unittest.TestCase):
    def row(self, home="ID", threat="", at_home="", abroad="", source="wild caught", seized=""):
        return {"SiTDB_trade_as_threat": threat, "SiTDB_int_dom_perc_trade_vol_2015_20": at_home, "SiTDB_int_perc_trade_vol_2015_21": abroad,
                "SiTDB_primary_source": source, "distr_country": home, "TRAFFIC_recorded": seized}

    def test_is_high_trade_or_harm_anywhere_and_moderate_trade_or_a_seizure_where_trapping_is_worst(self):
        for row in (self.row("UG", threat="plausible"), self.row("UG", at_home="high"), self.row("UG", abroad="extreme"), self.row("KE,BR", at_home="moderate"), self.row(at_home="low", seized="yes")):
            self.assertTrue(lists.much_traded(row), row)
        for row in (self.row("UG", at_home="moderate"), self.row(at_home="low"), self.row(at_home="moderate", source="captive"), self.row("UG", at_home="low", seized="yes")):
            self.assertFalse(lists.much_traded(row), row)


class Appendix(unittest.TestCase):
    def test_knows_a_species_whose_genus_is_written_twice(self):
        self.assertEqual(lists.species_of("Antigone", "antigone canadensis"), ["Antigone antigone", "Antigone canadensis"])
        self.assertEqual(lists.species_of("Antigone", "vipio"), ["Antigone vipio"])

    def test_may_not_be_shown(self):
        named = json.loads(pathlib.Path(may_show.__file__).with_name("may-show.json").read_text(encoding="utf-8"))["names"]
        on = {may_show.binomial(line) for line in (may_show.LISTS / "cites-appendix-1.txt").read_text(encoding="utf-8").splitlines() if not line.startswith("#")}
        self.assertEqual([name for name in named if may_show.binomial(name) in on], [])

    def test_an_empty_download_leaves_the_list_as_it_was(self):
        with tempfile.TemporaryDirectory() as made, mock.patch.object(lists, "OUT", pathlib.Path(made)):
            was = pathlib.Path(made) / "one.txt"
            was.write_text("Turdus merula\n", encoding="utf-8")
            with self.assertRaises(SystemExit):
                lists.write("one.txt", "", {})
            self.assertEqual([(one.name, one.read_text(encoding="utf-8")) for one in pathlib.Path(made).iterdir()], [("one.txt", "Turdus merula\n")])


class OtherNames(unittest.TestCase):
    def test_are_the_synonyms_and_the_subspecies_that_are_sold(self):
        synonyms = [{"birdlife_species": "Gracupica contra", "synonyms": "Sturnus contra"}]
        songbirds = [{"birdlife_species": "Gracupica contra", "SiTDB_affected_subspecies": "floweri, jalla"}, {"birdlife_species": "Turdus pelios", "SiTDB_affected_subspecies": ""}]
        self.assertEqual(lists.other_names(synonyms, songbirds), {"Gracupica contra": {"Sturnus contra", "Gracupica floweri", "Gracupica jalla"}, "Turdus pelios": set()})


if __name__ == "__main__":
    unittest.main()
