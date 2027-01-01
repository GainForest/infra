# site-facts

Works out what public maps of the Earth say of the land inside each community
site's boundary: tree cover, tree cover lost since 2000, tree height, height above
the sea, rain, how intact nature is and human pressure. Where a site is large enough
it also cuts a small map of it out of each. It publishes to GainForest's own tables,
which gainforest-app reads while its setting `SITE_FACTS` is `true`. It writes no
public record.

It has not run on a machine of ours yet.

## What a run does

1. Lists every site from the public index. If the index gives fewer than it says it
   has, the run stops: a site missing from the list would be taken for deleted.
2. Fetches the boundary files it has not seen before, four at a time, and drops what
   has no area to speak of: points, circles, shapes over 2 million hectares, and
   shapes spread over more than 4 degrees. It keeps the reason in `state/boundaries.json`,
   which it makes anew when it cannot be read. A boundary is measured in a process of its own,
   for 20 seconds at most, and only if it is the file the site's record names.
3. Asks the app which sites it shows, so hidden accounts, test accounts and blocked
   ones are left out by the app's own rules.
4. For each site that is new or whose boundary changed, it reads each map's window,
   the outline and a kilometre round it, by the byte ranges it needs. No world map is copied.
   A layer is drawn on the site and a kilometre round each of its plots, and nowhere else.
   It puts the drawn layers in the store, then publishes the row, then deletes the old layers.
5. Takes down what is up of a site that was deleted, or that the app no longer shows:
   the row first, then its files. Files to delete are first written down in
   `state/to-delete.json`, and tried again at every run until the store has deleted them. If more than half of all sites, and more than ten,
   are gone at once, it takes that for a fault: all stay up, and the log says `not_taken_down`.
6. Deletes files in the store that no row names and that are more than a day old.

**Circles are never worked out.** An account that does not want its place known
publishes a circle of 10 km round a point that was moved. What is in that circle is
not its land.

## What a fact means

- It is of the outline itself. The kilometre round it is only drawn.
- With fewer than 100 of a map's pixels inside, the value is of every pixel the site
  touches, the row says `around`, and nothing is drawn. The app says "for the area around".
- Where a map knows less than half of a site, nothing is said.
- "Lost since 2000" is a share of the site's area, not of its forest. It carries the share lost in each year,
  each pixel in one year alone. The years add up to the share as it was counted, and the value is that share
  rounded for a reader: with one pixel lost of 10,000 the years add up to 0.01 and the value is 0.1.
- A share that is not quite none, or not quite all, is told as 0.1 or 99.9 and never as 0 or 100.
- A fact the app draws in its layer's colours carries them, also where the site is too small for the layer.
- A site too large to read at full detail (over 60 million pixels) is read coarser.

## Maps

All allow commercial use. Each fact carries its source, version, years, licence,
credit and the day it was read. `sitefacts/catalogue.py` has the addresses.

| Layer | Map | Pixel | Licence |
| --- | --- | --- | --- |
| Tree cover (fact only; the app draws this map already) | [ESA WorldCover 2021 v200](https://worldcover2021.esa.int/download) | 10 m | CC BY 4.0 |
| Tree cover lost | [Global Forest Change v1.13, 2001-2025](https://storage.googleapis.com/earthenginepartners-hansen/GFC-2025-v1.13/download.html) | 30 m | CC BY 4.0 |
| Tree height | [Canopy Height Maps v2](https://registry.opendata.aws/dataforgood-fb-forestsv2/), the 10 m copy | 10 m | CC BY 4.0 |
| Height above the sea | [Copernicus DEM GLO-30](https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM) | 30 m | [its own](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/DEM/resources/license/License-COPDEM-30.pdf): free, with two notices the app shows |
| Rain (fact only) | [CHELSA V2.1, 1981-2010](https://www.chelsa-climate.org/datasets/chelsa_bioclim) | 1 km | CC0 1.0 |
| Nature left intact | [Biodiversity Intactness v1.1, 2025](https://source.coop/vizzuality/biodiversity-intactness-100m-v1-1) | 100 m | CC BY 4.0 |
| Human pressure | [Human Footprint v1.2, 2021](https://source.coop/vizzuality/hfp-100) | 100 m | CC BY 4.0 |

The preprint of Canopy Height Maps v2 (March 2026) named another licence for the
data. The [paper as published](https://doi.org/10.1038/s41597-026-07882-0) and AWS's
registry both say CC BY 4.0.

To add a map, add a `Layer` to the catalogue and its words to the app: the app passes
over a layer it has no words for. To change what is worked out, change `PIPELINE` in
`sitefacts/clips.py`, after which everything is worked out again.

## Setup

Python 3.12 or later. It needs the tables of gainforest-app
(`supabase/old-app/20261231120000_site_facts.sql`) and **an R2 bucket of its own**
with a public address: the job deletes every file in it that no site names.

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp job.env.example job.env && chmod 600 job.env   # fill it in
mkdir -p logs
.venv/bin/python -m unittest discover -s tests -t .
.venv/bin/python -m sitefacts.run --plan          # says what a run would do; publishes nothing, needs no key

./run-one.sh <did>                                # one account first
set -a; . ./job.env; set +a
.venv/bin/python -m sitefacts.run                 # everything
```

Then every hour, so a site that is hidden or deleted is down within the hour:

```sh
sed "s|__DIR__|$PWD|g" launchd/app.gainforest.site-facts.plist > ~/Library/LaunchAgents/app.gainforest.site-facts.plist
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/app.gainforest.site-facts.plist
```

Stop it: `launchctl bootout gui/$(id -u)/app.gainforest.site-facts`. What is up stays up.

To try it without a bucket, set `SITE_CLIPS_FOLDER` to a folder in place of the bucket's settings.

To take one community down, in gainforest-app: `scripts/site-facts.ts leave-out <did>`.
Its facts are gone from the tables at once. This job deletes its files within about a
day and makes no more until `let-in`.

If most sites did go at once, and rightly: `.venv/bin/python -m sitefacts.run --anyway`.

## How long, and how much

Measured on 31 December 2026 and 1 January 2027 with a test table and a folder for the store, on one
core: 141 sites of 52 accounts, from a fifth of a hectare to 1.4 million.

| | |
| --- | --- |
| The first run | 38 to 56 minutes, all 141 whole |
| A run with nothing new | 12 seconds |
| Most memory | 2.2 GB, for the largest site |
| The drawn layers together | 22 MB |

## If it stops

There is nothing to do by hand. One boundary, map or file that breaks costs that site
alone: the log says why, the other sites go on, and the next run tries it again. Each site is published as soon as it is worked out,
and the next run goes on with what is missing. A map that could not be read leaves
the row marked as not whole, and the next run tries that site again. A second run
ends at once while the first is going. The rules are modelled in gainforest-app,
`spec/SiteFacts.tla`.

## Log

One JSON object a line in `logs/site-facts.log`: `listed`, `published`, `unread` (a map
that could not be read), `kept` (what is up is better than what was read), `waits`,
`left_out`, `taken_down`, `not_taken_down`, `swept`, `failed`, `already_running`, `done`,
`not_looked_at` (a boundary that could not be fetched or measured; of test accounts on servers the
app does not read, only their number is in `listed`), `still_up` (a row that could
not be taken down), `clips_left` (files the store did not delete yet), `not_swept` (the store
could not be listed) and `begun_anew` (notes in `state/` that could not be read).
It names accounts and sites by their keys. The exit code is 1 when something is left for the next run.
