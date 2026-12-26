"""Which names of the sound model may be shown: those the IUCN Red List has as Least Concern and nobody is known to be after.

    python may_show.py <folder of the unpacked checklist> <the model's labels, one a line>   writes may-show.json

A list of what may be shown, not of what may not: a species at risk that nobody thought of, one the Red List does not know
and one a later model adds stay out by themselves. It is made from every name the model knows, all over the world, so it
says nothing about any community. The checklist is IUCN's own on GBIF (CC BY 4.0),
https://hosted-datasets.gbif.org/datasets/iucn/iucn-latest.zip.

A name is Least Concern when everything the Red List has under it is: under its scientific name, as a synonym, and under its
English name. Species get new names and are split, and then one of the three often still says what the others miss.

A page says where the recorder stands, so a common bird that trappers want is not safe to name either. Left out as well are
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


def judged(label: str, latin, english, animals, sought: Sought) -> str:
    scientific, _, name = label.partition("_")
    if " " not in scientific:
        return "no species"  # The model also knows a siren, and there is a salamander called that.
    numbers = latin.get(binomial(scientific), set()) | english.get(plain(name), set())
    if not numbers:
        return "not on the Red List"
    worse = sorted({animals[number][0] for number in numbers} - {"Least Concern"})
    if worse:
        return worse[0]
    if any(animals[number][1] for number in numbers):
        return "a parrot"
    on = sought.lists(scientific, name, numbers)
    return f"on {on[0]}" if on else "may be shown"


if __name__ == "__main__":
    folder, labels = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]).read_text(encoding="utf-8").splitlines()
    latin, english, animals = red_list(folder)
    sought = Sought(LISTS, latin, english)
    verdicts = {label: judged(label, latin, english, animals, sought) for label in labels if label}
    for verdict, count in collections.Counter(verdicts.values()).most_common():
        print(f"{count:6} {verdict}")
    # A scientific name with two labels is shown only if both may be.
    never = {label.partition("_")[0] for label, verdict in verdicts.items() if verdict != "may be shown"}
    kept = sorted({label.partition("_")[0] for label in verdicts} - never)
    source = "IUCN Red List of Threatened Species, July 2026, through GBIF (CC BY 4.0), without parrots and the species in lists/"
    pathlib.Path(__file__).with_name("may-show.json").write_text(json.dumps({"source": source, "names": kept}, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(len(kept), "names may be shown, of", len(verdicts))
