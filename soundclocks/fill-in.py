"""Once, for the recordings the first version of the job listened to: of those this machine kept only the species it
showed. This adds the others, so that `listen.told` decides about every recording alike. It publishes nothing: the
next run does (`python -m soundclocks.run --now`). Nothing of it is needed for a recording listened to since.

    python fill-in.py             from the lab's earlier run of the same model (first-run.py), without listening
    python fill-in.py --listen    and listens once more to those that run did not have

A recording is taken from the earlier run only where that run named the same species, of those kept, at the same score and
second. One that cannot be fetched any more stays as it is. It can be stopped and started again.
"""
import argparse
import collections
import csv
import fcntl
import glob
import json
import os
import pathlib
import sys

from soundclocks import listen, look, run
from soundclocks.state import Settled, State

OUT = pathlib.Path(__file__).with_name("earlier") / "out"
#: What the first version kept, if the model named it. Where the earlier run has one of these and the job does not, they differ.
KEPT = frozenset(line for line in pathlib.Path(__file__).with_name("first-names.txt").read_text(encoding="utf-8").splitlines() if not line.startswith("#"))


def key_of(one: look.Recording) -> str:
    """What the earlier run called a recording."""
    return f"{one.content.split()[0].removeprefix('did:plc:')[:6]}_{one.key}"


def earlier() -> dict[str, tuple]:
    """What the model named in each recording of the earlier run. That run kept the ten surest names of each three seconds, and
    reached ten twice in 1.1 million, with the tenth at 0.11 at most: none over the cut-off is missing."""
    rows = {x["k"]: [] for f in glob.glob(f"{OUT}/*.status.json") for x in json.load(open(f, encoding="utf-8")) if x["status"] == "ok" and x.get("sec")}
    for f in glob.glob(f"{OUT}/*.csv"):
        for key, start, _, label, score in csv.reader(open(f, encoding="utf-8")):
            if key in rows:
                rows[key].append((0, float(start), label, float(score)))
    return {key: listen.gathered(found, 1)[0][1] for key, found in rows.items()}


def filled(was: Settled, now: tuple) -> Settled | None:
    """A recording with every species of the earlier run, or None where that run does not agree with what was kept."""
    names = {name[0] for name in was.heard}
    if tuple(one for one in now if one[0] in names) != was.heard:
        return None
    if any(label not in names and label.partition("_")[0] in KEPT for label, _, _ in now):
        return None
    return Settled(was.loudness, was.rate, was.voice, now, was.why)


def from_earlier(todo: list[look.Recording], state: State, known: dict[str, tuple]) -> int:
    was, found = state.of([one.content for one in todo]), {}
    for one in todo:
        now = known.get(key_of(one))
        one_filled = None if now is None else filled(was[one.content], now)
        if one_filled:
            found[one.content] = one_filled
    state.settle(found)
    return len(found)


def by_listening(todo: list[look.Recording], state: State, ear, threads: int = 6) -> int:
    done = 0
    for batch, _, _, left in run.batches(todo, threads):
        names = ear.hear([(samples, rate) for _, (samples, rate, _) in batch]) if batch else []
        state.settle({one.content: Settled(tuple(loudness), rate, voice, heard) for (one, (_, rate, loudness)), (voice, heard) in zip(batch, names, strict=True)})
        done += len(batch)
        run.say("filled_in", recordings=done, left=left)
    return done


def missing(state: State) -> list[look.Recording]:
    """The recordings there are that were listened to before, and of which not every species was kept."""
    deployments, _ = look.every(run.RECORDER, look.RECORDERS)
    records, _ = look.every(run.RECORDING, look.RECORDINGS)
    every = {one.content: one for recorder in look.recorders(deployments, records) for one in recorder.recordings}
    settled = state.of(every)
    return [one for content, one in every.items() if content in settled and settled[content].loudness and not state.whole(content)]


def main() -> int:
    ask = argparse.ArgumentParser(description="Adds the species that the first version of the job did not keep.")
    ask.add_argument("--listen", action="store_true", help="listen again, once, to the recordings the earlier run did not have")
    args = ask.parse_args()
    folder = pathlib.Path(os.environ.get("SOUNDCLOCKS_STATE", "state"))
    lock = open(folder / "lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        run.say("already_running")
        return 1
    state = State(folder / "soundclocks.sqlite")
    todo = missing(state)
    came = collections.Counter(missing=len(todo), earlier=from_earlier(todo, state, earlier()))
    if args.listen:
        with listen.Ear(int(os.environ.get("SOUNDCLOCKS_WORKERS") or 5)) as ear:
            came["listened"] = by_listening([one for one in todo if not state.whole(one.content)], state, ear)
    run.say("filled", **came, left=sum(not state.whole(one.content) for one in todo))
    return 0


if __name__ == "__main__":
    sys.exit(main())
