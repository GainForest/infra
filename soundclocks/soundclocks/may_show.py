"""Which names of the sound model may be shown, and what the IUCN Red List says of each. Two rules, one after the other:

1. status_of: the Red List has one category for it, from Least Concern to Critically Endangered.
2. sought_by: nobody is known to be after it.

    python may_show.py <folder of the unpacked checklist> <the model's labels, one a line>   writes may-show.json

A list of what may be shown, not of what may not: a species the Red List does not know, one it has too little data on
and one a later model adds stay out by themselves. It is made from every name the model knows, all over the world, so it
says nothing about any community. The checklist is IUCN's own on GBIF (CC BY 4.0),
https://hosted-datasets.gbif.org/datasets/iucn/iucn-latest.zip.

A name has a category when everything the Red List has under it says the same: under its scientific name, as a synonym, and
under its English name. Species get new names and are split, and then one of the three often still says what the others miss.
Where they differ there is no telling which is meant, and the name stays out.

A page says where the recorder stands, so a bird that trappers want is not safe to name, common or at risk. Left out are
every parrot and cockatoo, and every species on a list in lists/: Appendix I of CITES, and the songbirds that are caught for
the cage-bird trade. Again one name in common is enough: scientific, a synonym or English.
"""
import collections
import json
import pathlib
import re
import sys

KINGDOM = "ANIMALIA"
PARROTS = "PSITTACIFORMES"
LISTS = pathlib.Path(__file__).parent.with_name("lists")
LEAST_CONCERN = "LC"
#: The categories that are shown, by the Red List's own short names. Any other stays out: extinct, too little data, or one of before 2001.
SHOWN = {"Least Concern": LEAST_CONCERN, "Near Threatened": "NT", "Vulnerable": "VU", "Endangered": "EN", "Critically Endangered": "CR"}


def plain(name: str) -> str:
    return re.sub(r"[^a-z]+", " ", name.lower().replace("grey", "gray").replace("'", "")).strip()


def rows(path: pathlib.Path):
    with path.open(encoding="utf-8") as lines:
        for line in lines:
            yield line.rstrip("\n").split("\t")


def binomial(name: str) -> str:
    return " ".join(name.lower().split()[:2])


def red_list(folder: pathlib.Path):
    """What the Red List says under each scientific and each English name: species' numbers there. And of each number the category, and whether it is a parrot."""
    status = {row[0]: row[5] for row in rows(folder / "distribution.txt") if row[2] == "Global"}
    latin, english, animals = collections.defaultdict(set), collections.defaultdict(set), {}
    for row in rows(folder / "taxon.txt"):
        if row[2] != KINGDOM or row[10] not in ("species", "") or row[11]:
            continue
        number = row[13] or row[0]
        if number not in status:
            continue
        animals[number] = (status[number], row[5] == PARROTS or animals.get(number, ("", False))[1])
        words = f"{row[7]} {row[8]}" if row[8] else " ".join(row[1].split()[:2])
        latin[words.lower()].add(number)
    for row in rows(folder / "vernacularname.txt"):
        if row[1] == "eng" and row[0] in animals:
            english[plain(row[2])].add(row[0])
    return latin, english, animals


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


def status_of(numbers: set[str], animals) -> str:
    """The category the Red List has for a name, or why there is none."""
    found = {animals[number][0] for number in numbers}
    if not found:
        return "not on the Red List"
    return found.pop() if len(found) == 1 else "more than one category"


def sought_by(scientific: str, name: str, numbers: set[str], animals, sought: Sought) -> str | None:
    """Why trappers or poachers may be after a species, or None. The whole of that rule is here and in lists/: what is taken out of it is shown."""
    if any(animals[number][1] for number in numbers):
        return "a parrot"
    on = sought.lists(scientific, name, numbers)
    return f"on {on[0]}" if on else None


def judged(label: str, latin, english, animals, sought: Sought) -> tuple[str | None, str]:
    """The short name of the category a name is shown with, or None, and in words what it came to."""
    scientific, _, name = label.partition("_")
    if " " not in scientific:
        return None, "no species"  # The model also knows a siren, and there is a salamander called that.
    numbers = latin.get(binomial(scientific), set()) | english.get(plain(name), set())
    status = status_of(numbers, animals)
    if status not in SHOWN:
        return None, status
    why = sought_by(scientific, name, numbers, animals, sought)
    return (None, f"{status}, {why}") if why else (SHOWN[status], f"{status}, may be shown")


def edition(folder: pathlib.Path) -> dict[str, str]:
    """Which Red List a checklist is, from its own words: the version, and the day it was taken from iucnredlist.org."""
    found = re.search(r"Version (\d{4}-\d+)\..*?Downloaded on (\d{4}-\d{2}-\d{2})", (folder / "eml.xml").read_text(encoding="utf-8"), re.S)
    if not found:
        raise SystemExit("eml.xml does not say which version of the Red List this is")
    return {"version": found[1], "read": found[2]}


def listed(verdicts: dict[str, tuple[str | None, str]]) -> tuple[list[str], dict[str, str]]:
    """The scientific names of least concern, and those at risk with their category. One with two labels is shown only if both may be, as the same."""
    found = collections.defaultdict(set)
    for label, (status, _) in verdicts.items():
        found[label.partition("_")[0]].add(status)
    shown = {latin: status for latin, statuses in sorted(found.items()) if len(statuses) == 1 and (status := next(iter(statuses)))}
    return [latin for latin, status in shown.items() if status == LEAST_CONCERN], {latin: status for latin, status in shown.items() if status != LEAST_CONCERN}


if __name__ == "__main__":
    folder, labels = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]).read_text(encoding="utf-8").splitlines()
    latin, english, animals = red_list(folder)
    sought = Sought(LISTS, latin, english)
    verdicts = {label: judged(label, latin, english, animals, sought) for label in labels if label}
    for verdict, count in collections.Counter(why for _, why in verdicts.values()).most_common():
        print(f"{count:6} {verdict}")
    names, at_risk = listed(verdicts)
    source = "IUCN Red List of Threatened Species, through GBIF (CC BY 4.0), without parrots and the species in lists/"
    made = {"source": source, **edition(folder), "names": names, "at_risk": at_risk}
    pathlib.Path(__file__).with_name("may-show.json").write_text(json.dumps(made, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(len(names), "names of least concern and", len(at_risk), "at risk may be shown, of", len(verdicts))
