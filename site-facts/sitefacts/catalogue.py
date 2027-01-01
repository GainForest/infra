"""The public files facts are read from: where each is, whose it is, what is worked out of it and how it is drawn.

Each licence was read at `page` on 31 December 2026. A source that forbids commercial use is not taken. Its year, version and
credit are kept with every fact, so what is up says where it came from after this list has changed."""
import dataclasses
import math
from collections.abc import Callable

import numpy

BY = ("CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/")

#: West, south, east and north, in degrees.
Box = tuple[float, float, float, float]


@dataclasses.dataclass(frozen=True)
class Source:
    title: str
    version: str
    #: The years it speaks of, as they are written after a fact.
    years: str
    licence: str
    licence_url: str
    #: How its makers ask to be named.
    credit: str
    page: str


@dataclasses.dataclass(frozen=True)
class Class:
    """One colour of a drawn layer: the values from `low` up to the next class's."""

    low: float
    colour: str


@dataclasses.dataclass(frozen=True)
class Layer:
    name: str
    source: Source
    #: The files that cover a box. One that is not there is sea.
    files: Callable[[Box], list[str]]
    #: What the site's own pixels come to, or None where they say nothing.
    fact: Callable[[numpy.ndarray], dict | None]
    #: What a file writes where it knows nothing, when it does not say so itself.
    unknown: float | None = None
    #: What a value is divided by to be read.
    scale: float = 1
    classes: Callable[[numpy.ndarray], list[Class]] | None = None
    #: The last value a class may hold, for the words of the last one; None where it has no end.
    top: float | None = None
    #: Whether the app draws the fact in the layer's own colours, and so is told them with it, also of a site too small for a layer.
    scaled: bool = False


def corners(box: Box, step: int) -> list[tuple[int, int]]:
    """The south-west corners, longitude then latitude, of the squares of a grid of whole degrees that a box touches."""
    west, south, east, north = (math.floor(edge / step) * step for edge in box)
    return [(lon, lat) for lat in range(south, north + 1, step) for lon in range(west, east + 1, step)]


def degree(value: int, letters: str, digits: int) -> str:
    return f"{letters[value < 0]}{abs(value):0{digits}d}"


def worldcover(box: Box) -> list[str]:
    at = "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_{}{}_Map.tif"
    return [at.format(degree(lat, "NS", 2), degree(lon, "EW", 3)) for lon, lat in corners(box, 3)]


def hansen(box: Box) -> list[str]:
    # Named by its north-west corner.
    at = "https://storage.googleapis.com/earthenginepartners-hansen/GFC-2025-v1.13/Hansen_GFC-2025-v1.13_lossyear_{:02d}{}_{:03d}{}.tif"
    return [at.format(abs(lat + 10), "NS"[lat + 10 < 0], abs(lon), "EW"[lon < 0]) for lon, lat in corners(box, 10)]


def copernicus(box: Box) -> list[str]:
    at = "https://copernicus-dem-30m.s3.amazonaws.com/{0}/{0}.tif"
    return [at.format(f"Copernicus_DSM_COG_10_{degree(lat, 'NS', 2)}_00_{degree(lon, 'EW', 3)}_00_DEM") for lon, lat in corners(box, 1)]


def canopy(box: Box) -> list[str]:
    """Named by the seven digits of a web map's square at zoom 7."""
    at = "https://dataforgood-fb-data.s3.amazonaws.com/forests/v2/global/dinov3_global_chm_v2_ml3_10m_p95/chm/{}.tif"
    last = 2**7 - 1

    def square(lon: float, lat: float) -> tuple[int, int]:
        turned = math.asinh(math.tan(math.radians(max(-85.05, min(85.05, lat)))))
        return min(last, int((lon + 180) / 360 * 2**7)), min(last, max(0, int((1 - turned / math.pi) / 2 * 2**7)))

    (left, bottom), (right, top) = square(box[0], box[1]), square(box[2], box[3])
    key = lambda x, y: "".join(str((x >> bit & 1) + 2 * (y >> bit & 1)) for bit in range(6, -1, -1))
    return [at.format(key(x, y)) for y in range(top, bottom + 1) for x in range(left, right + 1)]


def one(address: str) -> Callable[[Box], list[str]]:
    return lambda box: [address]


#: What a pixel has to be for its share to be told: trees, and mangroves, which that map keeps apart.
TREES = (10, 95)
#: Lower than this is no tree, as the map of forest loss has it.
TREE_METRES = 5


def share(part: float) -> float:
    """A part of the site in hundredths, to a tenth. What is there is never told as none, nor what is nearly all as all."""
    told = round(part * 100, 1)
    return 0.1 if told == 0 and part > 0 else 99.9 if told == 100 and part < 1 else told


#: The year the map of loss counts from, and the last it holds. A new edition has one more.
LOSS_FROM, LOSS_YEARS = 2000, 25


def tree_loss(values: numpy.ndarray) -> dict:
    """What part of the whole site lost its trees, not of its forest: 0 is a pixel that lost none. And what part in each year,
    each pixel counting once: the years add up to the share as counted, which the value rounds for a reader (`share`)."""
    lost = numpy.bincount(values.astype("uint8"), minlength=LOSS_YEARS + 1)[1:]
    if len(lost) != LOSS_YEARS:
        raise ValueError("a year this map does not have")
    return {"value": share(float(lost.sum() / len(values))), "years": {"first": LOSS_FROM + 1, "shares": [round(float(one / len(values) * 100), 7) for one in lost]}}


