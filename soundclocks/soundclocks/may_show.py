"""Which names of the sound model may be shown: those the IUCN Red List has as Least Concern, and no other.

    python may_show.py <folder of the unpacked checklist> <the model's labels, one a line>   writes may-show.json

A list of what may be shown, not of what may not: a species at risk that nobody thought of, one the Red List does not know
and one a later model adds stay out by themselves. It is made from every name the model knows, all over the world, so it
says nothing about any community. The checklist is IUCN's own on GBIF (CC BY 4.0),
https://hosted-datasets.gbif.org/datasets/iucn/iucn-latest.zip.

A name is Least Concern when everything the Red List has under it is: under its scientific name, as a synonym, and under its
English name. Species get new names and are split, and then one of the three often still says what the others miss.
"""
import collections
import json
import pathlib
import re
import sys

KINGDOM = "ANIMALIA"


def plain(name: str) -> str:
    return re.sub(r"[^a-z]+", " ", name.lower().replace("grey", "gray").replace("'", "")).strip()


def rows(path: pathlib.Path):
    with path.open(encoding="utf-8") as lines:
        for line in lines:
            yield line.rstrip("\n").split("\t")


def red_list(folder: pathlib.Path):
    status = {row[0]: row[5] for row in rows(folder / "distribution.txt") if row[2] == "Global"}
    latin, english, animals = collections.defaultdict(set), collections.defaultdict(set), set()
    for row in rows(folder / "taxon.txt"):
        if row[2] != KINGDOM or row[10] not in ("species", "") or row[11]:
            continue
        category = status.get(row[13] or row[0])
        if category is None:
            continue
        animals.add(row[13] or row[0])
        words = f"{row[7]} {row[8]}" if row[8] else " ".join(row[1].split()[:2])
        latin[words.lower()].add(category)
    for row in rows(folder / "vernacularname.txt"):
        if row[1] == "eng" and row[0] in animals:
            english[plain(row[2])].add(status[row[0]])
    return latin, english


def judged(label: str, latin, english) -> str:
    scientific, _, name = label.partition("_")
    if " " not in scientific:
        return "no species"  # The model also knows a siren, and there is a salamander called that.
    found = latin.get(" ".join(scientific.lower().split()[:2]), set()) | english.get(plain(name), set())
    if not found:
        return "not on the Red List"
    return "Least Concern" if found == {"Least Concern"} else sorted(found - {"Least Concern"})[0]


if __name__ == "__main__":
    folder, labels = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]).read_text(encoding="utf-8").splitlines()
    latin, english = red_list(folder)
    verdicts = {label: judged(label, latin, english) for label in labels if label}
    print(collections.Counter(verdicts.values()).most_common())
    kept = sorted({label.partition("_")[0] for label, verdict in verdicts.items() if verdict == "Least Concern"})
    # A scientific name with two labels is shown only if both may be.
    kept = [name for name in kept if all(verdict == "Least Concern" for label, verdict in verdicts.items() if label.partition("_")[0] == name)]
    out = pathlib.Path(__file__).with_name("may-show.json")
    source = "IUCN Red List of Threatened Species, July 2026, through GBIF (CC BY 4.0)"
    out.write_text(json.dumps({"source": source, "names": kept}, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(len(kept), "names may be shown, of", len(verdicts))
