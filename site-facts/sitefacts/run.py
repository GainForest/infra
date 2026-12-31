"""Works out the map facts of every site the app shows, and cuts its layers. See README.md."""
import argparse
import concurrent.futures
import dataclasses
import datetime
import fcntl
import json
import os
import pathlib
import sys
import time

from . import clips, look, web, work
from .catalogue import LAYERS
from .clips import PIPELINE, folder_of
from .look import Site
from .outline import Unusable, area_in, hectares
from .tables import Held, LeftOut, Tables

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


class Known:
    """Which boundaries hold an area and why the others do not, so no file is fetched twice to find out: a file never changes under its address."""

    def __init__(self, path: pathlib.Path) -> None:
        self.path = path
        self.why: dict[str, str] = json.loads(path.read_text()) if path.exists() else {}

    def learn(self, sites: list[Site]) -> int:
        """Looks at the boundaries not seen before. Gives how many could not be had this time."""
        new = list({one.boundary: one for one in sites if one.boundary not in self.why}.values())
        missed = 0

        def look_at(site: Site) -> str | None:
            try:
                area_in(look.boundary_of(site))
                return ""
            except Unusable as error:
                return str(error)
            except web.Gone as error:
                return f"not there: {error}"
            except web.Failed:
                return None

        with concurrent.futures.ThreadPoolExecutor(look.TOGETHER) as pool:
            for n, (site, why) in enumerate(zip(new, pool.map(look_at, new), strict=True), 1):
                if why is None:
                    missed += 1
                # A file that is not there may still be on its way, so it is asked for again.
                elif not why.startswith("not there"):
                    self.why[site.boundary] = why
                if n % 50 == 0 or n == len(new):
                    self.path.write_text(json.dumps(self.why))
        return missed

    def usable(self, site: Site) -> bool:
        return self.why.get(site.boundary) == ""


def row_of(site: Site, store, listed_at: str) -> dict:
    """Everything one site comes to, its clips put in the store first: a row never names a clip that is not there."""
    area = area_in(look.boundary_of(site))

    def one(layer) -> work.Made | None:
        try:
            return work.of(layer, area)
        except web.Failed as error:
            return say("unread", account=site.account, site=site.key, layer=layer.name, why=str(error))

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
            layers.append({"name": layer.name, "clip": store.put(keys[-1], came.clip), "legend": came.legend, "source": source})
    return {
        "boundary": site.boundary, "pipeline": PIPELINE, "whole": all(came is not None for came in made.values()),
        "hectares": round(hectares(area), 2), "facts": facts, "layers": layers, "clips": keys, "listed_at": listed_at,
    }


def gone_of(held: dict[tuple[str, str], Held], there: set[tuple[str, str]], shown: dict[str, set[str] | None]) -> set[tuple[str, str]]:
    """What is up of a site that was deleted, has no area any more, or that the app no longer shows. Where the app could not say, it stays."""
    return {(account, key) for account, key in held if (account, key) not in there or (shown.get(account) is not None and key not in shown[account])}


def take_down(gone: set[tuple[str, str]], held: dict[tuple[str, str], Held], tables: Tables, store, anyway: bool) -> bool:
    """The row first, then its clips, so no page asks for a clip that is gone. Gives whether all that is gone was taken down."""
    if len(gone) > max(FEW, len(held) * MOST_GONE) and not anyway:
        say("not_taken_down", gone=len(gone), held=len(held))
        return False
    for account, key in sorted(gone):
        tables.take_down(account, key)
        store.delete(list(held[account, key].clips))
        say("taken_down", account=account, site=key)
    return True


def sweep(tables: Tables, store) -> None:
    """Clips no row names: of a run that stopped before it published, or a community that was left out."""
    clips_up = store.held()
    named = {key for one in tables.held().values() for key in one.clips}
    alone = [key for key, since in clips_up.items() if key not in named and now() - since > ORPHAN]
    store.delete(alone)
    if alone:
        say("swept", clips=len(alone))


def do(site: Site, up: Held | None, tables: Tables, store, listed_at: str) -> bool:
    """Works out one site and publishes it. Gives whether nothing of it is left for the next run."""
    at = {"account": site.account, "site": site.key}
    try:
        row = row_of(site, store, listed_at)
        # What is up of the same boundary is no worse than a part.
        if not row["whole"] and up is not None and up.boundary == site.boundary and up.pipeline == PIPELINE:
            say("kept", **at)
            return False
        tables.publish(site.account, site.key, row)
    except LeftOut:
        say("left_out", **at)
        return True
    except (web.Failed, web.Gone, Unusable) as error:
        say("waits", **at, why=str(error))
        return False
    store.delete([key for key in (up.clips if up else ()) if key not in row["clips"]])
    say("published", **at, whole=row["whole"], facts=len(row["facts"]), layers=len(row["layers"]))
    return row["whole"]


def go(args: argparse.Namespace, folder: pathlib.Path) -> int:
    began, listed_at = time.monotonic(), now().isoformat(timespec="seconds")
    sites = [site for site in map(look.site_of, look.records()) if site is not None and args.only in (None, site.account)]
    known = Known(folder / "boundaries.json")
    missed = known.learn(sites)
    usable = {(one.account, one.key): one for one in sites if known.usable(one)}
    tables, store = (None, None) if args.plan else (Tables(), clips.store())
    held = {at: one for at, one in (tables.held() if tables else {}).items() if args.only in (None, at[0])}
    out = tables.left_out() if tables else set()
    shown = look.shown({account for account, _ in [*usable, *held]})
    mine = [site for (account, key), site in usable.items() if key in (shown[account] or ()) and account not in out]
    todo = [one for one in mine if (up := held.get((one.account, one.key))) is None or (up.boundary, up.pipeline, up.whole) != (one.boundary, PIPELINE, True)]
    unsaid = sum(one is None for one in shown.values())
    say("listed", sites=len(sites), with_an_area=len(usable), shown=len(mine), to_do=len(todo), held=len(held), not_fetched=missed, app_did_not_say=unsaid)
    if tables is None:
        return 0
    # A boundary that could not be had this time is still there.
    there = {(one.account, one.key) for one in sites if known.why.get(one.boundary, "") == ""}
    whole = take_down(gone_of(held, there, shown), held, tables, store, args.anyway) and missed == 0 and unsaid == 0
    for site in todo:
        whole = do(site, held.get((site.account, site.key)), tables, store, listed_at) and whole
    if args.only is None:
        sweep(tables, store)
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
