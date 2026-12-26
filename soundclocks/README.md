# soundclocks

Makes the soundclock of every recorder after each BioBlitz round: a recorder's
recordings drawn as one day of 24 hours, with how loud each band of pitch was
and the species a computer named. Nobody has to press anything. It publishes to
GainForest's own tables, which gainforest-app reads while its setting
`SOUNDCLOCKS` is `true`. It writes no public record.

**It is installed and running nowhere yet.** David says when.

## What a run does

1. Asks the BioBlitz calendar which round closed last. A round counts as closed
   48 hours after its end, when its grace for late uploads has passed: Wednesday
   00:00 UTC. If that round is done already, the run ends there.
2. Lists every recorder and recording from the public index, not only those
   entered in the round. If the index gives fewer than it says it has, the run stops.
3. For each recorder, those with the least new sound first, it works out the
   recordings it has not worked out before:
   - fetches the original from the app, and nothing from any other address;
   - works out how loud five bands of pitch were, with the same numbers as the
     app's own "PMN" (`soundclocks/sound.py`);
   - has BirdNET 3.0 listen, and keeps what it named with a score of 0.5 or more,
     and whether there may be a voice (any score of 0.01 or more);
   - drops every species that may not be shown (below), before anything is written.
4. Publishes the recorder's soundclock whole, in one transaction, with the
   species BirdNET's location model expects where the recorder stands.
5. Takes down the soundclock of a recorder that was deleted. If it would take
   down more than a tenth of them, it stops instead.
6. Looks up a photograph under CC0 or CC BY on iNaturalist for each species that has none.

A recorder nobody gave a position gets a soundclock without species: neither
what is likely there nor its time zone is known. What was heard is kept, so once
somebody adds the position the next run names them without listening again.

## If it stops

There is nothing to do by hand. Each batch of up to 90 recordings is written to
`state/soundclocks.sqlite` before the next begins, so the next run goes on from
there and works out no recording twice. launchd starts a run every hour, and a
second one ends at once while the first is going.

A recorder is published only once all of its recordings are settled. Until then
the last good soundclock stays up. A recording that could not be fetched is tried
again by the next run, and after six days it counts as gone.

The rules are modelled in gainforest-app, `spec/Soundclock.tla`. Changing what is
worked out means changing `PIPELINE` in `soundclocks/state.py`, after which
everything is worked out again.

## Species that are left out

`soundclocks/may-show.json` lists the names that may be shown: of the 11,725 the
model knows, the 8,774 the IUCN Red List (July 2026) has as Least Concern under
the scientific name, as a synonym and under the English name. Every other name is
left out: threatened, near threatened, extinct, data deficient, and any the Red
List does not know. Page and tables say nothing of it. It is a list of what may be
shown, so a species nobody thought of stays out by itself, in every country.

To renew it, about once a year:

```sh
curl -LO https://hosted-datasets.gbif.org/datasets/iucn/iucn-latest.zip && unzip iucn-latest.zip -d iucn
python soundclocks/may_show.py iucn labels.txt   # labels.txt: the model's species list, one a line
```

A name taken off the list leaves every soundclock on the next run (`--now`).

## Setup

Python 3.12 or later. The models, about 400 MB, are fetched on the first run.

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp job.env.example job.env && chmod 600 job.env   # fill in the two Supabase values
mkdir -p logs
.venv/bin/python -m unittest discover -s tests -t .
.venv/bin/python -m soundclocks.run --plan        # says what a run would do; writes and publishes nothing, needs no key

set -a; . ./job.env; set +a
.venv/bin/python -m soundclocks.run --now --only <did>   # one account first
.venv/bin/python -m soundclocks.run                      # everything
```

Then every hour:

```sh
sed "s|__DIR__|$PWD|g" launchd/app.gainforest.soundclocks.plist > ~/Library/LaunchAgents/app.gainforest.soundclocks.plist
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/app.gainforest.soundclocks.plist
```

Stop it: `launchctl bootout gui/$(id -u)/app.gainforest.soundclocks`. What is up stays up.

To take one community down, in gainforest-app: `scripts/soundclocks.ts leave-out <did>`.
It takes effect at once in the tables, and this job publishes nothing of it until `let-in`.

## Where it runs, and how long

Meant for **bumi-1**. bumi-0 answers the index for every app, and this takes most
of a Mac mini's cores while it listens. GitHub Actions is off, and Vercel's
functions are too short and have no place for the model.

Measured on a Mac mini M4 (10 cores, 16 GB) with 5 workers, on one-minute
recordings, original files fetched over the internet:

| | Recordings | Hours |
| --- | --- | --- |
| BirdNET alone, on a machine with little else to do | 11,000 in an hour | |
| The whole job, while others used the machine too | 7,900 to 8,300 in an hour | |
| The middle round of 15 to 25 | 9,842 | 0.9 to 1.3 |
| The largest round so far | 23,799 | 2.2 to 3 |
| The first run, everything there is on 24 December 2026 | 126,943 | 11.5 to 16, in as many pieces as it takes |

Listing the index comes on top: 11 and 25 minutes, the two times it was tried on 26 December.

It takes about 4 GB of memory and 1 GB of disk (the models, the Python packages and
its own notes, about 0.6 KB a recording). No recording is written to the disk.
It costs nothing but the power: R2 charges nothing for what is fetched.

## Log

One JSON object a line in `logs/soundclocks.log`: `listed`, `worked`, `published`,
`waits` (recordings that could not be fetched), `left_out`, `taken_down`, `done`.
It names accounts and recorders, never a species. The exit code is 1 when something is left for the next run.
