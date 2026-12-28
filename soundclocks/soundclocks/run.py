"""The soundclock of every recorder, after each BioBlitz round.

    python -m soundclocks.run               one run: does nothing until another round has closed, its grace included
    python -m soundclocks.run --plan        says what a run would do, and fetches, writes and publishes nothing
    python -m soundclocks.run --now         a run whether or not a round has closed since the last
    python -m soundclocks.run --only <did>  one account alone, with --now or --plan

The rules are modelled in gainforest-app, spec/Soundclock.tla: no recording is worked out twice, a soundclock is published
whole, a community that is left out has none, and one that is up never loses recordings to a run that stopped or failed.
"""
import argparse
import concurrent.futures
import dataclasses
import datetime
import fcntl
import hashlib
import json
import os
import pathlib
import sys
import time

from . import hold_back, listen, look, photos, sound, web
from .look import Recorder, Recording
from .state import PIPELINE, Settled, State
from .tables import LeftOut, Refused, Tables

RECORDER, RECORDING = "appGainforestAcDeployment", "appGainforestAcAudio"
#: The most files, and bytes of sound, in one batch. Two are held in memory at once.
BATCH, BATCH_BYTES = 90, 700_000_000
#: The most of what is up that may be gone at once, a community that left whole counted as one. More is taken for a fault of the index.
MOST_GONE = 0.1


def now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def say(event: str, **more: object) -> None:
    print(json.dumps({"at": now().isoformat(timespec="seconds"), "event": event, **more}, ensure_ascii=False), flush=True)


def fetch(one: Recording) -> tuple[Recording, tuple | None, Settled | None, str]:
    """A recording's sound, rate and loudness; or what it came to without them; or why it could not be fetched this time."""
    try:
        samples, rate = sound.read_wav(web.recording(one.url))
        return one, (samples, rate, sound.loudness(samples, rate)), None, ""
    except web.Failed as error:
        return one, None, None, str(error)
    except (web.Gone, sound.Unreadable) as error:
        return one, None, Settled(why=str(error)), ""


def batches(todo: list[Recording], threads: int):
    """The recordings fetched, a batch at a time: those there is sound of, and what the others came to."""
    waiting = list(todo)
    with concurrent.futures.ThreadPoolExecutor(threads) as pool:
        while waiting:
            batch, size, found, missed = [], 0, {}, {}
            while waiting and len(batch) < BATCH and size < BATCH_BYTES:
                part, waiting = waiting[: threads * 2], waiting[threads * 2 :]
                for one, heard, settled, why in pool.map(fetch, part):
                    if heard:
                        batch.append((one, heard))
                        size += heard[0].nbytes
                    elif settled:
                        found[one.content] = settled
                    else:
                        missed[one.content] = why
            yield batch, found, missed, len(waiting)


def work(todo: list[Recording], state: State, ear, threads: int) -> None:
    """Works out some recordings a batch at a time, each on the disk before the next is listened to. The next is fetched meanwhile."""
    with concurrent.futures.ThreadPoolExecutor(1) as ahead:
        ready = batches(todo, threads)
        coming = ahead.submit(next, ready, None)
        while (got := coming.result()) is not None:
            batch, found, missed, left = got
            coming = ahead.submit(next, ready, None)
            names = ear.hear([(samples, rate) for _, (samples, rate, _) in batch]) if batch else []
            for (one, (_, rate, loudness)), (voice, heard) in zip(batch, names, strict=True):
                found[one.content] = Settled(tuple(loudness), rate, voice, heard)
            state.settle(found)
            for content, why in missed.items():
                state.missed(content, why, now().date().isoformat())
            say("worked", recordings=len(found), left=left)


def soundclock(recorder: Recorder, settled: dict[str, Settled], number: int, listed_at: str, ear, zone_of) -> tuple[dict, list[dict]] | None:
    """A recorder's recordings, or None where none of them can be drawn, each with every species named in it that is likely
    there: `listen.told` has which of them are published. Where nobody said where it stands nothing is named: neither its
    time zone nor which species are likely there is known."""
    kept = [(one, settled[one.content]) for one in recorder.recordings if settled[one.content].loudness]
    if not kept:
        return None
    spot = recorder.spot

    def names(came: Settled) -> list[list]:
        return [[*label.split("_", 1), score, second] for label, score, second in came.heard if ear.lives_near(spot, label)]

    rows = [
        {"recording": one.key, "file": one.file, "day": one.day, "minute": one.minute, "loudness": list(came.loudness), "voice": came.voice, "named": names(came) if spot else None}
        for one, came in kept
    ]
    head = {
        "title": recorder.title,
        "zone": zone_of(spot) if spot else None,
        "ceiling": max(48_000, *(came.rate for _, came in kept)) // 2,
        "model": listen.MODEL if spot else None,
        "cutoff": listen.CUTOFF if spot else None,
        "round": number,
        "listed_at": listed_at,
    }
    return head, rows


