"""What there is to work on: every site with a boundary from the public index, and which of them the app shows."""
import base64
import concurrent.futures
import dataclasses
import fnmatch
import hashlib
import json
import time
import urllib.parse

from . import web

INDEX = "https://api-hi.gainforest.app/graphql"
#: Whether the app shows an account and its sites is asked of the app itself, so its rules have one home.
SHOWN = "https://www.gainforest.app/api/map/sites?account="
DIRECTORY = "https://plc.directory/"
KIND = "app.certified.location"
#: The account servers a file is fetched from, as the app has them (src/lib/hosts.ts): anyone can write a record that names another.
SERVERS = ("certified.one", "climateai.org", "gainforest.id", "bsky.social", "*.host.bsky.network")
#: certified.one refuses more than a few at once.
TOGETHER = 4
PAUSE = 10
#: The app reads no longer boundary file (src/data/map/files.ts).
MOST_BYTES = 2_000_000
#: How the address of a plain file begins, in bytes: after it comes the SHA-256 of what is in it.
PLAIN = b"\x01\x55\x12\x20"


class Elsewhere(web.Gone):
    """An account on a server the app does not read, so it shows none of its sites."""


@dataclasses.dataclass(frozen=True)
class Site:
    account: str
    key: str
    #: The content id of its boundary's file, or for one written in the record a hash of the text, as the app names it.
    boundary: str
    #: The boundary, where the record itself holds it.
    text: str | None = None


def page_of(question: dict, tries: int = 6) -> dict:
    why = ""
    for turn in range(tries):
        time.sleep(PAUSE * turn)
        try:
            answer = json.loads(web.ask(INDEX, question))
            page = (answer.get("data") or {}).get("page")
            if page and not answer.get("errors"):
                return page
            why = str((answer.get("errors") or [{}])[0].get("message", "no answer to the question"))
        except (web.Failed, web.Gone, ValueError) as error:
            why = str(error)
    raise web.Failed(f"the index: {why}")


def records() -> list[dict]:
    """Every location record. Fails when the index gives fewer than it says it has, since a site missing from the list is taken for deleted."""
    query = """query($after:String){page:records(collection:"%s",first:1000,after:$after){totalCount pageInfo{hasNextPage endCursor} edges{node{uri value}}}}""" % KIND
    found: dict[str, dict] = {}
    after = None
    while True:
        page = page_of({"query": query, "variables": {"after": after}})
        found.update((edge["node"]["uri"], edge["node"]) for edge in page["edges"])
        if not page["pageInfo"]["hasNextPage"]:
            if len(found) < page["totalCount"]:
                raise web.Failed(f"the index gave {len(found)} of {page['totalCount']} sites")
            return list(found.values())
        after = page["pageInfo"]["endCursor"]


def site_of(record: dict) -> Site | None:
    """A record as a site that may have an area, or None for one that says it is a point, or is written in no way the app reads."""
    account, _, key = record["uri"].removeprefix("at://").partition(f"/{KIND}/")
    value = record["value"] if isinstance(record["value"], dict) else {}
    location = value.get("location")
    if not isinstance(location, dict) or value.get("locationType") == "coordinate-decimal":
        return None
    text = location.get("string")
    if isinstance(text, str):
        return Site(account, key, f"text:{hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()}", text)
    ref = location["blob"].get("ref") if isinstance(location.get("blob"), dict) else None
    link = ref.get("$link") if isinstance(ref, dict) else ref
    return Site(account, key, link) if isinstance(link, str) else None


def server_of(account: str) -> str:
    try:
        services = json.loads(web.ask(DIRECTORY + urllib.parse.quote(account))).get("service") or []
    except ValueError:
        raise web.Failed("the directory") from None
    server = next((str(one.get("serviceEndpoint")) for one in services if one.get("id") == "#atproto_pds"), "")
    at = urllib.parse.urlsplit(server)
    if at.scheme != "https" or not any(fnmatch.fnmatchcase(at.netloc, one) for one in SERVERS):
        raise Elsewhere("on no server of ours")
    return f"https://{at.netloc}"


def is_of(address: str, body: bytes) -> bool:
    """Whether a file is the one its address names. So an error page or half a file is never taken for a boundary, whatever
    its server says. Where the address is of another kind than a plain file's, which none here is, it cannot be told."""
    try:
        said = base64.b32decode(address[1:].upper() + "=" * (-(len(address) - 1) % 8))
    except ValueError:
        return True
    return not (address.startswith("b") and said.startswith(PLAIN)) or said[len(PLAIN):] == hashlib.sha256(body).digest()


def boundary_of(site: Site) -> str:
    """The text of a site's boundary."""
    if site.text is not None:
        return site.text
    asked = urllib.parse.urlencode({"did": site.account, "cid": site.boundary})
    try:
        body = web.ask(f"{server_of(site.account)}/xrpc/com.atproto.sync.getBlob?{asked}", tries=6, wait=8, most=MOST_BYTES)
    except web.Failed as error:
        # An account server says 400 of a file it has not.
        raise (web.Gone if str(error) == "HTTP 400" else web.Failed)(str(error)) from None
    if not is_of(site.boundary, body):
        raise web.Failed("not the file its address names")
    return body.decode("utf-8", "replace")


def shown_of(account: str) -> set[str] | None:
    """The keys of the sites the app shows of an account now, none for an account it does not show. None when it could not say."""
    try:
        answer = json.loads(web.ask(SHOWN + urllib.parse.quote(account)))
        return {feature["properties"]["site"] for feature in answer["features"]}
    except web.TooLarge:
        return None
    except web.Gone:
        return set()
    except (web.Failed, ValueError, KeyError, TypeError):
        return None


def shown(accounts: set[str]) -> dict[str, set[str] | None]:
    with concurrent.futures.ThreadPoolExecutor(TOGETHER) as pool:
        return dict(zip(sorted(accounts), pool.map(shown_of, sorted(accounts)), strict=True))

