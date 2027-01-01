"""Where the drawn layers are kept: a store the tiler reads over the web (an R2 bucket), or a folder, to try this out."""
import contextlib
import datetime
import hashlib
import os
import pathlib
from collections.abc import Iterator

from . import web

#: Changed whenever what is worked out changes meaning. Everything is then worked out again.
PIPELINE = "4"
#: How long a map server or a browser may keep a clip: one taken down is gone from them after this too.
KEPT = "public, max-age=3600"


def folder_of(account: str, site: str, boundary: str) -> str:
    """One for each version of a boundary, so new clips never take the place of clips somebody is looking at."""
    return hashlib.sha256(f"{account} {site} {boundary} {PIPELINE}".encode()).hexdigest()[:32]


class Folder:
    """Clips in a folder of this machine."""

    def __init__(self, path: str, public: str) -> None:
        self.path, self.public = pathlib.Path(path), public.rstrip("/")

    def put(self, key: str, clip: bytes) -> str:
        (self.path / key).parent.mkdir(parents=True, exist_ok=True)
        (self.path / key).write_bytes(clip)
        return f"{self.public}/{key}"

    def delete(self, key: str) -> None:
        (self.path / key).unlink(missing_ok=True)

    def held(self) -> dict[str, datetime.datetime]:
        """Every clip there is, and when it was put there."""
        return {str(one.relative_to(self.path)): datetime.datetime.fromtimestamp(one.stat().st_mtime, datetime.timezone.utc) for one in self.path.glob("*/*.tif")}


@contextlib.contextmanager
def asking() -> Iterator[None]:
    """What goes wrong with the store, as one kind of error, which the run tells of and goes on from."""
    from botocore.exceptions import BotoCoreError, ClientError

    try:
        yield
    except ClientError as error:
        raise web.Failed(f"the store: {error.response.get('Error', {}).get('Code', 'refused')}") from None
    except BotoCoreError as error:
        raise web.Failed(f"the store: {type(error).__name__}") from None


class Bucket:
    """Clips in a bucket that is asked the way Amazon's is, as R2 is."""

    def __init__(self) -> None:
        import boto3

        self.public, self.name = os.environ["SITE_CLIPS_PUBLIC_URL"].rstrip("/"), os.environ["SITE_CLIPS_BUCKET"]
        keys = {"aws_access_key_id": os.environ["SITE_CLIPS_KEY_ID"], "aws_secret_access_key": os.environ["SITE_CLIPS_SECRET"]}
        self.store = boto3.client("s3", endpoint_url=os.environ["SITE_CLIPS_ENDPOINT"], region_name="auto", **keys)

    def put(self, key: str, clip: bytes) -> str:
        with asking():
            self.store.put_object(Bucket=self.name, Key=key, Body=clip, ContentType="image/tiff", CacheControl=KEPT)
        return f"{self.public}/{key}"

    def delete(self, key: str) -> None:
        with asking():
            self.store.delete_object(Bucket=self.name, Key=key)

    def held(self) -> dict[str, datetime.datetime]:
        with asking():
            pages = self.store.get_paginator("list_objects_v2").paginate(Bucket=self.name)
            return {one["Key"]: one["LastModified"] for page in pages for one in page.get("Contents", [])}


def store() -> Folder | Bucket:
    folder = os.environ.get("SITE_CLIPS_FOLDER")
    return Folder(folder, os.environ["SITE_CLIPS_PUBLIC_URL"]) if folder else Bucket()
