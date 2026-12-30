"""What every recording came to, kept in a private dataset on the Hugging Face Hub, which outlives this machine.

    python -m soundclocks.dataset check      asks the Hub whether all is as it should be, with a file of its own that it deletes
    python -m soundclocks.dataset restore    on a new machine: takes what the dataset has into state/, so nothing is listened to twice

A run sends what is new at its end, once every soundclock is published, and never fails because of it: what was not sent,
the next run sends. Without HF_TOKEN nothing is sent. The rules are modelled in spec/Dataset.tla.

One row is what one model made of one recording (dataset-card.md has the columns). One file holds a recorder's rows of a
month and a model, under a name that says its content: data/<model>/<recorder>/<month>-<content>.parquet. So the list of
files alone tells what is in step, a deleted recording costs one small file, and no path names anybody. The dataset keeps
no earlier version: each run has the Hub delete, for good, what the newest does not name.
"""
import collections
import dataclasses
import datetime
import fcntl
import hashlib
import io
import json
import os
import pathlib
import sys

from . import hub, status
from .look import Recorder, Recording
from .state import Settled, State

#: Changed when the columns change: every file is then written again.
COLUMNS = 1
#: The most changes in one commit. The Hub looks at each file of one, and gives up after a minute.
COMMIT = 80
#: The most of what is there that may leave at once, as in run.py. More is taken for a fault of the index, and stays.
MOST_GONE = 0.1
#: Set to 1 for one run by hand, after a look at what is gone: whatever is gone then leaves, however much.
LET_GO = "SOUNDCLOCKS_LET_GO"
CARD = pathlib.Path(__file__).with_name("dataset-card.md")


@dataclasses.dataclass(frozen=True)
class Model:
    """What a row says of the model and of how it was asked."""

    name: str
    version: str
    folder: str
    window: float
    #: The lowest score of a species that is kept, and of a voice.
    floor: float
    voice_floor: float
    loudness: str | None


#: By `PIPELINE` in state.py, which names the numbers. An entry stays for as long as its rows do.
MODELS = {"pmn-2 birdnet-3.0 1": Model("BirdNET", "3.0", "birdnet-3.0-1", 3.0, 0.5, 0.01, "pmn-2")}
PIPELINES = {model.folder: pipeline for pipeline, model in MODELS.items()}

Row = dict


def schema():
    import pyarrow as pa

    heard = pa.struct([("scientific", pa.string()), ("english", pa.string()), ("score", pa.float64()), ("second", pa.float64())])
    return pa.schema([
        ("recording", pa.string()), ("account", pa.string()), ("recorder", pa.string()), ("content", pa.string()),
        ("recorded_at", pa.timestamp("ms", tz="UTC")), ("latitude", pa.float64()), ("longitude", pa.float64()),
        ("model", pa.string()), ("model_version", pa.string()), ("pipeline", pa.string()), ("window_seconds", pa.float64()),
        ("score_floor", pa.float64()), ("voice_floor", pa.float64()), ("every_species", pa.bool_()),
        ("why_no_result", pa.string()), ("sample_rate", pa.int32()), ("voice", pa.bool_()),
        ("loudness", pa.list_(pa.int32())), ("loudness_method", pa.string()), ("heard", pa.list_(heard)),
    ])


