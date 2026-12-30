"""The Hugging Face Hub as far as this job asks it, on this machine, so the real library talks to it in its own words. It keeps
large files apart from the versions that name them, as the Hub does: a file that leaves the newest version is kept, and can
be read from an earlier one, until it is deleted for good."""
import base64
import dataclasses
import hashlib
import http.server
import json
import re
import threading
import urllib.parse

from soundclocks import hub

TOKEN = "hf_madeUpForTheTests"


@dataclasses.dataclass
class Version:
    sha: str
    #: Each path's content: ("lfs", its SHA-256) or ("git", the bytes).
    files: dict


class StandInHub:
    def __init__(self):
        self.private, self.versions, self.large, self.copies, self.in_git = True, [], {}, [], False
        self.role = {"role": "fineGrained", "fineGrained": {"scoped": [{"entity": {"type": "dataset", "name": hub.NAME}, "permissions": ["repo.write"]}]}}
        #: What is to go wrong: a step's name, and an HTTP code, or "lost" where the Hub does it and the answer never comes.
        self.faults: dict[str, object] = {}
        #: Called before a step, to have something happen just then.
        self.before: dict[str, object] = {}
        self.asked: list[tuple[str, str]] = []
        self.commit({".gitattributes": ("git", b"*.parquet filter=lfs diff=lfs merge=lfs -text\n")})
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), type("Answers", (Answers,), {"hub": self}))
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.address = f"http://127.0.0.1:{self.server.server_port}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def commit(self, files: dict):
        self.versions.append(Version(hashlib.sha1(repr((len(self.versions), len(self.asked), sorted(files))).encode()).hexdigest(), files))

    @property
    def head(self) -> dict:
        return self.versions[-1].files

    def data(self) -> dict[str, bytes]:
        """The Parquet files of the newest version."""
        return {path: self.large[what] for path, (kind, what) in self.head.items() if path.startswith("data/")}

    def writes(self) -> list[str]:
        return [step for _, step in self.asked if step in ("upload", "commit", "forget")]

    def everything(self) -> bytes:
        """All that anybody could still read of it, in any version."""
        return b"".join(self.large.values()) + b"".join(what for one in self.versions for kind, what in one.files.values() if kind == "git")

    def forget(self, shas: list[str]):
        for sha in shas:
            del self.large[sha]
        changed = False
        for number, one in enumerate(self.versions):
            left = {path: what for path, what in one.files.items() if not (what[0] == "lfs" and what[1] in shas)}
            changed = changed or left != one.files
            if changed:
                self.versions[number] = Version(hashlib.sha1(f"{one.sha} again".encode()).hexdigest(), left)