def tree_height(values: numpy.ndarray) -> dict | None:
    trees = values[values >= TREE_METRES]
    # Where less than a tenth of the land has trees, a height would be that of a few.
    return {"value": round(float(numpy.median(trees)))} if len(trees) and len(trees) >= len(values) / 10 else None


def steps(values: numpy.ndarray) -> list[Class]:
    """Six even steps of whole ten metres between the lowest and the highest land, or fewer where it is flat."""
    low, high = (float(edge) for edge in numpy.percentile(values, (1, 99)))
    step = max(10, math.ceil((high - low) / 60) * 10)
    first = math.floor(low / step) * step
    return [Class(first + n * step, colour) for n, colour in enumerate(("#2c7a4b", "#7fb069", "#d9d38a", "#d9a05b", "#a9683f", "#7d5a4f", "#f2efec")) if first + n * step <= high or n == 0]


def always(*classes: tuple[float, str]) -> Callable[[numpy.ndarray], list[Class]]:
    return lambda values: [Class(low, colour) for low, colour in classes]


LAYERS = (
    Layer(
        "tree-cover",
        Source("ESA WorldCover", "v200", "2021", *BY, "© ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium", "https://worldcover2021.esa.int/download"),
        worldcover,
        # Not drawn: the map has this one for the whole Earth already.
        lambda values: {"value": share(float(numpy.isin(values, TREES).mean()))},
        unknown=0,
    ),
    Layer(
        "tree-loss",
        Source("Global Forest Change", "v1.13", "2001-2025", *BY, "Source: Hansen/UMD/Google/USGS/NASA", "https://storage.googleapis.com/earthenginepartners-hansen/GFC-2025-v1.13/download.html"),
        hansen,
        tree_loss,
        classes=always((1, "#ffe08a"), (6, "#fdb04e"), (11, "#f5793b"), (16, "#d63a2f"), (21, "#8f1238")),
        top=LOSS_YEARS,
        scaled=True,
    ),
    Layer(
        "tree-height",
        # Its paper (https://doi.org/10.1038/s41597-026-07882-0) gives this licence too. Most of its photographs are of 2018 to 2020.
        Source("Canopy Height Maps v2", "CHMv2, 10 m", "2009-2020", *BY, "Meta and World Resources Institute (WRI), 2026. High Resolution Canopy Height Maps v2. Source imagery © 2016 Vantor", "https://registry.opendata.aws/dataforgood-fb-forestsv2/"),
        canopy,
        tree_height,
        unknown=255,
        classes=always((5, "#d7efb3"), (10, "#a5d98b"), (15, "#63b96f"), (20, "#2f9156"), (25, "#12693f"), (30, "#07432c")),
    ),
    Layer(
        "elevation",
        Source(
            "Copernicus DEM GLO-30", "GLO-30 Public", "2010-2015", "Copernicus WorldDEM-30 licence", "https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/DEM/resources/license/License-COPDEM-30.pdf",
            "Produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved. "
            # The licence wants this sentence wherever the data is shown.
            "The organisations in charge of the Copernicus programme by law or by delegation do not incur any liability for any use of the Copernicus WorldDEM-30",
            "https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM",
        ),
        copernicus,
        # The hundredth at either end is left out: one tower or one wrong pixel is no hill.
        lambda values: dict(zip(("low", "high"), (round(float(edge)) for edge in numpy.percentile(values, (1, 99))))),
        classes=steps,
        scaled=True,
    ),
    Layer(
        "rain",
        Source("CHELSA", "V2.1", "1981-2010", "CC0 1.0", "https://creativecommons.org/publicdomain/zero/1.0/", "Brun, Zimmermann, Hari, Pellissier and Karger (2022), CHELSA-BIOCLIM+, EnviDat", "https://www.chelsa-climate.org/datasets/chelsa_bioclim"),
        one("https://zhc-c.s3.cloud.switch.ch/chelsa02/chelsa/global/bioclim/bio12/1981-2010/CHELSA_bio12_1981-2010_V.2.1.tif"),
        lambda values: {"value": round(float(values.mean()))},
    ),
    Layer(
        "intactness",
        Source("Biodiversity Intactness, 100 m", "v1.1", "2025", *BY, "Impact Observatory and Vizzuality", "https://source.coop/vizzuality/biodiversity-intactness-100m-v1-1"),
        one("https://data.source.coop/vizzuality/biodiversity-intactness-100m-v1-1/bii_2025.tif"),
        lambda values: {"value": round(float(values.mean()))},
        # The sea is written as exactly nought.
        unknown=0,
        scale=0.01,
        classes=always((0, "#a5432d"), (50, "#dd8f4e"), (60, "#efc96f"), (70, "#d5e08f"), (80, "#86bd6b"), (90, "#2d8350")),
        top=100,
        scaled=True,
    ),
    Layer(
        "human-pressure",
        Source("Human Footprint, 100 m", "v1.2", "2021", *BY, "Gassert et al. (2023), Impact Observatory and Vizzuality", "https://source.coop/vizzuality/hfp-100"),
        one("https://data.source.coop/vizzuality/hfp-100/hfp_2021_100m_v1-2_cog.tif"),
        lambda values: {"value": round(float(values.mean()), 1)},
        scale=1000,
        classes=always((0, "#fff3c4"), (1, "#f7d486"), (4, "#eba55c"), (10, "#cc6547"), (20, "#8c2f45")),
        top=50,
        scaled=True,
    ),
)
