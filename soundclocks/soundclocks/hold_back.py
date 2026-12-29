"""Species that are held back because somebody asked for it. Off: without the file, or with nothing in it, every species is shown.

The setting is one file, hold-back.txt in the state folder, one line for each wish:

    trade-lists                                  the species trappers or poachers are after (lists/, and every parrot), everywhere
    did:plc:madeupforest trade-lists             the same, at the recorders of one community
    Avis prima                                   one species, by its scientific name, everywhere
    did:plc:madeupforest Avis prima              one species, at the recorders of one community

It takes effect with the next `python -m soundclocks.run --now`, and nothing is listened to again. It is no value in job.env:
a shell reads that file, and would drop a line with a space in it without a word. A line that cannot be read stops the run
before anything is published. It names communities, so it stays on the machine and out of the repository.
"""
import pathlib

from .listen import LIST, SPECIES

FILE = "hold-back.txt"
TRADE_LISTS = "trade-lists"


class Unclear(Exception):
    """A line that does not say what to hold back. Its number is told, and never what is in it, as the log is no place for that."""


class HoldBack:
    def __init__(self, text: str = ""):
        #: The account, or None for every one, and the scientific name.
        self.wishes: set[tuple[str | None, str]] = set()
        for number, line in enumerate(text.splitlines(), 1):
            words = line.partition("#")[0].split()
            if not words:
                continue
            account = words.pop(0) if words[0].startswith("did:") else None
            what = " ".join(words)
            if what != TRADE_LISTS and what not in SPECIES:
                raise Unclear(f"{FILE}, line {number}: neither a species of the model nor {TRADE_LISTS}")
            self.wishes |= {(account, latin) for latin in (LIST["sought"] if what == TRADE_LISTS else [what])}

    def of(self, account: str):
        """Whether a species is held back at the recorders of a community."""
        return lambda latin: bool({(None, latin), (account, latin)} & self.wishes)


def read(folder: pathlib.Path) -> HoldBack:
    try:
        return HoldBack((folder / FILE).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return HoldBack()
