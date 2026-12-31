"""The app's table (gainforest-app, supabase/old-app/20261231120000_site_facts.sql), with the service key. The key reads and writes
every table of that database, so it stays in job.env, and nothing here prints an answer of the database."""
import dataclasses
import json
import os
import urllib.parse

from . import web


class LeftOut(Exception):
    """The community is left out: nothing of it is published."""


@dataclasses.dataclass(frozen=True)
class Held:
    boundary: str
    pipeline: str
    #: Whether every layer could be read when it was made.
    whole: bool
    clips: tuple[str, ...]


def names_of(row: dict) -> set[str]:
    return {f"{kind} {one['name']}" for kind in ("facts", "layers") for one in row[kind]}


class Tables:
    def __init__(self) -> None:
        self.origin, self.key = os.environ["SUPABASE_URL"].rstrip("/"), os.environ["SUPABASE_SERVICE_ROLE_KEY"]

    def call(self, path: str, body: object = None, method: str | None = None) -> object:
        got = web.ask(f"{self.origin}/rest/v1/{path}", body, {"apikey": self.key, "authorization": f"Bearer {self.key}"}, method, tries=4)
        return json.loads(got) if got else None

    def rows(self, path: str) -> list[dict]:
        found: list[dict] = []
        while True:
            page = self.call(f"{path}&limit=1000&offset={len(found)}")
            found += page
            if len(page) < 1000:
                return found

    def left_out(self) -> set[str]:
        return {row["account"] for row in self.rows("site_facts_left_out?select=account&order=account")}

    def held(self) -> dict[tuple[str, str], Held]:
        rows = self.rows("site_facts?select=account,site,boundary,pipeline,whole,clips&order=account,site")
        return {(row["account"], row["site"]): Held(row["boundary"], row["pipeline"], row["whole"], tuple(row["clips"])) for row in rows}

    def named(self, account: str, site: str) -> set[str]:
        """The facts and the layers that are up of one site, by name."""
        rows = self.rows(f"site_facts?{urllib.parse.urlencode({'account': f'eq.{account}', 'site': f'eq.{site}'})}&select=facts,layers&order=account")
        return names_of(rows[0]) if rows else set()

    def publish(self, account: str, site: str, row: dict) -> None:
        try:
            self.call("rpc/site_facts_publish", {"p_account": account, "p_site": site, "p_row": row})
        except web.Failed:
            # The database's own words may name an account, so why it refused is found out by asking.
            if account in self.left_out():
                raise LeftOut from None
            raise

    def take_down(self, account: str, site: str) -> None:
        self.call(f"site_facts?{urllib.parse.urlencode({'account': f'eq.{account}', 'site': f'eq.{site}'})}", method="DELETE")
