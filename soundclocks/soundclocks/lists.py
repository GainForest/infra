"""Makes four of the lists in lists/ from the published ones: species that somebody is after, whatever the Red List calls them.

    pip install openpyxl
    python soundclocks/lists.py <folder with the five downloads>

README.md has the downloads, and says of the other two lists, which are typed over from a page. Each line of a list is a
scientific name, an English one and the other scientific names it goes by, with tabs between them.
"""
import csv
import pathlib
import re
import sys

csv.field_size_limit(10**8)  # Where a species lives can be a long cell.
OUT = pathlib.Path(__file__).parent.with_name("lists")
#: Where the trade in caged songbirds is worst: Southeast Asia, and Brazil.
WORST = {"BN", "ID", "KH", "LA", "MM", "MY", "PH", "SG", "TH", "TL", "VN", "BR"}


def table(path: pathlib.Path) -> list[dict[str, str]]:
    """The first sheet of a workbook, with "" where it has nothing."""
    import openpyxl

    rows = openpyxl.load_workbook(path, read_only=True).worksheets[0].iter_rows(values_only=True)
    head = [str(name or "").strip() for name in next(rows)]
    return [dict(zip(head, ("" if cell in (None, "NA") else str(cell).strip() for cell in row))) for row in rows if any(row)]


def write(name: str, about: str, species: dict[str, tuple[str, set[str]]]) -> None:
    if not species:
        raise SystemExit(f"{name}: no species in the download, so the list stays as it was")
    lines = [f"# {line}" for line in about.splitlines()]
    lines += ["\t".join((latin, english, "; ".join(sorted(others - {latin})))).rstrip() for latin, (english, others) in sorted(species.items())]
    (OUT / name).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(name, len(species))


def species_of(genus: str, species: str) -> list[str]:
    """The names a row stands for. Species+ has a few with the genus twice, as "Antigone" and "antigone canadensis": either word may be meant, so both count."""
    return [f"{genus} {word}" for word in species.split()] if species.startswith(f"{genus.lower()} ") else [f"{genus} {species}"]


def appendix(path: pathlib.Path, order: str = "") -> dict[str, tuple[str, set[str]]]:
    """The animals, or those of one order. A species of which one subspecies or one country's population is listed counts whole: its sound does not tell them apart."""
    with path.open(encoding="utf-8-sig") as lines:
        return {name: ("", set()) for row in csv.DictReader(lines) if row["Kingdom"] == "Animalia" and row["Species"] and order in ("", row["Order"]) for name in species_of(row["Genus"], row["Species"])}


def much_traded(row: dict[str, str]) -> bool:
    """Whether the Songbirds in Trade Database has a species as harmed by trade, or its trade as high. In Southeast Asia and
    Brazil also where its trade is moderate or TRAFFIC knows of a seizure, if most of the birds sold were caught in the wild."""
    how_much = {row["SiTDB_int_dom_perc_trade_vol_2015_20"], row["SiTDB_int_perc_trade_vol_2015_21"]}
    if row["SiTDB_trade_as_threat"] or how_much & {"high", "extreme"}:
        return True
    there = bool(WORST & set(row["distr_country"].split(",")))
    return there and row["SiTDB_primary_source"] == "wild caught" and ("moderate" in how_much or row["TRAFFIC_recorded"] == "yes")


def other_names(synonyms: list[dict[str, str]], songbirds: list[dict[str, str]]) -> dict[str, set[str]]:
    """The other names of each songbird. A subspecies that is sold counts as one, since a newer list may have it as a species."""
    others: dict[str, set[str]] = {}
    for row in synonyms:
        others.setdefault(row["birdlife_species"], set()).add(row["synonyms"])
    for row in songbirds:
        latin = row["birdlife_species"]
        others.setdefault(latin, set()).update(f"{latin.split()[0]} {one}" for one in re.findall(r"[a-z]{4,}", row["SiTDB_affected_subspecies"]))
    return others


def main(folder: pathlib.Path) -> None:
    songbirds = table(folder / "songbirds.xlsx")
    others = other_names(table(folder / "synonyms.xlsx"), songbirds)

    def named(species: dict[str, str]) -> dict[str, tuple[str, set[str]]]:
        return {latin: (english, others.get(latin, set())) for latin, english in species.items()}

    split = named({row["birdlife_species"]: row["common_name"] for row in songbirds if row["CITES_appendix_hbi"] == "II+"})
    source = "Species+ (UNEP-WCMC and the CITES Secretariat), speciesplus.net, 26 December 2026."
    write("cites-appendix-1.txt", f"CITES Appendix I, the animals: {source}", appendix(folder / "appendix-1.csv"))
    write("cites-appendix-2-songbirds.txt", f"CITES Appendix II, the songbirds alone, which are on it for the trade in them: {source}\nWith those that newer lists have split from one of them, as Juergens et al. (2021) have it, doi.org/10.1016/j.dib.2021.107093 (CC BY 4.0).", appendix(folder / "appendix-2.csv", "Passeriformes") | split)
    write(
        "songbirds-cites-2023.txt",
        "All 548 songbirds on the long list of A Global Assessment of Songbirds in Trade, Part 2, by BirdLife International\nfor the CITES Secretariat (2023): supplementary material S1.",
        named({row["Scientific name"]: row["Common name"] for row in table(folder / "long-list.xlsx")}),
    )
    write(
        "songbirds-in-trade-2021.txt",
        "Songbirds in Trade Database, in Juergens et al. (2021), doi.org/10.1016/j.dib.2021.107093 (CC BY 4.0).\nWhich of its species: much_traded in soundclocks/lists.py.",
        named({row["birdlife_species"]: row["common_name"] for row in songbirds if much_traded(row)}),
    )


if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]))
