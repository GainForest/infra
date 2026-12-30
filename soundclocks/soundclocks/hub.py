"""The Hugging Face Hub, for the one private dataset of this job (dataset.py). Nothing is written before the Hub has said, just
then, that the dataset is private. Nothing here makes a dataset or changes who can see it: a person does that, once."""
import dataclasses
import hashlib
import os
import pathlib
import tempfile
import time

#: Where the dataset is, unless HF_DATASET names another.
NAME = "gainforest/soundclock-results"
MAIN = "main"
#: The Hub may take a moment to list what it was just given, or to stop listing what it just deleted.
PAUSES = (0, 5, 20)


class NotPrivate(Exception):
    """The dataset can be seen by others, or the Hub does not say that it cannot. Nothing is written."""


class Failed(Exception):
    """The Hub did not do what it was asked. Never with its own words, which may hold an address."""


@dataclasses.dataclass(frozen=True)
class Listing:
    """What the Hub has at one moment."""

    version: str
    #: Each file of the newest version: its path, and the SHA-256 of its content, or None for one kept inside git.
    files: dict[str, str | None]
    #: The SHA-256 of every large content it keeps, whichever version names it, with the Hub's own entry for it.
    kept: dict[str, object]
    card: str | None

    def whole(self, path: str) -> bool:
        """Whether a file of the newest version can be read back."""
        return path in self.files and self.files[path] in self.kept

    def old(self) -> list:
        """The contents that the newest version does not name."""
        named = set(self.files.values())
        return [entry for sha, entry in self.kept.items() if sha not in named]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git_id(data: bytes) -> str:
    """What git calls a file with this content."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


class Hub:
    def __init__(self, token: str, name: str | None = None):
        import huggingface_hub
        from huggingface_hub import constants, utils

        # The older upload is one plain request a file, and files here are small.
        constants.HF_HUB_DISABLE_XET = constants.HF_HUB_DISABLE_TELEMETRY = True
        utils.disable_progress_bars()
        # Its own log has the addresses it asks, signed ones too, and this job's log is no place for them.
        utils.logging.set_verbosity(utils.logging.CRITICAL)
        self.lib, self.name = huggingface_hub, name or os.environ.get("HF_DATASET") or NAME
        self.api = huggingface_hub.HfApi(token=token, endpoint=os.environ.get("HF_ENDPOINT"))
        self.at = {"repo_id": self.name, "repo_type": "dataset"}

    def ask(self, what: str, call, *given, **named):
        """One request, or Failed with what was asked and how it was refused."""
        try:
            return call(*given, **named)
        except Exception as error:  # The library passes on the errors of three others.
            code = getattr(getattr(error, "response", None), "status_code", None)
            raise Failed(f"{what}: {f'HTTP {code}' if code else type(error).__name__}") from None

    def look(self):
        """The newest version, once the Hub has said that the dataset is private."""
        info = self.ask("reading the dataset", self.api.repo_info, **self.at, files_metadata=True)
        if info.private is not True:
            raise NotPrivate("the dataset is not private")
        return info

    def read(self) -> Listing:
        kept = {}
        for entry in self.ask("listing its large files", lambda: list(self.api.list_lfs_files(**self.at))):
            # The Hub has two ids for a large file and one is the content's. A file is told by either.
            kept.update({name.removeprefix("sha256:"): entry for name in (entry.oid, entry.file_oid)})
        info = self.look()
        files = {one.rfilename: one.lfs.sha256 if one.lfs else None for one in info.siblings or []}
        named = set(files.values())
        # Of two ids of one entry, the one the newest version names counts, and else the first.
        by_entry: dict[int, str] = {}
        for sha, entry in kept.items():
            if sha in named or id(entry) not in by_entry:
                by_entry[id(entry)] = sha
        card = next((one.blob_id for one in info.siblings or [] if one.rfilename == "README.md"), None)
        return Listing(info.sha, files, {sha: kept[sha] for sha in by_entry.values()}, card)

    def write(self, version: str, add: dict[str, pathlib.Path | bytes], remove: list[str]) -> str:
        """One commit, all of it or nothing, on that version or not at all. The new version."""
        self.look()
        work = [self.lib.CommitOperationAdd(path, str(data) if isinstance(data, pathlib.Path) else data) for path, data in sorted(add.items())]
        work += [self.lib.CommitOperationDelete(path) for path in sorted(remove)]
        return self.ask("sending", self.api.create_commit, **self.at, operations=work, commit_message="A run", revision=MAIN, parent_commit=version).oid

    def fetch(self, path: str, listing: Listing) -> bytes:
        with tempfile.TemporaryDirectory() as folder:
            got = self.ask("fetching a file", self.api.hf_hub_download, **self.at, filename=path, revision=listing.version, local_dir=folder)
            data = pathlib.Path(got).read_bytes()
        if sha256(data) != listing.files[path]:
            raise Failed("fetching a file: another content came")
        return data

    def forget(self, right: set[str]) -> tuple[Listing, int]:
        """Has the Hub delete, for good, every content that the newest version does not name, and take it out of the versions
        before. Only where that version is the one this run made, each of its files kept. What it has then, and how many went."""
        now = self.until(lambda one: {path for path in one.files if path.startswith("data/")} == right and all(map(one.whole, right)), "the Hub does not have what was sent")
        old = now.old()
        if old:
            self.look()
            self.ask("deleting old contents", self.api.permanently_delete_lfs_files, lfs_files=old, rewrite_history=True, **self.at)
            now = self.until(lambda one: not one.old() and all(map(one.whole, right)), "the Hub still has old contents")
        # Copies the Hub made for its own viewer would outlive all of this. The card asks it to make none.
        if self.ask("listing its versions", self.api.list_repo_refs, **self.at).converts:
            raise Failed("the Hub made copies of its own of the files: support has to delete them")
        return now, len(old)

    def until(self, right, why: str) -> Listing:
        for pause in PAUSES:
            time.sleep(pause)
            now = self.read()
            if right(now):
                return now
        raise Failed(why)
