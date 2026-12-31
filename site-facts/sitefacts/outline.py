"""A site's boundary file, as the area it holds, or why it holds none that facts may be worked out for."""
import json
import re

import rasterio.warp
import shapely
from shapely.geometry import shape
from shapely.geometry.base import BaseGeometry

DEGREES, EQUAL_AREA = "EPSG:4326", "EPSG:6933"
MOST_HECTARES = 2_000_000
#: A site of a few plots far apart would be read as one window over all the land between them.
MOST_DEGREES = 4
#: How far a corner of a drawn circle may be from it, as a part of its radius, and the fewest corners a circle is drawn with.
ROUND, FEWEST_CORNERS = 0.03, 12


class Unusable(Exception):
    """Nothing is worked out for this boundary, and its file never changes under its address."""


def geometries(value: object) -> list[dict]:
    if not isinstance(value, dict):
        return []
    if value.get("type") == "FeatureCollection":
        return [one for feature in value.get("features") or [] for one in geometries(feature)]
    if value.get("type") == "Feature":
        return geometries(value.get("geometry"))
    if value.get("type") == "GeometryCollection":
        return [one for each in value.get("geometries") or [] for one in geometries(each)]
    return [value]


def flat(corners: list) -> list:
    """Without heights, which some files have."""
    return [flat(one) for one in corners] if isinstance(corners[0], list) else corners[:2]


def grid_of(value: dict) -> str:
    """The grid the file is written in, as the app reads it (gainforest-app, src/lib/utm.ts): a UTM zone it names, or else degrees."""
    named = (value.get("crs") or {}).get("properties") or {}
    code = re.search(r"EPSG(?:/0/|:[\d.]*:|:)(\d+)$", str(named.get("name", "")).strip(), re.IGNORECASE)
    number = int(code[1]) if code else int(named["code"]) if str(named.get("code", "")).isdigit() else 0
    return f"EPSG:{number}" if 32601 <= number <= 32660 or 32701 <= number <= 32760 else DEGREES


def moved(area: BaseGeometry, grid: str, to: str) -> BaseGeometry:
    return area if grid == to else shape(rasterio.warp.transform_geom(grid, to, area.__geo_interface__))


def hectares(area: BaseGeometry) -> float:
    return moved(area, DEGREES, EQUAL_AREA).area / 10_000


def is_circle(area: BaseGeometry) -> bool:
    """Whether an outline is a drawn circle. The app before this one publishes a circle of 10 km in 32 steps round a point it
    moved, for an account that does not want its address known, and Ma Earth does the same. What is in that circle is not the
    account's land, and facts about it would mislead. No real boundary is a circle, so none of any size is taken."""
    if area.geom_type != "Polygon" or area.interiors:
        return False
    middle = area.centroid
    ring = list(moved(area, DEGREES, f"+proj=aeqd +lat_0={middle.y} +lon_0={middle.x} +datum=WGS84 +units=m").exterior.coords)[:-1]
    away = [(x * x + y * y) ** 0.5 for x, y in ring]
    radius = sum(away) / len(away)
    return len(ring) >= FEWEST_CORNERS and max(abs(one - radius) for one in away) < ROUND * radius


def area_in(text: str) -> BaseGeometry:
    """The area a boundary file holds, in degrees, its overlapping parts made one."""
    try:
        value = json.loads(text)
        grid = grid_of(value)
        parts = [one for one in geometries(value) if one.get("type") in ("Polygon", "MultiPolygon") and one.get("coordinates")]
        whole = [shapely.make_valid(shape({"type": one["type"], "coordinates": flat(one["coordinates"])})) for one in parts]
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, shapely.errors.ShapelyError):
        raise Unusable("not an area that can be read") from None
    # Making a ring valid can leave lines and points beside the area.
    pieces = [piece for one in whole for part in shapely.get_parts(one) for piece in shapely.get_parts(part)]
    pieces = [piece for piece in pieces if piece.geom_type == "Polygon"]
    if not pieces:
        raise Unusable("no area")
    if grid != DEGREES:
        pieces = [moved(piece, grid, DEGREES) for piece in pieces]
    drawn = shapely.unary_union(pieces)
    west, south, east, north = drawn.bounds
    if not (-180 <= west <= east <= 180 and -90 <= south <= north <= 90):
        raise Unusable("not in degrees")
    if any(is_circle(piece) for piece in pieces):
        raise Unusable("a circle round a place")
    if east - west > MOST_DEGREES or north - south > MOST_DEGREES:
        raise Unusable("spread too far")
    if hectares(drawn) > MOST_HECTARES:
        raise Unusable("too large")
    return drawn
