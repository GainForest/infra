import json
import pathlib
import tempfile
import unittest
from unittest import mock

from soundclocks import lists, red_list

#: number, name, order, whose synonym it is, category, English name
RED_LIST = [
    ("1", "Kittacincla malabarica", "PASSERIFORMES", "", "Least Concern", "White-rumped Shama"),
    ("2", "Ara macao", "PSITTACIFORMES", "", "Least Concern", "Scarlet Macaw"),
    ("3", "Haliaeetus vocifer", "ACCIPITRIFORMES", "", "Least Concern", "African Fish-eagle"),
    ("4", "Icthyophaga vocifer", "ACCIPITRIFORMES", "3", "", ""),
    ("5", "Nestor notabilis", "PSITTACIFORMES", "", "Endangered", "Kea"),
    ("6", "Canis lupus", "CARNIVORA", "", "Least Concern", "Grey Wolf"),
    ("7", "Siren lacertina", "CAUDATA", "", "Least Concern", "Siren"),
    ("8", "Bucorvus leadbeateri", "BUCEROTIFORMES", "", "Vulnerable", "Southern Ground-Hornbill"),
    ("9", "Leiothrix lutea", "PASSERIFORMES", "", "Vulnerable", "Red-billed Leiothrix"),
    ("10", "Otus obscurus", "STRIGIFORMES", "", "Data Deficient", "Little Known Owl"),
    ("11", "Otus obscurior", "STRIGIFORMES", "", "Near Threatened", "African Fish Eagle Owl"),
    ("12", "Otus alter", "STRIGIFORMES", "", "Endangered", "African Fish Eagle Owl"),
    ("13", "Otus vetus", "STRIGIFORMES", "", "near threatened", "Old Owl"),
    ("14", "Otus alter", "STRIGIFORMES", "3", "", ""),
    ("15", "Avis divisa", "STRIGIFORMES", "3", "", ""),
    ("16", "Avis divisa", "STRIGIFORMES", "12", "", ""),
]