class Answers(http.server.BaseHTTPRequestHandler):
    hub: StandInHub
    protocol_version = "HTTP/1.1"

    def log_message(self, *given):
        pass

    def answer(self, code: int, value=None, headers: dict | None = None):
        data = value if isinstance(value, bytes) else json.dumps(value).encode()
        self.send_response(code)
        for name, text in {"content-length": str(len(data)), "content-type": "application/json", **(headers or {})}.items():
            self.send_header(name, text)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def do_GET(self):
        body = self.rfile.read(int(self.headers.get("content-length") or 0))
        at = urllib.parse.urlsplit(self.path)
        path, repo = urllib.parse.unquote(at.path), hub.NAME
        for method, pattern, step in (
            ("GET", r"/api/whoami-v2", "who"), ("GET", rf"/api/datasets/{repo}(?:/revision/main)?", "info"), ("GET", rf"/api/datasets/{repo}/refs", "refs"),
            ("GET", rf"/api/datasets/{repo}/lfs-files", "large"), ("POST", rf"/api/datasets/{repo}/lfs-files/batch", "forget"), ("POST", rf"/api/datasets/{repo}/preupload/main", "ask"),
            ("POST", rf"/datasets/{repo}\.git/info/lfs/objects/batch", "batch"), ("PUT", r"/upload/([0-9a-f]{64})", "upload"), ("POST", rf"/api/datasets/{repo}/commit/main", "commit"),
            ("POST", r"/api/validate-yaml", "yaml"), ("GET", rf"/datasets/{repo}/resolve/([0-9a-f]+)/(.+)", "file"),
        ):
            found = re.fullmatch(pattern, path)
            if found and (self.command == method or (step == "file" and self.command == "HEAD")):
                break
        else:
            return self.answer(404, {"error": f"no such page here: {self.command} {path}"})
        self.hub.asked.append((self.command, step))
        if step in self.hub.before:
            self.hub.before.pop(step)()
        if step != "upload" and self.headers.get("authorization") != f"Bearer {TOKEN}":
            return self.answer(401, {"error": "whose?"})
        fault = self.hub.faults.get(step)
        if isinstance(fault, int):
            # As the real one, it says what it was asked, address and all.
            return self.answer(fault, {"error": f"not now: {self.path} for {self.headers.get('authorization')}"})
        given = getattr(self, step)(body, *found.groups(), **({"query": urllib.parse.parse_qs(at.query)} if step in ("info", "large") else {}))
        if fault == "lost":
            return self.answer(500, {"error": "gone"})
        return self.answer(*given)

    do_POST = do_PUT = do_HEAD = do_GET

    def who(self, body):
        return 200, {"name": "gainforest", "auth": {"type": "access_token", "accessToken": {"displayName": "soundclocks", **self.hub.role}}}

    def info(self, body, query):
        files = [
            {"rfilename": path, **({"blobId": hub.git_id(what), "size": len(what)} if kind == "git" else {"blobId": "0" * 40, "size": 1, "lfs": {"sha256": what, "size": 1, "pointerSize": 130}})}
            for path, (kind, what) in self.hub.head.items()
        ]
        told = {} if self.hub.private is None else {"private": self.hub.private}
        return 200, {"id": hub.NAME, "sha": self.hub.versions[-1].sha, "tags": [], "downloads": 0, "likes": 0, "disabled": False, "gated": False, **told, "siblings": files if "blobs" in query else []}

    def refs(self, body):
        return 200, {"branches": [{"name": "main", "ref": "refs/heads/main", "targetCommit": self.hub.versions[-1].sha}], "tags": [], "pullRequests": [],
                     "converts": [{"name": name, "ref": f"refs/convert/{name}", "targetCommit": "0" * 40} for name in self.hub.copies]}

    def large(self, body, query):
        """Two to a page, so the pages are read too."""
        start = int(query.get("cursor", ["0"])[0])
        entries = [{"fileOid": sha, "filename": "some name", "oid": f"other-{sha[:8]}", "pushedAt": "2026-12-30T00:00:00.000Z", "size": len(data)} for sha, data in sorted(self.hub.large.items())]
        more = {"link": f'<{self.hub.address}/api/datasets/{hub.NAME}/lfs-files?cursor={start + 2}>; rel="next"'} if start + 2 < len(entries) else {}
        return 200, entries[start : start + 2], more

    def forget(self, body):
        asked = json.loads(body)["deletions"]
        assert asked["rewriteHistory"] is True
        self.hub.forget(asked["sha"])
        return 200, {}

    def ask(self, body):
        def one(file):
            kind, what = self.hub.head.get(file["path"], (None, None))
            large = file["path"].endswith(".parquet") and not self.hub.in_git
            return {"path": file["path"], "uploadMode": "lfs" if large else "regular", "shouldIgnore": False, "oid": what if kind == "lfs" else hub.git_id(what) if kind else None}

        return 200, {"files": [one(file) for file in json.loads(body)["files"]]}

    def batch(self, body):
        objects = [{"oid": one["oid"], "size": one["size"], **({} if one["oid"] in self.hub.large else {"actions": {"upload": {"href": f"{self.hub.address}/upload/{one['oid']}"}}})} for one in json.loads(body)["objects"]]
        return 200, {"transfer": "basic", "objects": objects}

    def upload(self, body, sha):
        assert hashlib.sha256(body).hexdigest() == sha
        self.hub.large[sha] = body
        return 200, {}

    def commit(self, body):
        head, *work = map(json.loads, body.splitlines())
        if head["value"].get("parentCommit") != self.hub.versions[-1].sha:
            return 412, {"error": "the branch has changed"}
        files = dict(self.hub.head)
        for one in work:
            value = one["value"]
            if one["key"] == "deletedFile":
                del files[value["path"]]
            elif one["key"] == "lfsFile":
                assert value["oid"] in self.hub.large, "a commit names a content that was never sent"
                files[value["path"]] = ("lfs", value["oid"])
            else:
                files[value["path"]] = ("git", base64.b64decode(value["content"]))
        self.hub.commit(files)
        return 200, {"commitUrl": f"{self.hub.address}/datasets/{hub.NAME}/commit/{self.hub.versions[-1].sha}", "commitOid": self.hub.versions[-1].sha}

    def yaml(self, body):
        return 200, {"errors": [], "warnings": []}

    def file(self, body, sha, path):
        found = next((one.files.get(path) for one in self.hub.versions if one.sha == sha), None)
        if not found or (found[0] == "lfs" and found[1] not in self.hub.large):
            return 404, {"error": "not here"}, {"x-error-code": "EntryNotFound"}
        data = self.hub.large[found[1]] if found[0] == "lfs" else found[1]
        etag = found[1] if found[0] == "lfs" else hub.git_id(data)
        return 200, data, {"etag": f'"{etag}"', "x-repo-commit": sha, "accept-ranges": "bytes"}