def digest_of(head: dict, rows: list[dict]) -> str:
    """The same for the same soundclock, whichever round it was made in."""
    lasting = {name: value for name, value in head.items() if name not in ("round", "listed_at")}
    return hashlib.sha256(json.dumps([lasting, rows], sort_keys=True).encode()).hexdigest()


def take_down(held: set[tuple[str, str]], there: set[tuple[str, str]], tables: Tables) -> None:
    """A recorder that was deleted, or whose recordings all were, has no soundclock. A community may leave with all of its
    own, however many. Many recorders or communities at once are a fault of the index and no wish: then all stay up, the log
    says so, and the run goes on, as stopping here would have it list everything again every hour. The next round's asks again.
    One taken down by mistake is back after the next run, with nothing worked out again."""
    gone = held - there
    left = {account for account, _ in gone} - {account for account, _ in there}
    if len(left) + sum(account not in left for account, _ in gone) > max(2, len(held) * MOST_GONE):
        return say("not_taken_down", gone=len(gone), held=len(held))
    for account, key in sorted(gone):
        tables.take_down(account, key)
        say("taken_down", account=account, recorder=key)


def add_photos(names: set[str], tables: Tables, state: State) -> None:
    """Photographs for the species that have none yet. What iNaturalist has none of is not asked about again."""
    without = set(json.loads(state.get("without photo") or "[]"))
    for latin in sorted(names - tables.pictured() - without):
        try:
            found = photos.find(latin)
        except (web.Failed, web.Gone, KeyError, IndexError, ValueError) as error:
            say("photo_failed", why=str(error))
            continue
        if found:
            tables.picture(found)
        else:
            without.add(latin)
            state.put("without photo", json.dumps(sorted(without)))


class Run:
    """One run over every recorder. `whole` is whether all there was is settled and published."""

    def __init__(self, state: State, tables: Tables, number: int, ear, zone_of, threads: int = 6, torn: set[tuple[str, str]] = frozenset(), held_back: hold_back.HoldBack | None = None):
        self.torn, self.held_back = torn, held_back or hold_back.HoldBack()
        self.state, self.tables, self.number, self.ear, self.zone_of, self.threads = state, tables, number, ear, zone_of, threads
        self.held, self.names, self.whole = tables.held(), set(), True
        #: Recorders with nothing left to draw, once every recording of theirs is settled.
        self.empty: set[tuple[str, str]] = set()

    def still_there(self, recorder: Recorder) -> list[dict]:
        """What is up of a recorder's recordings that are still there and the index could not give this time: they stay as they are."""
        at = (recorder.account, recorder.key)
        if at not in self.held or not any(account == recorder.account for account, _ in self.torn):
            return []
        kept = [row for row in self.tables.recordings(*at) if (recorder.account, row["recording"]) in self.torn]
        return kept if recorder.spot else [{**row, "named": None} for row in kept]

    def hold_now(self, recorder: Recorder, settled: dict[str, Settled], listed_at: str) -> None:
        """Takes the names that are held back off what is up, before anything new is listened to: a recording that cannot be
        fetched keeps the rest waiting for days, and a wish must not wait with it. No recording is lost by it."""
        at, held = (recorder.account, recorder.key), self.held_back.of(recorder.account)
        if at not in self.held or not self.held_back.wishes:
            return
        up = self.tables.recordings(*at)
        rows = [{**row, "named": row["named"] and [name for name in row["named"] if not held(name[0])]} for row in up]
        known = dataclasses.replace(recorder, recordings=tuple(one for one in recorder.recordings if one.content in settled))
        made = soundclock(known, settled, self.number, listed_at, self.ear, self.zone_of)
        if rows != up and made:
            self.publish(recorder, made[0], rows)

    def publish(self, recorder: Recorder, head: dict, rows: list[dict]) -> None:
        at = {"account": recorder.account, "recorder": recorder.key}
        try:
            self.tables.publish(recorder.account, recorder.key, head, rows)
        except LeftOut:
            return say("left_out", **at)
        except Refused as error:
            self.whole = False
            return say("not_published", **at, why=str(error))
        self.state.published(recorder.account, recorder.key, digest_of(head, rows))
        return say("published", **at, recordings=len(rows), named=recorder.spot is not None)

    def one(self, recorder: Recorder, listed_at: str) -> None:
        contents = [one.content for one in recorder.recordings]
        settled = self.state.of(contents)
        todo = [one for one in recorder.recordings if one.content not in settled]
        if todo:
            self.hold_now(recorder, settled, listed_at)
            work(todo, self.state, self.ear, self.threads)
            settled = self.state.of(contents)
        at = {"account": recorder.account, "recorder": recorder.key}
        if len(settled) < len(contents):
            self.whole = False
            return say("waits", **at, not_fetched=len(contents) - len(settled))
        made = soundclock(recorder, settled, self.number, listed_at, self.ear, self.zone_of)
        torn = self.still_there(recorder)
        if made is None and torn:
            return say("kept", **at, unread=len(torn))
        if made is None:
            self.empty.add((recorder.account, recorder.key))
            return say("nothing_to_draw", **at)
        head, rows = made[0], listen.told(made[1] + torn, self.held_back.of(recorder.account))
        self.names |= {name[0] for row in rows for name in row["named"] or []}
        if (recorder.account, recorder.key) in self.held and self.state.digest(recorder.account, recorder.key) == digest_of(head, rows):
            return None
        return self.publish(recorder, head, rows)