def row_of(recorder: Recorder, one: Recording, pipeline: str, came: Settled, every_species: bool) -> Row:
    model, result = MODELS[pipeline], came.loudness is not None
    year, month, day = map(int, one.day.split("-"))
    return {
        "recording": one.key, "account": recorder.account, "recorder": recorder.key, "content": one.content.partition(" ")[2],
        "recorded_at": datetime.datetime(year, month, day, one.minute // 60, one.minute % 60, tzinfo=datetime.timezone.utc),
        "latitude": recorder.spot and recorder.spot[0], "longitude": recorder.spot and recorder.spot[1],
        "model": model.name, "model_version": model.version, "pipeline": pipeline, "window_seconds": model.window,
        "score_floor": model.floor, "voice_floor": model.voice_floor, "every_species": every_species,
        "why_no_result": None if result else came.why, "sample_rate": came.rate if result else None, "voice": came.voice if result else None,
        "loudness": list(came.loudness) if result else None, "loudness_method": model.loudness if result else None,
        "heard": [{"scientific": label.partition("_")[0], "english": label.partition("_")[2] or None, "score": score, "second": second} for label, score, second in came.heard] if result else None,
    }


def settled_of(row: Row) -> tuple[str, Settled]:
    """The other way: what state/ keeps of a row, and under which content."""
    content = f"{row['account']} {row['content']}"
    if row["loudness"] is None:
        return content, Settled(why=row["why_no_result"])
    heard = tuple((f"{one['scientific']}_{one['english']}" if one["english"] else one["scientific"], one["score"], one["second"]) for one in row["heard"])
    return content, Settled(tuple(row["loudness"]), row["sample_rate"], row["voice"], heard)


def take(state: State, row: Row) -> bool:
    """Puts what the dataset has of a recording into state/, where that has nothing."""
    content, one = settled_of(row)
    values = (content, row["pipeline"], None if one.loudness is None else json.dumps(one.loudness), one.rate, int(one.voice), json.dumps(one.heard), one.why)
    new = state.db.execute("insert or ignore into settled values (?, ?, ?, ?, ?, ?, ?)", values).rowcount > 0
    if new and row["every_species"] and tells(state):
        state.db.execute("insert or ignore into whole values (?, ?)", (content, row["pipeline"]))
    return new


def tells(state: State) -> bool:
    """Whether this version of the job writes down of which recordings it kept every species, and not only those it showed."""
    return state.db.execute("select 1 from sqlite_master where name = 'whole'").fetchone() is not None


def recorder_id(account: str, key: str) -> str:
    return hashlib.sha256(f"{account} {key}".encode()).hexdigest()[:20]


def path_of(folder: str, rows: list[Row]) -> str:
    """Where rows of one recorder, month and model are kept. Rows in another order, or written by another version of the
    Parquet library, have the same path."""
    text = json.dumps([COLUMNS, sorted(rows, key=lambda row: row["recording"])], sort_keys=True, default=datetime.datetime.isoformat)
    return f"data/{folder}/{recorder_id(rows[0]['account'], rows[0]['recorder'])}/{rows[0]['recorded_at']:%Y-%m}-{hashlib.sha256(text.encode()).hexdigest()[:20]}.parquet"


def packed(rows: list[Row]) -> bytes:
    import pyarrow as pa
    import pyarrow.parquet as pq

    out = io.BytesIO()
    pq.write_table(pa.Table.from_pylist(sorted(rows, key=lambda row: row["recording"]), schema()), out, compression="zstd", compression_level=9)
    return out.getvalue()


def unpacked(data: bytes | pathlib.Path) -> list[Row]:
    import pyarrow.parquet as pq

    # Not by its path: the library would take the folders above it for columns.
    return pq.ParquetFile(io.BytesIO(data) if isinstance(data, bytes) else data).read().to_pylist()


def by_month(rows: list[Row]) -> list[list[Row]]:
    months = collections.defaultdict(list)
    for row in rows:
        months[f"{row['recorded_at']:%Y-%m}"].append(row)
    return list(months.values())


def results(state: State, recorder: Recorder) -> dict[str, list[Row]]:
    """A recorder's rows by pipeline, of every model this machine has results of."""
    told, found = tells(state), collections.defaultdict(list)
    for one in recorder.recordings:
        for pipeline, loudness, rate, voice, heard, why in state.db.execute("select pipeline, loudness, rate, voice, heard, why from settled where content = ?", (one.content,)):
            if pipeline not in MODELS:
                continue
            every = bool(told and state.db.execute("select 1 from whole where content = ? and pipeline = ?", (one.content, pipeline)).fetchone())
            came = Settled(None if loudness is None else tuple(json.loads(loudness)), rate, bool(voice), tuple(map(tuple, json.loads(heard))), why)
            found[pipeline].append(row_of(recorder, one, pipeline, came, every))
    return found


class Copy:
    """The dataset's files on this machine, in state/dataset, so that a change to one needs no download."""

    def __init__(self, folder: pathlib.Path, there: "hub.Hub"):
        self.folder, self.hub = folder / "dataset", there

    def put(self, path: str, data: bytes) -> None:
        to = self.folder / path
        to.parent.mkdir(parents=True, exist_ok=True)
        part = to.with_suffix(".part")
        part.write_bytes(data)
        part.replace(to)

    def made(self, folder: str, rows: list[Row]) -> list[str]:
        """The files of some rows of one recorder and model, written here, and their paths."""
        paths = []
        for month in by_month(rows):
            paths.append(path_of(folder, month))
            if not (self.folder / paths[-1]).exists():
                self.put(paths[-1], packed(month))
        return paths

    def at(self, path: str, listing: hub.Listing) -> pathlib.Path:
        if not (self.folder / path).exists():
            self.put(path, self.hub.fetch(path, listing))
        return self.folder / path

    def count(self, path: str, listing: hub.Listing) -> int:
        import pyarrow.parquet as pq

        return pq.ParquetFile(self.at(path, listing)).metadata.num_rows

    def only(self, paths: set[str]) -> None:
        """What the dataset no longer has goes from here too."""
        for file in list(self.folder.rglob("*.*")):
            if file.is_file() and str(file.relative_to(self.folder)) not in paths:
                file.unlink()


@dataclasses.dataclass
class Index:
    """What the index said when the run began."""

    #: The recorders this run is for, and every recorder there is, also one the index could not give whole.
    mine: list[Recorder]
    there: set[tuple[str, str]]
    #: Every recording there is, by its account and key, and those the index has and could not give.
    standing: set[tuple[str, str]]
    torn: set[tuple[str, str]]
    #: The communities that are left out now.
    out: set[str]

    def __post_init__(self) -> None:
        #: The recordings of `mine`.
        self.placed = {(one.account, each.key) for one in self.mine for each in one.recordings}


@dataclasses.dataclass
class Change:
    """One recorder's files of one model that are to be others."""

    folder: str
    old: list[str]
    new: list[str]
    #: Rows that are gone from the index, and those of the same files that are not. Kept only where some are gone.
    gone: list[Row] = dataclasses.field(default_factory=list)
    rows: list[Row] = dataclasses.field(default_factory=list)


def change(folder: str, old: list[str], fresh: list[Row], recorder: Recorder | None, state: State, index: Index, copy: Copy, listing: hub.Listing) -> Change | None:
    if {path_of(folder, rows) for rows in by_month(fresh)} == set(old) and all(map(listing.whole, old)):
        return None
    rows, gone = {row["recording"]: row for row in fresh}, []
    known = {one.key for one in recorder.recordings} if recorder else set()
    # A file whose content the Hub lost has nothing to add. What was in it is sent again from here.
    for row in (row for path in old if listing.whole(path) for row in unpacked(copy.at(path, listing))):
        key, at = row["recording"], (row["account"], row["recording"])
        if row["account"] in index.out:
            continue
        if key in rows:
            # A new machine may find that a recording can no longer be fetched. What was heard in it still counts.
            if rows[key]["loudness"] is None and row["loudness"] is not None:
                rows[key] = row
        elif at in index.placed:
            # There, and without a result here: this machine is new, and takes it back. It may be at another recorder now,
            # whose file has it from the next run on.
            with state.db:
                take(state, row)
            if key in known:
                rows[key] = row
        elif at in index.torn or (recorder is None and (row["account"], row["recorder"]) in index.there and at in index.standing):
            rows[key] = row
        else:
            gone.append(row)
    new = copy.made(folder, list(rows.values()))
    return Change(folder, old, new, gone, list(rows.values()) if gone else [])


def too_many(changes: list[Change], index: Index, recorders: int, rows: int) -> bool:
    """Whether more is gone than people delete in a day. A community that left whole counts as one, however much it had."""
    at_all = {account for account, _ in index.standing}
    left, emptied, lost = set(), set(), 0
    for one in changes:
        for row in one.gone:
            if row["account"] not in at_all:
                left.add(row["account"])
                continue
            lost += 1
            if not one.new:
                emptied.add((row["account"], row["recorder"]))
    return len(left) + len(emptied) > max(2, recorders * MOST_GONE) or lost > max(100, rows * MOST_GONE)


def changes_of(state: State, index: Index, copy: Copy, listing: hub.Listing) -> list[Change]:
    up = collections.defaultdict(list)
    for path in listing.files:
        if path.startswith("data/"):
            up[tuple(path.split("/")[1:3])].append(path)
    found = []
    for recorder in index.mine:
        if recorder.account in index.out:
            continue
        rows, name = results(state, recorder), recorder_id(recorder.account, recorder.key)
        for folder in sorted({MODELS[pipeline].folder for pipeline in rows} | {folder for folder, other in up if other == name}):
            found.append(change(folder, up.pop((folder, name), []), rows.get(PIPELINES.get(folder), []), recorder, state, index, copy, listing))
    # Files of recorders this run was not for: deleted, left out, or not to be read this time.
    found += [change(folder, old, [], None, state, index, copy, listing) for (folder, _), old in up.items()]
    return [one for one in found if one]


def commits(changes: list[Change], copy: Copy, listing: hub.Listing, card: bytes):
    """What to add and to remove, commit by commit: a recorder's files change together, and what is withdrawn goes first."""
    add: dict[str, pathlib.Path | bytes] = {} if listing.card == hub.git_id(card) else {"README.md": card}
    remove: list[str] = []
    for one in sorted(changes, key=lambda one: not one.gone):
        add.update({path: copy.folder / path for path in one.new if not listing.whole(path)})
        remove += [path for path in one.old if path not in one.new]
        if len(add) + len(remove) >= COMMIT:
            yield add, remove
            add, remove = {}, []
    if add or remove:
        yield add, remove


def send(state: State, folder: pathlib.Path, index: Index, there: hub.Hub, say) -> None:
    """Brings the dataset in step with what there is now."""
    listing = there.read()
    copy = Copy(folder, there)
    held = {path: copy.count(path, listing) for path in listing.files if path.startswith("data/") and listing.whole(path)}
    changes = changes_of(state, index, copy, listing)
    gone, kept_back = sum(len(one.gone) for one in changes), 0
    if os.environ.get(LET_GO) != "1" and too_many(changes, index, len({path.split("/")[2] for path in held}), sum(held.values())):
        kept_back, gone = gone, 0
        for one in changes:
            if one.gone:
                one.new, one.gone = copy.made(one.folder, one.rows + one.gone), []
    right, version, sent = set(listing.files), listing.version, 0
    for add, remove in commits(changes, copy, listing, CARD.read_bytes()):
        version = there.write(version, add, remove)
        right = (right | set(add)) - set(remove)
        sent += len(add)
    right = {path for path in right if path.startswith("data/")}
    now, old = there.forget(right)
    copy.only(right)
    settled = sum(len(rows) for one in index.mine if one.account not in index.out for rows in [state.of(each.content for each in one.recordings)])
    more = {
        "rows": sum(copy.count(path, now) for path in right), "files": len(right), "bytes": sum((copy.folder / path).stat().st_size for path in right),
        "sent": sent, "withdrawn": gone, "old_deleted": old, "waiting": sum(len(one.recordings) for one in index.mine if one.account not in index.out) - settled,
    }
    say("dataset", in_step=not kept_back, **more)
    if kept_back:
        say("dataset_held", rows=kept_back, why="more is gone from the index than people delete in a day, so it stays until somebody looked")


#: What the index said in this process's run, from its listing until its end.
_said: tuple | None = None


def listed(mine: list[Recorder], there: set[tuple[str, str]], standing: set[tuple[str, str]], torn: set[tuple[str, str]]) -> None:
    """What `run` tells once it has listed everything: see Index."""
    global _said
    _said = mine, there, standing, torn


def keep(say, state: State, left_out) -> None:
    """What `run` calls once every soundclock is published. Whatever goes wrong here, the run goes on."""
    if not os.environ.get("HF_TOKEN"):
        # No line in the log: it is the same every day.
        return status.heard("dataset_off", {"why": "there is no HF_TOKEN in job.env"})
    try:
        # A run may take hours, and a community may have been left out meanwhile.
        send(state, status.folder_of(), Index(*_said, left_out()), hub.Hub(os.environ["HF_TOKEN"]), say)
    except hub.NotPrivate as error:
        say("dataset_refused", why=str(error))
    except hub.Failed as error:
        say("dataset_failed", why=str(error))
    except Exception as error:
        # Its words may hold an address or an account.
        say("dataset_failed", why=type(error).__name__)


def restore(state: State, there: hub.Hub) -> dict[str, int]:
    """Into state/, whatever the dataset has and it does not."""
    listing, came = there.read(), collections.Counter(restored=0, known=0, unread_files=0)
    for path in sorted(path for path in listing.files if path.startswith("data/")):
        rows = unpacked(there.fetch(path, listing)) if listing.whole(path) else []
        if not rows or path_of(path.split("/")[1], rows) != path:
            came["unread_files"] += 1
            continue
        with state.db:
            for row in rows:
                came["restored" if take(state, row) else "known"] += 1
    return dict(came)


def check(there: hub.Hub) -> dict[str, object]:
    """Whether this token can do on this dataset all that a run asks of it: write a file, replace it, and have the Hub forget
    both for good. The file is ten thousand random bytes under check/, and is gone afterwards."""
    who = (there.ask("asking whose token it is", there.api.whoami).get("auth") or {}).get("accessToken") or {}
    listing = there.read()
    right = {path for path in listing.files if path.startswith("data/")}
    if not all(map(listing.whole, right)):
        raise hub.Failed("a file of the dataset cannot be read back: a run sends it again")
    path, contents = "check/try.parquet", [os.urandom(10_000), os.urandom(10_000)]
    version = listing.version
    for data in contents:
        version = there.write(version, {path: data}, [])
        now = there.until(lambda one: one.whole(path), "the Hub keeps the file inside git, where it cannot be deleted for good")
    if there.fetch(path, now) != contents[1]:
        raise hub.Failed("the Hub gave another file")
    there.write(version, {}, [path])
    now, old = there.forget(right)
    if {hub.sha256(data) for data in contents} & set(now.kept):
        raise hub.Failed("the Hub still has a file that it was asked to delete")
    fine = who.get("fineGrained") or {}
    reaches = {(one.get("entity") or {}).get("name") for one in fine.get("scoped") or [] if one.get("permissions")}
    only = who.get("role") == "fineGrained" and reaches == {there.name} and not fine.get("global")
    return {"private": True, "for_this_dataset_only": only, "deleted_for_good": old, "files": len(right)}


def main(asked: list[str]) -> int:
    from .run import say

    if asked not in (["check"], ["restore"]):
        print(__doc__)
        return 2
    folder = status.folder_of()
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / "lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            say("already_running")
            return 1
        try:
            there = hub.Hub(os.environ.get("HF_TOKEN") or "")
            say("dataset_checked" if asked == ["check"] else "dataset_restored", **(check(there) if asked == ["check"] else restore(State(folder / "soundclocks.sqlite"), there)))
            return 0
        except (hub.NotPrivate, hub.Failed) as error:
            say("dataset_refused" if isinstance(error, hub.NotPrivate) else "dataset_failed", why=str(error))
            return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
