"""Works out the map facts of every site the app shows, and cuts its layers. See README.md."""
import argparse
import collections
import concurrent.futures
import dataclasses
import datetime
import fcntl
import json
import os
import pathlib
import sys
import time

from . import apart, clips, look, web, work
from .catalogue import LAYERS
from .clips import PIPELINE, folder_of
from .look import Site
from .outline import area_in, hectares, with_margin
from .tables import Held, LeftOut, Tables, names_of

#: How many layers of a site are read at once.
THREADS = 4
#: A clip no row names is one a run put up and never published. One this young may be about to be.
ORPHAN = datetime.timedelta(days=1)
#: More than this part of all that is up, gone at once, is taken for a fault of whoever was asked.
MOST_GONE, FEW = 0.5, 10


def now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def say(what: str, **more: object) -> None:
    print(json.dumps({"at": now().isoformat(timespec="seconds"), "what": what, **more}), flush=True)


def kind_of(error: Exception) -> str:
    """What went wrong, for the log. Our own errors say it in words of ours. Of any other only its kind is told: its words may name anything."""
    return str(error) if isinstance(error, web.Failed | web.Gone | apart.Broken) else type(error).__name__


class Kept:
    """What is written down for the next run, in one file. A run that is stopped while it writes leaves the file as it was, and
    one that cannot be read is begun anew: all of it can be worked out again."""

    def __init__(self, path: pathlib.Path) -> None:
        self.path = path
        self.held: dict[str, str] = {}
        try:
            read = json.loads(path.read_text())
            if not isinstance(read, dict) or not all(isinstance(one, str) for one in read.values()):
                raise ValueError
            self.held = read
        except FileNotFoundError:
            pass
        except (ValueError, OSError, RecursionError):
            say("begun_anew", file=path.name)

    def write(self) -> None:
        beside = self.path.with_suffix(".new")
        beside.write_text(json.dumps(self.held))
        os.replace(beside, self.path)


class Known(Kept):
    """Which boundaries hold an area and why the others do not, so no file is fetched twice to find out: a file never changes under its address."""

    def learn(self, sites: list[Site]) -> None:
        """Looks at the boundaries not seen before. One that could not be had or looked at is told of, and asked for again by the next run."""
        # Two accounts may hold the same boundary, and one of them may no longer have the file: then the other is asked.
        new: dict[str, list[Site]] = collections.defaultdict(list)
        for one in sites:
            if one.boundary not in self.held:
                new[one.boundary].append(one)
        looker = apart.Looker()

        def look_at(having: list[Site]) -> str | None:
            for site in having:
                try:
                    return looker.why(look.boundary_of(site))
                except web.TooLarge:
                    return "too large a file"
                # Some twenty are of test accounts, on servers the app does not read. No run needs to say so of each.
                except look.Elsewhere:
                    pass
                # Whatever one account wrote, the others go on.
                except Exception as error:
                    say("not_looked_at", account=site.account, site=site.key, why=kind_of(error))
            return None

        try:
            with concurrent.futures.ThreadPoolExecutor(look.TOGETHER) as pool:
                for n, (boundary, why) in enumerate(zip(new, pool.map(look_at, new.values()), strict=True), 1):
                    if why is not None:
                        self.held[boundary] = why
                    if n % 50 == 0 or n == len(new):
                        self.write()
        finally:
            looker.end()

    def unsettled(self, site: Site) -> bool:
        """Whether it is not known yet if the site has an area."""
        return site.boundary not in self.held

    def usable(self, site: Site) -> bool:
        return self.held.get(site.boundary) == ""


