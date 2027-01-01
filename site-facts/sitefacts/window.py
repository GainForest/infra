"""A site's window of one layer: the box round its outline and a kilometre more, read out of files on the web by the ranges it needs."""
import dataclasses
import math

import numpy
import rasterio
import rasterio.merge
import rasterio.warp
import rasterio.windows
from rasterio.features import geometry_mask
from shapely.geometry.base import BaseGeometry

from . import web
from .catalogue import Layer
from .outline import DEGREES, moved, with_margin

#: A larger window is read coarser: a share is the same, and a map of it cannot show more.
MOST_PIXELS = 60_000_000
#: For the files that name no value for "not known": no year of loss, and no height on the Earth.
NO_PIXEL = {"uint8": 255, "float32": -32_768.0, "uint16": 65_535}
#: What GDAL is told: no listing of folders, few tries, and no file elsewhere than the one named.
SETTINGS = {
    "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR", "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif", "GDAL_HTTP_USERAGENT": web.AGENT,
    "GDAL_HTTP_MAX_RETRY": 5, "GDAL_HTTP_RETRY_DELAY": 2, "GDAL_HTTP_TIMEOUT": 60, "GDAL_CACHEMAX": 256,
}


@dataclasses.dataclass(frozen=True)
class Window:
    #: The values as they are read, and which of them the file knows.
    values: numpy.ndarray
    known: numpy.ndarray
    transform: rasterio.Affine
    crs: rasterio.crs.CRS
    #: The pixels whose middle is in the outline, and those it touches.
    inside: numpy.ndarray
    touched: numpy.ndarray
    #: The pixels whose middle is in the outline or within a kilometre of it: what is drawn.
    near: numpy.ndarray


def is_there(url: str) -> bool:
    """Whether a file is there. A store that answers with anything but yes or no is asked again, and is no no: a file taken for
    the sea by mistake would be a wrong fact."""
    try:
        web.ask(url, method="HEAD")
        return True
    except web.Gone:
        return False


def read(layer: Layer, area: BaseGeometry) -> Window | None:
    """The window, or None where no file of the layer covers the site. Fails when a file could not be read."""
    near = with_margin(area)
    box = near.bounds
    files = [url for url in layer.files(box) if is_there(url)]
    if not files:
        return None
    opened = []
    try:
        with rasterio.Env(**SETTINGS):
            opened = [rasterio.open(f"/vsicurl/{url}") for url in files]
            return cut(layer, area, near, opened)
    except (rasterio.errors.RasterioError, OSError) as error:
        raise web.Failed(f"{layer.name}: {type(error).__name__}") from None
    finally:
        for file in opened:
            file.close()


def cut(layer: Layer, area: BaseGeometry, near: BaseGeometry, files: list[rasterio.DatasetReader]) -> Window | None:
    first = files[0]
    wide, high = first.res
    west, south, east, north = rasterio.warp.transform_bounds(DEGREES, first.crs, *near.bounds, densify_pts=21)
    # On the file's own grid, so a pixel is one of the file's and none is made up between two.
    left, top = first.bounds.left, first.bounds.top
    west, east = left + math.floor((west - left) / wide) * wide, left + math.ceil((east - left) / wide) * wide
    south, north = top - math.ceil((top - south) / high) * high, top - math.floor((top - north) / high) * high
    coarser = max(1, math.ceil(math.sqrt((east - west) / wide * (north - south) / high / MOST_PIXELS)))
    # What no file covers is written as a value no pixel has. Nought will not do: it is a height, and a pixel that lost no tree.
    nothing = next(value for value in (first.nodata, layer.unknown, NO_PIXEL[first.dtypes[0]]) if value is not None)
    bands, transform = rasterio.merge.merge(files, bounds=(west, south, east, north), res=(wide * coarser, high * coarser), nodata=nothing, masked=True)
    raw = bands[0]
    known = ~numpy.ma.getmaskarray(raw)
    values = raw.data
    if numpy.issubdtype(values.dtype, numpy.floating):
        known &= numpy.isfinite(values)
    if layer.unknown is not None:
        known &= values != layer.unknown
    outline, wide_outline = [moved(area, DEGREES, first.crs)], [moved(near, DEGREES, first.crs)]
    mask = {"out_shape": values.shape, "transform": transform, "invert": True}
    inside, touched, drawn = geometry_mask(outline, **mask), geometry_mask(outline, all_touched=True, **mask), geometry_mask(wide_outline, **mask)
    return Window(values if layer.scale == 1 else values / layer.scale, known, transform, first.crs, inside, touched, drawn)
