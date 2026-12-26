"""What this machine worked out, so that no recording is worked out twice however often the job stops (Once, in gainforest-app's
spec/Soundclock.tla). One SQLite file. A name that may not be shown is never written to it."""
import dataclasses
import json
import pathlib
import sqlite3

#: Changed whenever the numbers change meaning. The app calls its own loudness "pmn-2" (sound.py).
PIPELINE = "pmn-2 birdnet-3.0 1"
#: After so many runs that could not fetch a recording, it counts as one that is gone.
MOST_TRIES = 6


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
            create table if not exists tries (content text primary key, n integer not null);
            create table if not exists published (account text, recorder text, digest text, primary key (account, recorder));
            create table if not exists kept (name text primary key, value text);
            """
        )

    def settle(self, found: dict[str, Settled]) -> None:
        with self.db:
            for content, one in found.items():
                loudness = None if one.loudness is None else json.dumps(one.loudness)
                self.db.execute("insert or replace into settled values (?, ?, ?, ?, ?, ?, ?)", (content, PIPELINE, loudness, one.rate, int(one.voice), json.dumps(one.heard), one.why))

    def of(self, contents) -> dict[str, Settled]:
        found = {}
        for content in contents:
            row = self.db.execute("select loudness, rate, voice, heard, why from settled where content = ? and pipeline = ?", (content, PIPELINE)).fetchone()
            if row:
                heard = tuple((label, score, second) for label, score, second in json.loads(row[3]))
                found[content] = Settled(None if row[0] is None else tuple(json.loads(row[0])), row[1], bool(row[2]), heard, row[4])
        return found

    def missed(self, content: str, why: str) -> bool:
        """One more run that could not fetch a recording. After the last of them it is settled as gone, and this says so."""
        with self.db:
            self.db.execute("insert into tries values (?, 1) on conflict (content) do update set n = n + 1", (content,))
        if self.db.execute("select n from tries where content = ?", (content,)).fetchone()[0] < MOST_TRIES:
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
