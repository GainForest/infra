"""The app's tables (gainforest-app, supabase/old-app/20261226120000_soundclocks.sql), with the service key. The key reads and
writes every table of that database, so it stays in job.env, and nothing here prints an answer of the database."""
import json
import os
import urllib.parse

from . import web


class LeftOut(Exception):
    """The community is left out: nothing of it is published."""


class Refused(Exception):
    """The database would not take it."""


class Tables:
    def __init__(self) -> None:
        self.origin, self.key = os.environ["SUPABASE_URL"].rstrip("/"), os.environ["SUPABASE_SERVICE_ROLE_KEY"]

    def call(self, path: str, body: object = None, method: str | None = None, prefer: str = "") -> object:
        sent = {"apikey": self.key, "authorization": f"Bearer {self.key}", **({"prefer": prefer} if prefer else {})}
        got = web.ask(f"{self.origin}/rest/v1/{path}", body, sent, method, tries=4)
        return json.loads(got) if got else None

    def rows(self, path: str) -> list[dict]:
        found: list[dict] = []
        while True:
            page = self.call(f"{path}&limit=1000&offset={len(found)}")
            found += page
            if len(page) < 1000:
                return found

    def left_out(self) -> set[str]:
        return {row["account"] for row in self.rows("soundclocks_left_out?select=account&order=account")}

    def held(self) -> set[tuple[str, str]]:
        return {(row["account"], row["recorder"]) for row in self.rows("soundclocks?select=account,recorder&order=account,recorder")}

    def recordings(self, account: str, recorder: str) -> list[dict]:
        """The recordings of a soundclock that is up, as they were published."""
        of = urllib.parse.urlencode({"account": f"eq.{account}", "recorder": f"eq.{recorder}"})
        return self.rows(f"soundclock_recordings?select=recording,file,day,minute,loudness,voice,named&{of}&order=recording")

    def head(self, account: str, recorder: str) -> dict:
        """What is said of a soundclock that is up as a whole, as it was published."""
        of = urllib.parse.urlencode({"account": f"eq.{account}", "recorder": f"eq.{recorder}"})
        return self.rows(f"soundclocks?select=title,zone,ceiling,model,cutoff,round,listed_at&{of}")[0]

    def publish(self, account: str, recorder: str, head: dict, rows: list[dict]) -> None:
        try:
            held = self.call("rpc/soundclock_publish", {"p_account": account, "p_recorder": recorder, "p_head": head, "p_rows": rows})
        except web.Failed as error:
            # The database's own words may name an account, so why it refused is found out by asking.
            if account in self.left_out():
                raise LeftOut from None
            raise Refused(str(error)) from None
        if held != len(rows):
            raise Refused("another number of recordings was taken")

    def take_down(self, account: str, recorder: str) -> None:
        self.call(f"soundclocks?{urllib.parse.urlencode({'account': f'eq.{account}', 'recorder': f'eq.{recorder}'})}", method="DELETE")

    def pictured(self) -> set[str]:
        return {row["species"] for row in self.rows("soundclock_photos?select=species&order=species")}

    def picture(self, row: dict) -> None:
        self.call("soundclock_photos?on_conflict=species", [row], prefer="resolution=merge-duplicates,return=minimal")
