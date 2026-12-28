"""The first run over every recorder, with what BirdNET 3.0 already named on 24 and 25 December 2026 (113,646 recordings, from
the lab's run of the same model, in earlier/out). Its files are fetched again for their loudness, which that run did not keep.

    python first-run.py --now [--only <did>]     the arguments of soundclocks.run

What was named before is taken only for a file of the same length in bytes. That run kept the ten surest names of each three
seconds, so a trace of a voice could be lost behind ten others: a recording with many names at once is listened to again.
Compared with the job's own listening on 1,145 recordings and, file by file, on 313: the same voices, and each species at the same second and score.
"""
import collections
import concurrent.futures
import csv
import glob
import json
import pathlib
import sys

from soundclocks import listen, run, sound, web
from soundclocks.state import Settled

OUT = pathlib.Path(__file__).with_name("earlier") / "out"
CROWDED = 5


def earlier() -> dict[str, tuple[int, bool, tuple]]:
    """Each recording's length in bytes, whether a voice may be in it, and what was named, by account and key."""
    size = {x["k"]: x["got"] for f in glob.glob(f"{OUT}/*.status.json") for x in json.load(open(f)) if x["status"] == "ok" and x.get("got") and x.get("sec")}
    rows, at_once = collections.defaultdict(list), collections.Counter()
    for f in glob.glob(f"{OUT}/*.csv"):
        for key, start, _, label, score in csv.reader(open(f, encoding="utf-8")):
            rows[key].append((0, float(start), label, float(score)))
            at_once[key, start] += 1
    crowded = {key for (key, _), count in at_once.items() if count >= CROWDED}
    return {key: (size[key], *listen.gathered(rows[key], 1)[0]) for key in size if key not in crowded}


#: Filled below and not here: the model's own processes read this file again.
KNOWN: dict[str, tuple[int, bool, tuple]] = {}
used = collections.Counter()


def fetch(one):
    try:
        data = web.recording(one.url)
        samples, rate = sound.read_wav(data)
        loudness = sound.loudness(samples, rate)
    except web.Failed as error:
        return one, None, None, str(error)
    except (web.Gone, sound.Unreadable) as error:
        return one, None, Settled(why=str(error)), ""
    known = KNOWN.get(f"{one.content.split()[0].removeprefix('did:plc:')[:6]}_{one.key}")
    if known and known[0] == len(data):
        used["earlier"] += 1
        return one, None, Settled(tuple(loudness), rate, known[1], known[2]), ""
    used["listened"] += 1
    return one, (samples, rate, loudness), None, ""


def batches(todo, threads):
    """As the job's own, but a batch is full with what is settled too, so that it is soon on the disk."""
    waiting = list(todo)
    with concurrent.futures.ThreadPoolExecutor(threads) as pool:
        while waiting:
            batch, size, found, missed = [], 0, {}, {}
            while waiting and len(batch) + len(found) + len(missed) < run.BATCH and size < run.BATCH_BYTES:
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


if __name__ == "__main__":
    run.fetch, run.batches = fetch, batches
    KNOWN.update(earlier())
    run.say("earlier", recordings=len(KNOWN))
    code = run.main()
    run.say("came_from", **used)
    sys.exit(code)
