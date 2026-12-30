"""What there is to work on: every recorder with its recordings, from the public index. And the last round that closed,
which the tables have beside each soundclock and which decides nothing."""
import dataclasses
import datetime
import json
import time

from . import web

INDEX = "https://api-hi.gainforest.app/graphql"
CALENDAR = "https://www.gainforest.app/api/bioblitz/prizes"
#: How long after a round's end an upload still counts for it (gainforest-app, src/lib/bioblitz/calendar.ts).
GRACE = datetime.timedelta(hours=48)
#: How much longer to wait before each new try of a page, in seconds.
PAUSE = 10

RECORDINGS = "uri name accessUri createdAt deploymentRef metadata{recordedAt} blob{file{ref}}"
RECORDERS = "uri name decimalLatitude decimalLongitude"


@dataclasses.dataclass(frozen=True)
class Recording:
    key: str
    #: The account, and the content id of the smaller copy it keeps of the file: the same in two of its records of one file.
    content: str
    url: str
    file: str | None
    day: str
    minute: int


@dataclasses.dataclass(frozen=True)
class Recorder:
    account: str
    key: str
    title: str
    spot: tuple[float, float] | None
    recordings: tuple[Recording, ...]


def moment(text: str) -> datetime.datetime:
    at = datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))
    return at if at.tzinfo else at.replace(tzinfo=datetime.timezone.utc)


def closed_round(calendar: dict, now: datetime.datetime) -> int | None:
    """The last round whose end and grace have both passed."""
    return max((one["id"] for one in calendar["rounds"] if moment(one["end"]) + GRACE < now), default=None)


def page_of(question: dict, tries: int = 6) -> dict:
    """One page of the index. It answers with HTTP 400 both when it is busy and gives up, which is asked again, and when one
    record of the page lacks a field it should have, which comes with the page: that record then has nothing there."""
    why = ""
    for turn in range(tries):
        time.sleep(PAUSE * turn)
        try:
            answer = json.loads(web.ask(INDEX, question, take=(400,)))
        except (web.Failed, ValueError) as error:
            why = str(error)
            continue
        errors = answer.get("errors") or []
        page = (answer.get("data") or {}).get("x")
        if page and all((error.get("path") or [])[:2] == ["x", "edges"] for error in errors):
            return page
        why = errors[0].get("message", "") if errors else "no answer to the question"
    raise web.Failed(f"the index: {why}")


def every(kind: str, fields: str) -> tuple[list[dict], int]:
    """Every record of a kind, and how many the index has and cannot give: a record that lacks a field it must have comes as
    nothing. Anyone can write one, so it stops no run, and it is not taken for deleted either. Fails when the index gives
    fewer than it says it has."""
    # Asked once: counting them all takes the index longer than a page does.
    total = page_of({"query": "{x:%s(first:1){totalCount}}" % kind})["totalCount"]
    query = "query($after:String){x:%s(first:1000,after:$after){pageInfo{hasNextPage endCursor} edges{node{%s}}}}" % (kind, fields)
    found: dict[str, dict] = {}
    unread, after = 0, None
    while True:
        page = page_of({"query": query, "variables": {"after": after}})
        nodes = [(edge or {}).get("node") for edge in page["edges"]]
        found.update((node["uri"], node) for node in nodes if node)
        unread += sum(not node for node in nodes)
        if not page["pageInfo"]["hasNextPage"]:
            # One deleted while the pages are read stops the run too: the next, an hour later, reads them again.
            if len(found) + unread < total:
                raise web.Failed(f"the index gave {len(found) + unread} of {total} {kind}")
            return list(found.values()), unread
        after = page["pageInfo"]["endCursor"]


def standing(records: list[dict], unread: int, kind: str) -> set[str]:
    """The addresses of every record of a kind there is, also of those the index could not give whole."""
    if unread:
        records, still = every(kind, "uri")
        if still:
            raise web.Failed(f"the index has {still} {kind} it cannot even name")
    return {row["uri"] for row in records}


def spot_of(row: dict) -> tuple[float, float] | None:
    try:
        spot = (float(row["decimalLatitude"]), float(row["decimalLongitude"]))
    except (TypeError, ValueError):
        return None
    # 0, 0 is what a form writes when nobody said where.
    return spot if spot != (0, 0) and abs(spot[0]) <= 90 and abs(spot[1]) <= 180 else None


def parts(uri: str) -> tuple[str, str]:
    """The account an address names, and its key."""
    did, _, rest = uri.removeprefix("at://").partition("/")
    return did, rest.rpartition("/")[2]


def content_of(row: dict) -> str | None:
    return ((row["blob"] or {}).get("file") or {}).get("ref")


def made_at(row: dict) -> datetime.datetime | None:
    try:
        return moment(row["metadata"]["recordedAt"]).astimezone(datetime.timezone.utc)
    except (TypeError, KeyError, ValueError, AttributeError):
        return None


def recorders(deployments: list[dict], records: list[dict]) -> list[Recorder]:
    """Every recorder with a recording that can be fetched, each file once.

    An upload under a file name used before took the earlier file's place in the store, while the earlier record still
    names it. So the file at an address is the newest record's, and an older record with another content id is left out.
    That is told for each account by itself: anyone can write a record that names somebody else's file.
    """
    newest: dict[tuple[str, str], dict] = {}
    for row in records:
        at = (parts(row["uri"])[0], row["accessUri"])
        if at[1] and (at not in newest or row["createdAt"] > newest[at]["createdAt"]):
            newest[at] = row
    held: dict[str, dict[str, Recording]] = {}
    for row in sorted(records, key=lambda one: (one["createdAt"], one["uri"])):
        url, content, recorder, at = row["accessUri"], content_of(row), row["deploymentRef"], made_at(row)
        if not url or not content or not recorder or at is None:
            continue
        account = parts(row["uri"])[0]
        if content_of(newest[(account, url)]) != content or parts(recorder)[0] != account:
            continue
        name = (row["name"] or "").strip()[:300] or None
        # What a recording came to is kept under its account too: anyone can write a record with somebody else's content id and
        # a bad address, and that must decide nothing about the recording it names.
        one = Recording(parts(row["uri"])[1], f"{account} {content}", url, name, at.date().isoformat(), at.hour * 60 + at.minute)
        held.setdefault(recorder, {}).setdefault(content, one)
    found = []
    for row in deployments:
        account, key = parts(row["uri"])
        if row["uri"] in held:
            recordings = sorted(held[row["uri"]].values(), key=lambda one: one.key)
            found.append(Recorder(account, key, (row["name"] or "").strip()[:256], spot_of(row), tuple(recordings)))
    return found