def row_of(site: Site, store, listed_at: str) -> dict:
    """Everything one site comes to, its clips put in the store first: a row never names a clip that is not there."""
    area = area_in(look.boundary_of(site))
    # The box the drawn layers are in, so whoever draws them asks for no more and no less.
    box = [round(edge, 6) for edge in with_margin(area).bounds]

    def one(layer) -> work.Made | None:
        try:
            return work.of(layer, area)
        # A map that cannot be read, or not worked with here, costs the site this one fact and no other.
        except Exception as error:
            return say("unread", account=site.account, site=site.key, layer=layer.name, why=kind_of(error))

    with concurrent.futures.ThreadPoolExecutor(THREADS) as pool:
        made = dict(zip(LAYERS, pool.map(one, LAYERS), strict=True))
    day = listed_at[:10]
    facts, layers, keys = [], [], []
    for layer, came in made.items():
        source = {**dataclasses.asdict(layer.source), "read": day}
        if came and came.fact:
            facts.append({**came.fact, "source": source})
        if came and came.clip:
            keys.append(f"{folder_of(site.account, site.key, site.boundary)}/{layer.name}.tif")
            layers.append({"name": layer.name, "clip": store.put(keys[-1], came.clip), "box": box, "legend": came.legend, "source": source})
    return {
        "boundary": site.boundary, "pipeline": PIPELINE, "whole": all(came is not None for came in made.values()),
        "hectares": round(hectares(area), 2), "facts": facts, "layers": layers, "clips": keys, "listed_at": listed_at,
    }


def gone_of(held: dict[tuple[str, str], Held], there: set[tuple[str, str]], shown: dict[str, set[str] | None]) -> set[tuple[str, str]]:
    """What is up of a site that was deleted, has no area any more, or that the app no longer shows. Where the app could not say, it stays."""
    return {(account, key) for account, key in held if (account, key) not in there or (shown.get(account) is not None and key not in shown[account])}


class Doomed(Kept):
    """The clips that have to go, each written down before it is deleted, and struck out once it is. So a store that does not
    answer leaves none of them up for good, whoever it was of: every run tries what is left again."""

    def add(self, keys: list[str]) -> None:
        if keys:
            self.held |= dict.fromkeys(keys, "")
            self.write()

    def spare(self, site: Site) -> None:
        """A site's clips are about to be put up again under the same names."""
        folder = folder_of(site.account, site.key, site.boundary)
        kept = {key: why for key, why in self.held.items() if not key.startswith(f"{folder}/")}
        if len(kept) != len(self.held):
            self.held = kept
            self.write()

    def clear(self, store, keys: list[str] | None = None) -> bool:
        """Deletes these, or all that is written down. Gives whether all of them are gone."""
        why, left = "", 0
        asked = [key for key in (self.held if keys is None else keys) if key in self.held]
        for key in asked:
            try:
                store.delete(key)
                del self.held[key]
            except Exception as error:
                why, left = kind_of(error), left + 1
        if left < len(asked):
            self.write()
        if left:
            say("clips_left", clips=left, why=why)
        return left == 0


def take_down(gone: set[tuple[str, str]], held: dict[tuple[str, str], Held], tables: Tables, store, doomed: Doomed, anyway: bool) -> bool:
    """The row first, then its clips, so no page asks for a clip that is gone. Gives whether all that is gone was taken down."""
    if len(gone) > max(FEW, len(held) * MOST_GONE) and not anyway:
        say("not_taken_down", gone=len(gone), held=len(held))
        return False
    whole = True
    for account, key in sorted(gone):
        at = {"account": account, "site": key}
        try:
            tables.take_down(account, key)
        except Exception as error:
            say("still_up", **at, why=kind_of(error))
            whole = False
            continue
        say("taken_down", **at)
        doomed.add(list(held[account, key].clips))
        doomed.clear(store, list(held[account, key].clips))
    return whole


def sweep(tables: Tables, store, doomed: Doomed) -> bool:
    """Writes down the clips no row names: of a run that stopped before it published, or a community that was left out."""
    try:
        clips_up = store.held()
        named = {key for one in tables.held().values() for key in one.clips}
    except Exception as error:
        say("not_swept", why=kind_of(error))
        return False
    alone = [key for key, since in clips_up.items() if key not in named and now() - since > ORPHAN]
    doomed.add(alone)
    if alone:
        say("swept", clips=len(alone))
    return True


