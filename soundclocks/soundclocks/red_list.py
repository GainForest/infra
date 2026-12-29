"""What the IUCN Red List says of every species the sound model knows, and which of them trappers or poachers are after.

    python red_list.py <folder of the unpacked checklist> <the model's labels, one a line>   writes red-list.json

Every wild animal species is shown with its status, whatever it is (David, 28 December 2026). It is made from every name the model
knows, all over the world, so it says nothing about any community. The checklist is IUCN's own on GBIF (CC BY 4.0),
https://hosted-datasets.gbif.org/datasets/iucn/iucn-latest.zip.

Species get new names and are split, so the two do not always agree on a name. What the Red List says is looked up under the
scientific name it uses itself, else as a synonym, else under the English name if the second word of the scientific one also
fits. A species found under none of them is "none", not on the Red List. Nothing is guessed: it is "unclear" where a name stands
for species of more than one category, or only the English name fits, or a bird, mammal or amphibian is not found: of those the
IUCN assesses every species, so it is there under another name or as a part of another one. Neither is ever said to be of least
concern.

Parrots and the species in lists/ are shown like any other. red-list.json only says which they are, for hold_back.py.
"""
import collections
import json
import pathlib
import re
import sys

KINGDOM = "ANIMALIA"
PARROTS = "PSITTACIFORMES"
LISTS = pathlib.Path(__file__).parent.with_name("lists")
LEAST_CONCERN, NOT_LISTED, UNCLEAR = "LC", "none", "unclear"
#: Looked up by hand, 28 December 2026, as only the English name fits: the name the Red List has the same species under. None for
#: two cicadas, which it does not have: a fish there has the same English name.
SAME: dict[str, str | None] = {
    "anarhynchus nivosus": "charadrius nivosus",
    "apteryx maxima": "apteryx haastii",
    "glaucestrilda caerulescens": "glaucestrilda coerulescens",
    "hoplobatrachus chinensis": "hoplobatrachus rugulosus",
    "microtarsus melanocephalos": "brachypodius atriceps",
    "psaltoda harrisii": None,
    "psaltoda plaga": None,
    "stilpnia cyanoptera": "tangara argentea",
}
#: What the IUCN assesses every species of, and the genera of these that the model has and the Red List does not, looked up by hand.
WHOLE = {"AVES", "MAMMALIA", "AMPHIBIA"}
NEW_GENERA = {"astur", "chlorohyla", "colleeneremia", "corypha", "fringillaria", "nannus", "pelodryas", "pengilleyia", "quechuavis", "rawlinsonia", "stilpnia", "sylvagemma"}
#: The Red List's categories by its own short names. Those of before 2001 count as it counts them itself.
SHORT = {"Least Concern": LEAST_CONCERN, "least concern": LEAST_CONCERN, "Data Deficient": "DD", "Near Threatened": "NT", "near threatened": "NT", "conservation dependent": "NT",
         "Vulnerable": "VU", "Endangered": "EN", "Critically Endangered": "CR", "Extinct in the Wild": "EW", "Extinct": "EX"}
#: In the model's list, and no wild animals: people, dogs, cats, sheep, cattle, goats, donkeys and horses. It has no farm chicken: a
#: cock is taken for the wild Red Junglefowl, so that name depends on the place (JUNGLEFOWL in listen.py).
NOT_WILD = {"Homo sapiens", "Canis familiaris", "Felis catus", "Ovis aries", "Bos taurus", "Capra hircus", "Equus asinus", "Equus caballus"}
#: The model's sounds that are no species and have two words. The others have one: a gun, an engine, a siren.
NO_SPECIES = {"Motor vehicle", "Power tool", "Vehicle horn"}


def plain(name: str) -> str:
    return re.sub(r"[^a-z]+", " ", name.lower().replace("grey", "gray").replace("'", "")).strip()


def rows(path: pathlib.Path):
    with path.open(encoding="utf-8") as lines:
        for line in lines:
            yield line.rstrip("\n").split("\t")


def binomial(name: str) -> str:
    return " ".join(name.lower().split()[:2])


def red_list(folder: pathlib.Path):
    """What the Red List has under each scientific name it uses itself, each scientific name with the synonyms, and each English
    name: species' numbers there. And of each number the category, whether it is a parrot, and its scientific name."""
    status = {row[0]: row[5] for row in rows(folder / "distribution.txt") if row[2] == "Global"}
    own, latin, english, animals = collections.defaultdict(set), collections.defaultdict(set), collections.defaultdict(set), {}
    for row in rows(folder / "taxon.txt"):
        if row[2] != KINGDOM or row[10] not in ("species", "") or row[11]:
            continue
        number = row[13] or row[0]
        if number not in status:
            continue
        words = (f"{row[7]} {row[8]}" if row[8] else " ".join(row[1].split()[:2])).lower()
        before = animals.get(number, ("", False, ""))
        animals[number] = (status[number], row[5] == PARROTS or before[1], words if row[12] == "accepted" else before[2])
        latin[words].add(number)
        if row[12] == "accepted":
            own[words].add(number)
    for row in rows(folder / "vernacularname.txt"):
        if row[1] == "eng" and row[0] in animals:
            english[plain(row[2])].add(row[0])
    return own, latin, english, animals