def listed(state: State, out: set[str], only: str | None) -> tuple[set[tuple[str, str]], list[Recorder], dict[str, int], set[tuple[str, str]]]:
    """The recorders that may have a soundclock, those this run is for, how many recordings each has that are new here, and the
    recordings the index has and could not give. Fewest first, so a long run shows something early."""
    deployments, unnamed = look.every(RECORDER, look.RECORDERS)
    records, unread = look.every(RECORDING, look.RECORDINGS)
    found = look.recorders(deployments, records)
    there = {(one.account, one.key) for one in found}
    if unnamed or unread:
        # One of what the index could not give may be a recorder's, or its last recording: whoever is still there keeps what is up.
        there |= {look.parts(uri) for uri in look.standing(deployments, unnamed, RECORDER)}
        say("unread", recorders=unnamed, recordings=unread)
    torn = {look.parts(uri) for uri in look.standing(records, unread, RECORDING) - {row["uri"] for row in records}} if unread else set()
    mine = [one for one in found if one.account not in out and only in (None, one.account)]
    new = {one.key: len(one.recordings) - len(state.of([each.content for each in one.recordings])) for one in mine}
    return there, sorted(mine, key=lambda one: new[one.key]), new, torn


def main() -> int:
    ask = argparse.ArgumentParser(description="Makes the soundclock of every recorder after each BioBlitz round.")
    ask.add_argument("--plan", action="store_true", help="say what a run would do, and do nothing")
    ask.add_argument("--now", action="store_true", help="run whether or not a round has closed since the last")
    ask.add_argument("--only", metavar="DID", help="one account alone")
    args = ask.parse_args()
    folder = pathlib.Path(os.environ.get("SOUNDCLOCKS_STATE", "state"))
    folder.mkdir(parents=True, exist_ok=True)
    lock = open(folder / "lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        say("already_running")
        return 0
    try:
        return go(args, State(folder / "soundclocks.sqlite"), hold_back.read(folder))
    except (web.Failed, web.Gone, Refused, hold_back.Unclear) as error:
        say("failed", why=str(error))
        return 1


def go(args: argparse.Namespace, state: State, held_back: hold_back.HoldBack) -> int:
    number = look.closed_round(json.loads(web.ask(look.CALENDAR)), now())
    if number is None or (not args.now and not args.plan and state.get("round") == str(number)):
        return 0
    tables = None if args.plan else Tables()
    began, listed_at = time.monotonic(), now().isoformat(timespec="seconds")
    there, mine, new, torn = listed(state, tables.left_out() if tables else set(), args.only)
    say("listed", round=number, recorders=len(mine), recordings=sum(len(one.recordings) for one in mine), new=sum(new.values()), without_a_place=sum(one.spot is None for one in mine), held_back=len(held_back.wishes))
    if tables is None:
        return 0

    def zone_of(spot: tuple[float, float]) -> str:
        from tzfpy import get_tz

        return get_tz(spot[1], spot[0])

    with listen.Ear(int(os.environ.get("SOUNDCLOCKS_WORKERS") or 5)) as ear:
        run = Run(state, tables, number, ear, zone_of, torn=torn, held_back=held_back)
        for recorder in mine:
            run.one(recorder, listed_at)
    if args.only is None:
        take_down(run.held, there - run.empty, tables)
    add_photos(run.names, tables, state)
    if run.whole and args.only is None:
        state.put("round", str(number))
    say("done", round=number, whole=run.whole, minutes=round((time.monotonic() - began) / 60, 1))
    return 0 if run.whole else 1


if __name__ == "__main__":
    sys.exit(main())