def do(site: Site, up: Held | None, tables: Tables, store, doomed: Doomed, listed_at: str) -> bool:
    """Works out one site and publishes it. Gives whether nothing of it is left for the next run. Whatever goes wrong with one site
    is told of, and the others go on."""
    at = {"account": site.account, "site": site.key}
    try:
        doomed.spare(site)
        row = row_of(site, store, listed_at)
        # What is up of the same boundary gives way to a part only where that part has all of it and more.
        if not row["whole"] and up is not None and up.boundary == site.boundary and up.pipeline == PIPELINE:
            if up.whole or not tables.named(site.account, site.key) < names_of(row):
                say("kept", **at)
                return False
        tables.publish(site.account, site.key, row)
    except LeftOut:
        say("left_out", **at)
        return True
    except Exception as error:
        say("waits", **at, why=kind_of(error))
        return False
    say("published", **at, whole=row["whole"], facts=len(row["facts"]), layers=len(row["layers"]))
    before = [key for key in (up.clips if up else ()) if key not in row["clips"]]
    doomed.add(before)
    doomed.clear(store, before)
    return row["whole"]


def go(args: argparse.Namespace, folder: pathlib.Path) -> int:
    began, listed_at = time.monotonic(), now().isoformat(timespec="seconds")
    sites = [site for site in map(look.site_of, look.records()) if site is not None and args.only in (None, site.account)]
    known = Known(folder / "boundaries.json")
    known.learn(sites)
    usable = {(one.account, one.key): one for one in sites if known.usable(one)}
    tables, store = (None, None) if args.plan else (Tables(), clips.store())
    held = {at: one for at, one in (tables.held() if tables else {}).items() if args.only in (None, at[0])}
    out = tables.left_out() if tables else set()
    not_known = [one for one in sites if known.unsettled(one)]
    shown = look.shown({account for account, _ in [*usable, *held]} | {one.account for one in not_known})
    # A site the app shows and whose boundary could not be had is left for the next run. One it does not show is nobody's loss.
    missed = sum(shown[one.account] is None or one.key in shown[one.account] for one in not_known if one.account not in out)
    mine = [site for (account, key), site in usable.items() if key in (shown[account] or ()) and account not in out]
    todo = [one for one in mine if (up := held.get((one.account, one.key))) is None or (up.boundary, up.pipeline, up.whole) != (one.boundary, PIPELINE, True)]
    unsaid = sum(one is None for one in shown.values())
    say("listed", sites=len(sites), with_an_area=len(usable), shown=len(mine), to_do=len(todo), held=len(held), not_looked_at=len(not_known), missed=missed, app_did_not_say=unsaid)
    if tables is None:
        return 0
    doomed = Doomed(folder / "to-delete.json")
    # A boundary that could not be had this time is still there.
    there = {(one.account, one.key) for one in sites if known.usable(one) or known.unsettled(one)}
    whole = take_down(gone_of(held, there, shown), held, tables, store, doomed, args.anyway) and missed == 0 and unsaid == 0
    for site in todo:
        whole = do(site, held.get((site.account, site.key)), tables, store, doomed, listed_at) and whole
    if args.only is None:
        whole = sweep(tables, store, doomed) and whole
    whole = doomed.clear(store) and whole
    say("done", whole=whole, minutes=round((time.monotonic() - began) / 60, 1))
    return 0 if whole else 1


def main() -> int:
    ask = argparse.ArgumentParser(description="Works out the map facts of every site the app shows.")
    ask.add_argument("--plan", action="store_true", help="say what a run would do, and publish nothing")
    ask.add_argument("--only", metavar="DID", help="one account alone")
    ask.add_argument("--anyway", action="store_true", help="take down what is gone even when it is most of what is up")
    args = ask.parse_args()
    folder = pathlib.Path(os.environ.get("SITE_FACTS_STATE", "state"))
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / "lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            say("already_running")
            return 0
        try:
            return go(args, folder)
        except (web.Failed, web.Gone) as error:
            say("failed", why=str(error))
            return 1


if __name__ == "__main__":
    sys.exit(main())