class Judged(unittest.TestCase):
    def setUp(self):
        made = tempfile.TemporaryDirectory()
        self.addCleanup(made.cleanup)
        folder = pathlib.Path(made.name)
        taxa = [[number, name, "ANIMALIA", "CHORDATA", "AVES" if order == "STRIGIFORMES" else "ANOTHER", order, "", *name.split(), "", "species", "", "synonym" if whose else "accepted", whose] for number, name, order, whose, _, _ in RED_LIST]
        (folder / "taxon.txt").write_text("".join("\t".join(row) + "\n" for row in taxa))
        (folder / "distribution.txt").write_text("".join(f"{number}\t\tGlobal\t\t\t{category}\n" for number, _, _, _, category, _ in RED_LIST if category))
        (folder / "vernacularname.txt").write_text("".join(f"{number}\teng\t{name}\n" for number, _, _, _, _, name in RED_LIST if name))
        (folder / "lists").mkdir()
        (folder / "lists" / "sold.txt").write_text("# Where it is from.\nKittacincla malabarica\tWhite-rumped Shama\tCopsychus malabaricus\nCanis lupus\nLeiothrix lutea\n")
        (folder / "eml.xml").write_text("<citation>IUCN (2026). The IUCN Red List of Threatened Species. Version 2026-1. https://www.iucnredlist.org. Downloaded on 2026-07-28.</citation>")
        self.folder = folder
        self.known = red_list.red_list(folder)
        self.sought = red_list.Sought(folder / "lists", *self.known[1:3])

    def status(self, label):
        return red_list.status_of(*label.split("_"), *self.known)

    def test_gives_each_species_its_category_whoever_is_after_it(self):
        expected = {
            "Haliaeetus vocifer_African Fish Eagle": "LC",
            "Icthyophaga vocifer_African Fish Eagle": "LC",
            "Bucorvus leadbeateri_Southern Ground-Hornbill": "VU",
            "Leiothrix lutea_Red-billed Leiothrix": "VU",
            "Nestor notabilis_Kea": "EN",
            "Ara macao_Scarlet Macaw": "LC",
            "Otus obscurus_Little Known Owl": "DD",
            "Otus vetus_Old Owl": "NT",
        }
        self.assertEqual({label: self.status(label) for label in expected}, expected)

    def test_never_takes_one_that_is_not_on_the_list_for_one_of_least_concern(self):
        self.assertEqual(self.status("Nemo nusquam_Nobody's Bird"), "none")

    def test_goes_by_the_name_the_red_list_uses_itself_before_a_synonym_and_by_the_english_one_last(self):
        self.assertEqual(self.status("Otus alter_African Fish Eagle"), "EN")
        self.assertEqual(self.status("Novus malabaricus_White-rumped Shama"), "LC")

    def test_does_not_guess_where_a_name_may_stand_for_another_species_or_for_two(self):
        # Only the English name fits: another animal may have the same one.
        self.assertEqual(self.status("Novus nominatus_White-rumped Shama"), "unclear")
        # Two species of two categories have this scientific name as an old one of theirs.
        self.assertEqual(self.status("Avis divisa_Nobody's Bird"), "unclear")

    def test_does_not_say_of_a_bird_that_it_is_not_on_the_list(self):
        whole = red_list.genera(self.folder)
        self.assertIn("otus", whole)
        self.assertNotIn("siren", whole)
        self.assertEqual([red_list.status_of(name, "Nobody's Name", *self.known, whole) for name in ("Otus novus", "Cicada nova")], ["unclear", "none"])

    def test_the_list_itself_says_so_of_birds_and_frogs_whose_genus_the_red_list_does_not_have(self):
        species = json.loads(pathlib.Path(red_list.__file__).with_name("red-list.json").read_text(encoding="utf-8"))["species"]
        self.assertEqual({species[name] for name in ("Astur atricapillus", "Rawlinsonia ewingii", "Pengilleyia rothii", "Nannus troglodytes")}, {"unclear"})

    def test_goes_by_what_was_looked_up_by_hand(self):
        with mock.patch.dict(red_list.SAME, {"novus nominatus": "bucorvus leadbeateri", "novus alter": None}):
            self.assertEqual(self.status("Novus nominatus_White-rumped Shama"), "VU")
            self.assertEqual(self.status("Novus alter_White-rumped Shama"), "none")

    def test_knows_what_is_no_wild_animal(self):
        self.assertEqual([red_list.is_species(label) for label in ("Siren_Siren", "Power tool_Power tool", "Homo sapiens_Human", "Canis familiaris_Domestic Dog", "", "Canis lupus_Grey Wolf")], [False, False, False, False, False, True])

    def test_knows_a_species_on_a_list_by_any_of_its_names_and_every_parrot(self):
        why = lambda label: red_list.sought_by(*label.split("_"), *self.known[1:], self.sought)
        for label in ("Copsychus malabaricus_White-rumped Shama", "Copsychus malabaricus_Another Name", "Novus nominatus_White-rumped shama"):
            self.assertEqual(why(label), "sold", label)
        self.assertEqual((why("Ara macao_Scarlet Macaw"), why("Bucorvus leadbeateri_Southern Ground-Hornbill")), ("a parrot", None))

    def test_does_not_choose_between_two_labels_of_one_name(self):
        self.assertEqual(red_list.listed({"Avis prima_One": "NT", "Avis prima_Other": "LC", "Avis altera_One": "none"}), {"Avis prima": "unclear", "Avis altera": "none"})

    def test_says_which_red_list_it_is(self):
        self.assertEqual(red_list.edition(self.folder), {"version": "2026-1", "read": "2026-07-28"})
        (self.folder / "eml.xml").write_text("<citation>Another checklist</citation>")
        self.assertRaises(SystemExit, red_list.edition, self.folder)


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
