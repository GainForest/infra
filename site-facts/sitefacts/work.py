"""What a site's windows come to: its facts, and the layers that can be drawn."""
import dataclasses

import numpy
import rasterio
import rasterio.io
import rasterio.shutil
from shapely.geometry.base import BaseGeometry

from .catalogue import Class, Layer
from .window import Window, read

#: A layer is told of the site itself, and drawn, from this many of its pixels on. Under it one value stands for the area around.
FEWEST_PIXELS = 100
#: The part of the site a layer has to know to say something of it.
LEAST_KNOWN = 0.5


@dataclasses.dataclass(frozen=True)
class Made:
    #: The fact as it is kept, without its source; None where the layer says nothing of this site.
    fact: dict | None
    #: The drawn layer's classes and its file; None where it is not drawn.
    legend: list[dict] | None = None
    clip: bytes | None = None


def number(value: float) -> float | int:
    return int(value) if float(value).is_integer() else round(float(value), 1)


def legend_of(classes: list[Class], top: float | None) -> list[dict]:
    """Each colour with the first and the last value it stands for. The last has no end where the layer has none."""
    after = [one.low for one in classes[1:]]
    return [{"colour": one.colour, "low": number(one.low), "high": number(high) if high is not None else None} for one, high in zip(classes, [*after, top], strict=True)]


def drawn(window: Window, classes: list[Class]) -> bytes:
    """The window as a small GeoTIFF of its classes, each with its colour in the file, so whoever draws it needs nothing else.
    Nought is what is not drawn: what is over a kilometre from the site, what the file does not know, and what is under the first class."""
    lows = numpy.array([one.low for one in classes])
    which = numpy.where(window.known & window.near, numpy.digitize(window.values, lows), 0).astype("uint8")
    palette = {n + 1: (*bytes.fromhex(one.colour[1:]), 255) for n, one in enumerate(classes)}
    high, wide = which.shape
    shape = {"driver": "GTiff", "width": wide, "height": high, "count": 1, "dtype": "uint8", "crs": window.crs, "transform": window.transform, "nodata": 0}
    with rasterio.io.MemoryFile() as plain, rasterio.io.MemoryFile() as tiled:
        with plain.open(**shape) as file:
            file.write(which, 1)
            file.write_colormap(1, palette)
        with plain.open() as file:
            rasterio.shutil.copy(file, tiled.name, driver="COG", compress="DEFLATE", blocksize=256, overview_resampling="mode")
        return tiled.read()


def make(layer: Layer, window: Window | None) -> Made:
    if window is None:
        return Made(None)
    enough = int(window.inside.sum()) >= FEWEST_PIXELS
    mine = window.inside if enough else window.touched
    told = mine & window.known
    if not mine.any() or told.sum() < LEAST_KNOWN * mine.sum():
        return Made(None)
    values = window.values[told]
    found = layer.fact(values)
    fact = None if found is None else {"name": layer.name, **found, "around": not enough}
    if fact is not None and layer.scaled and layer.classes is not None:
        fact["legend"] = legend_of(layer.classes(values), layer.top)
    if fact is None or not enough or layer.classes is None:
        return Made(fact)
    classes = layer.classes(values)
    # Nothing of it in the site is nothing to turn on.
    if not (values >= classes[0].low).any():
        return Made(fact)
    return Made(fact, legend_of(classes, layer.top), drawn(window, classes))


def of(layer: Layer, area: BaseGeometry) -> Made:
    return make(layer, read(layer, area))
