"""What this machine worked out, so that no recording is worked out twice however often the job stops (Once, in gainforest-app's
spec/Soundclock.tla). One SQLite file, on this machine alone. It holds everything the model named, wherever
the recorder stands, so that a changed Red List or setting is a matter of publishing again. The first version of the job
wrote only the species it showed: `whole` tells the two apart, and fill-in.py adds what is missing."""
import dataclasses
import json
import pathlib
import sqlite3

#: Changed whenever the numbers change meaning. The app calls its own loudness "pmn-2" (sound.py).
PIPELINE = "pmn-2 birdnet-3.0 1"
#: After so many days on which a recording could not be fetched, it counts as one that is gone. Days, not runs: a store that
#: is down for an afternoon must cost nobody a recording.
MOST_DAYS = 6


@dataclasses.dataclass(frozen=True)
class Settled:
    """What one recording came to. `loudness` is None where it could not be read or is too short: it is in no soundclock."""

    loudness: tuple[int, ...] | None = None
    rate: int = 0
    voice: bool = False
    #: The model's label, its score and the second, each species once, wherever the recorder stands.
    heard: tuple[tuple[str, float, float], ...] = ()
    why: str = ""


class State:
    def __init__(self, path: pathlib.Path | str):
        self.db = sqlite3.connect(path)
        self.db.executescript(
            """
            pragma journal_mode = wal;
            create table if not exists settled (content text, pipeline text, loudness text, rate integer, voice integer, heard text, why text, primary key (content, pipeline));
            create table if not exists whole (content text, pipeline text, primary key (content, pipeline));
            create table if not exists misses (content text, pipeline text, day text, primary key (content, pipeline, day));
            create table if not exists published (account text, recorder text, digest text, primary key (account, recorder));
            create table if not exists kept (name text primary key, value text);
            """
        )

    def settle(self, found: dict[str, Settled]) -> None:
        with self.db:
            for content, one in found.items():
                loudness = None if one.loudness is None else json.dumps(one.loudness)
                self.db.execute("insert or replace into settled values (?, ?, ?, ?, ?, ?, ?)", (content, PIPELINE, loudness, one.rate, int(one.voice), json.dumps(one.heard), one.why))
                self.db.execute("insert or ignore into whole values (?, ?)", (content, PIPELINE))

    def whole(self, content: str) -> bool:
        """Whether every species the model named in a recording was kept."""
        return self.db.execute("select 1 from whole where content = ? and pipeline = ?", (content, PIPELINE)).fetchone() is not None

    def of(self, contents) -> dict[str, Settled]:
        found = {}
        for content in contents:
            row = self.db.execute("select loudness, rate, voice, heard, why from settled where content = ? and pipeline = ?", (content, PIPELINE)).fetchone()
            if row:
                heard = tuple((label, score, second) for label, score, second in json.loads(row[3]))
                found[content] = Settled(None if row[0] is None else tuple(json.loads(row[0])), row[1], bool(row[2]), heard, row[4])
        return found

    def missed(self, content: str, why: str, day: str) -> bool:
        """A day on which a recording could not be fetched. After the last of them it is settled as gone, and this says so."""
        with self.db:
            self.db.execute("insert or ignore into misses values (?, ?, ?)", (content, PIPELINE, day))
        if self.db.execute("select count(*) from misses where content = ? and pipeline = ?", (content, PIPELINE)).fetchone()[0] < MOST_DAYS:
            return False
        self.settle({content: Settled(why=f"could not be fetched: {why}")})
        return True

    def digest(self, account: str, recorder: str) -> str | None:
        row = self.db.execute("select digest from published where account = ? and recorder = ?", (account, recorder)).fetchone()
        return row and row[0]

    def published(self, account: str, recorder: str, digest: str) -> None:
        with self.db:
            self.db.execute("insert or replace into published values (?, ?, ?)", (account, recorder, digest))

    def get(self, name: str) -> str | None:
        row = self.db.execute("select value from kept where name = ?", (name,)).fetchone()
        return row and row[0]

    def put(self, name: str, value: str) -> None:
        with self.db:
            self.db.execute("insert or replace into kept values (?, ?)", (name, value))
