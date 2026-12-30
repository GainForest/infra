"""How the job stands, in counts: never an account, a recorder, a place or a species. For whoever starts it from elsewhere.

    python -m soundclocks.status      one line of JSON; changes nothing

A run writes last.json in the state folder while it goes. `run` calls `follow` once it holds the lock, and passes on each
line of its log: what is kept of a line is listed here, so a line that names somebody gives its count and nothing else.
"""
import contextlib
import datetime
import json
import os
import pathlib
import subprocess
import sys

FILE = "last.json"
#: The numbers kept of a line of the log, by its event.
KEPT = {
    "listed": ("recorders", "recordings", "new"),
    "done": ("day", "whole", "minutes"),
    "dataset": ("in_step", "rows", "files", "bytes", "sent", "withdrawn", "old_deleted", "waiting"),
    "dataset_held": ("rows",),
}

_folder: pathlib.Path | None = None
_now: dict = {}


def moment() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def folder_of() -> pathlib.Path:
    return pathlib.Path(os.environ.get("SOUNDCLOCKS_STATE", "state"))


def read(folder: pathlib.Path) -> dict:
    try:
        return json.loads((folder / FILE).read_text())
    except (FileNotFoundError, ValueError):
        return {}


def write(folder: pathlib.Path, value: dict) -> None:
    part = folder / f"{FILE}.part"
    part.write_text(json.dumps(value, indent=1) + "\n")
    part.replace(folder / FILE)


def follow(folder: pathlib.Path) -> None:
    global _folder, _now
    _folder = folder
    _now = {"pid": os.getpid(), "began": moment(), "ended": None, "how": None, "worked": 0, "published": 0, "not_published": 0, "waits": {"recorders": 0, "recordings": 0}}


def heard(event: str, more: dict) -> None:
    """One line of the log, as `run.say` writes it."""
    if _folder is None:
        return
    found = {name: more[name] for name in KEPT.get(event, ()) if name in more}
    held = read(_folder)
    if event == "worked":
        _now["worked"] += more["recordings"]
    elif event == "waits":
        _now["waits"] = {"recorders": _now["waits"]["recorders"] + 1, "recordings": _now["waits"]["recordings"] + more["not_fetched"]}
    elif event in ("published", "not_published"):
        _now[event] += 1
    elif event in ("done", "failed"):
        _now.update(found, ended=moment(), how=event)
        if event == "done":
            held["reached"] = {"began": _now["began"], "ended": _now["ended"], "day": found.get("day") or _now["began"][:10], "whole": more["whole"]}
    elif event in ("began", "listed"):
        _now.update(found)
    elif event == "dataset":
        held["dataset"] = {"at": moment(), **found}
    elif event in ("dataset_failed", "dataset_refused", "dataset_held", "dataset_off"):
        was = held.get("dataset") or {}
        # `why` is one of this job's own sentences, and holds what was asked and a number.
        held["dataset"] = {**was, "at": moment(), "in_step": False, "problem": more.get("why", ""), "in_step_at": was.get("at") if was.get("in_step") else was.get("in_step_at"), **({"held": found["rows"]} if found else {})}
    else:
        return
    # A note about the run is never worth the run.
    with contextlib.suppress(OSError):
        write(_folder, {**held, "run": _now})


def alive(pid: int) -> bool:
    """Whether that process is a run still. The number alone may be another process's by now."""
    shown = subprocess.run(["ps", "-o", "command=", "-p", str(pid)], capture_output=True, text=True)
    return "soundclocks" in shown.stdout or "first-run" in shown.stdout


def status(folder: pathlib.Path) -> dict:
    held = read(folder)
    run = held.get("run") or None
    running = bool(run and not run["ended"] and alive(run["pid"]))
    if run and not run["ended"] and not running:
        # It may have reached its end since the note was read: only a note that still says nothing means it was stopped.
        held = read(folder)
        run = held["run"] if held["run"]["ended"] else {**held["run"], "how": "stopped"}
    return {
        "ok": True,
        "at": moment(),
        "running": running,
        "done_today": (held.get("reached") or {}).get("day") == moment()[:10],
        "run": run and {name: value for name, value in run.items() if name != "pid"},
        "reached": held.get("reached"),
        "dataset": held.get("dataset"),
    }


if __name__ == "__main__":
    print(json.dumps(status(folder_of())))
    sys.exit(0)
