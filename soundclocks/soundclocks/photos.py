"""A photograph for each species named, from iNaturalist: one under CC0 or CC BY, with whose it is. Where there is none, none."""
import json
import time
import urllib.parse

from . import web

API = "https://api.inaturalist.org/v1/taxa"
#: Where iNaturalist keeps the photographs that may be used. The app shows no other address.
HOST = "https://inaturalist-open-data.s3.amazonaws.com/"
LICENSES = {"cc0": "CC0", "cc-by": "CC BY"}
#: Their rule is about one request a second.
PAUSE = 1.1


def chosen(latin: str, taxon: dict) -> dict | None:
    """The first photograph of a species that may be used: iNaturalist puts the best first."""
    for one in [{"photo": taxon.get("default_photo")}, *(taxon.get("taxon_photos") or [])]:
        photo = one.get("photo") or {}
        license, picture, by = LICENSES.get(photo.get("license_code") or ""), photo.get("medium_url") or "", (photo.get("attribution_name") or "").strip()
        if license and by and picture.startswith(HOST):
            return {"species": latin, "picture": picture, "page": f"https://www.inaturalist.org/photos/{int(photo['id'])}", "by": by[:200], "license": license}
    return None


def find(latin: str) -> dict | None:
    time.sleep(PAUSE)
    query = urllib.parse.urlencode({"q": latin, "rank": "species", "per_page": 5})
    taxon = next((one for one in json.loads(web.ask(f"{API}?{query}"))["results"] if one["name"].lower() == latin.lower()), None)
    if taxon is None:
        return None
    time.sleep(PAUSE)
    return chosen(latin, json.loads(web.ask(f"{API}/{int(taxon['id'])}"))["results"][0])