class Sought:
    """The species on the lists in lists/, by any of their names."""

    def __init__(self, folder: pathlib.Path, latin, english):
        self.latin, self.english, self.numbers = collections.defaultdict(set), collections.defaultdict(set), collections.defaultdict(set)
        for path in sorted(folder.glob("*.txt")):
            for line in path.read_text(encoding="utf-8").splitlines():
                if not line or line.startswith("#"):
                    continue
                scientific, name, others = (line.split("\t") + ["", ""])[:3]
                for one in [scientific, *filter(None, others.split("; "))]:
                    self.latin[binomial(one)].add(path.stem)
                    for number in latin.get(binomial(one), ()):
                        self.numbers[number].add(path.stem)
                if name:
                    self.english[plain(name)].add(path.stem)

    def lists(self, scientific: str, name: str, numbers: set[str]) -> list[str]:
        found = self.latin.get(binomial(scientific), set()) | self.english.get(plain(name), set())
        return sorted(found.union(*(self.numbers.get(number, set()) for number in numbers)))


def is_species(label: str) -> bool:
    scientific = label.partition("_")[0]
    return " " in scientific and scientific not in NOT_WILD | NO_SPECIES


def genera(folder: pathlib.Path) -> set[str]:
    """The genera of birds, mammals and amphibians. A name that an insect or a fish has too tells nothing."""
    classes = collections.defaultdict(set)
    for row in rows(folder / "taxon.txt"):
        if row[2] == KINGDOM and row[4]:
            classes[binomial(row[1]).partition(" ")[0]].add(row[4])
    return NEW_GENERA | {genus for genus, of in classes.items() if of <= WHOLE}


def status_of(scientific: str, name: str, own, latin, english, animals, whole=frozenset()) -> str:
    """The short name of the category the Red List has for a species, or `none`, or `unclear`."""
    words = binomial(scientific)
    if words in SAME:
        words = SAME[words]
        if words is None:
            return NOT_LISTED
    numbers = own.get(words) or latin.get(words)
    if not numbers:
        numbers = english.get(plain(name), set())
        # A species that was only moved keeps its second word, give or take an ending. Any other may be a split one, or another animal.
        if not all(animals[number][2].partition(" ")[2][:3] == words.partition(" ")[2][:3] for number in numbers):
            return UNCLEAR
    found = {SHORT[animals[number][0]] for number in numbers}
    if not found:
        return UNCLEAR if words.partition(" ")[0] in whole else NOT_LISTED
    return found.pop() if len(found) == 1 else UNCLEAR


def sought_by(scientific: str, name: str, latin, english, animals, sought: Sought) -> str | None:
    """Why trappers or poachers may be after a species, or None. One name in common is enough."""
    numbers = latin.get(binomial(scientific), set()) | english.get(plain(name), set())
    if any(animals[number][1] for number in numbers):
        return "a parrot"
    on = sought.lists(scientific, name, numbers)
    return on[0] if on else None


def edition(folder: pathlib.Path) -> dict[str, str]:
    """Which Red List a checklist is, from its own words: the version, and the day it was taken from iucnredlist.org."""
    found = re.search(r"Version (\d{4}-\d+)\..*?Downloaded on (\d{4}-\d{2}-\d{2})", (folder / "eml.xml").read_text(encoding="utf-8"), re.S)
    if not found:
        raise SystemExit("eml.xml does not say which version of the Red List this is")
    return {"version": found[1], "read": found[2]}


def listed(statuses: dict[str, str]) -> dict[str, str]:
    """Each scientific name with its status, out of the labels'. One whose two labels say different things is unclear."""
    found: dict[str, str] = {}
    for label, status in sorted(statuses.items()):
        latin = label.partition("_")[0]
        found[latin] = status if found.get(latin, status) == status else UNCLEAR
    return found


if __name__ == "__main__":
    folder = pathlib.Path(sys.argv[1])
    labels = [label for label in pathlib.Path(sys.argv[2]).read_text(encoding="utf-8").splitlines() if is_species(label)]
    own, latin, english, animals = red_list(folder)
    whole = genera(folder)
    sought = Sought(LISTS, latin, english)
    names = {label: label.partition("_")[::2] for label in labels}
    species = listed({label: status_of(*names[label], own, latin, english, animals, whole) for label in labels})
    why = {label: sought_by(*names[label], latin, english, animals, sought) for label in labels}
    after = sorted({names[label][0] for label in labels if why[label]})
    made = {"source": "IUCN Red List of Threatened Species, through GBIF (CC BY 4.0)", **edition(folder), "species": species, "sought": after}
    pathlib.Path(__file__).with_name("red-list.json").write_text(json.dumps(made, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(len(species), "species:", collections.Counter(species.values()).most_common())
    print(len(after), "that trappers or poachers are after:", collections.Counter(filter(None, why.values())).most_common())
