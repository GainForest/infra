# soundclocks

Makes the soundclock of every recorder after each BioBlitz round: a recorder's
recordings drawn as one day of 24 hours, with how loud each band of pitch was
and the species a computer named. Nobody has to press anything. It publishes to
GainForest's own tables, which gainforest-app reads while its setting
`SOUNDCLOCKS` is `true`. It writes no public record.

It has run on **bumi-1** since 28 December 2026, in `~/Services/soundclocks`.

## What a run does

1. Asks the BioBlitz calendar which round closed last. A round counts as closed
   48 hours after its end, when its grace for late uploads has passed: Wednesday
   00:00 UTC. If that round is done already, the run ends there.
2. Lists every recorder and recording from the public index, not only those
   entered in the round. If the index gives fewer than it says it has, the run stops.
   A record it has and cannot give, as anyone can write a broken one, stops nothing:
   the log says `unread`, and no recorder that is still there is taken down.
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
5. Takes down the soundclock of a recorder that was deleted, and all of a community
   that left. If more than a tenth are gone in any other way, it takes that for a fault
   of the index: all stay up, and the log says `not_taken_down`.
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
again by the next run. Once that has failed on six dates (UTC), it counts as gone.

The rules are modelled in gainforest-app, `spec/Soundclock.tla`. Changing what is
worked out means changing `PIPELINE` in `soundclocks/state.py`, after which
everything is worked out again.

## Species that are left out

`soundclocks/may-show.json` lists the names that may be shown: 7,886 of the 11,725
the model knows. Page and tables say nothing of any other. A name has to pass both:

1. **Not at risk.** The IUCN Red List (July 2026) has it as Least Concern under the
   scientific name, as a synonym and under the English name. That leaves out what is
   threatened, near threatened, extinct or data deficient, and any name the Red List
   does not know.
2. **Not sought by trappers.** The page says where the recorder stands, and a common
   bird can be worth a lot in a cage. So these are left out too, 888 names:

| Left out | From |
| --- | --- |
| Every parrot and cockatoo | the order Psittaciformes in the Red List |
| Animals in CITES Appendix I | [Species+](https://www.speciesplus.net), 26 December 2026 |
| Songbirds in CITES Appendix II, and those split from one of them since | the same, and Juergens et al. (2021), below |
| 548 songbirds traded in numbers that may harm them | [A Global Assessment of Songbirds in Trade, Part 2](https://cites.org/eng/node/138343), BirdLife International for the CITES Secretariat (2023), table S1 |
| Songbirds harmed by trade or traded in high numbers; in Southeast Asia and Brazil also in moderate numbers, or seized, if mostly caught in the wild | Songbirds in Trade Database, in [Juergens et al. (2021)](https://doi.org/10.1016/j.dib.2021.107093) (CC BY 4.0) |
| Songbirds of Asia most threatened by trade, both tiers | [IUCN SSC Asian Songbird Trade Specialist Group](https://www.asiansongbirdtradesg.com/taxon-list), read 26 December 2026 |
| The 45 songbirds most seized in the Atlantic Forest of Brazil | [Ferrari et al. (2023)](https://doi.org/10.3389/ffgc.2023.930668), table 1 (CC BY 4.0) |

The lists are in `lists/`. One name in common is enough, since species get new names,
and a subspecies that is sold counts too, since a newer list may have it as a species.
Of a species with one subspecies or population on a list, the whole species stays out.

**Still shown:** the rest of CITES Appendix II, such as owls, birds of prey and
hummingbirds, and songbirds that are sold in low numbers only.

It is a list of what may be shown, so a species nobody thought of stays out by
itself, in every country. To renew it, about once a year:

```sh
curl -fLO https://hosted-datasets.gbif.org/datasets/iucn/iucn-latest.zip && unzip iucn-latest.zip -d iucn
set -e   # a download or a list that fails stops the rest
mkdir -p trade && .venv/bin/python -m pip install openpyxl
curl -fL -o trade/appendix-1.csv 'https://www.speciesplus.net/species/exports/download?data_type=Listings&filters%5Bdesignation%5D=cites&filters%5Bappendices%5D%5B%5D=I'
curl -fL -o trade/appendix-2.csv 'https://www.speciesplus.net/species/exports/download?data_type=Listings&filters%5Bdesignation%5D=cites&filters%5Bappendices%5D%5B%5D=II'
curl -fL -A Mozilla/5.0 -o trade/songbirds.xlsx https://ars.els-cdn.com/content/image/1-s2.0-S2352340921003772-mmc1.xlsx
curl -fL -A Mozilla/5.0 -o trade/synonyms.xlsx https://ars.els-cdn.com/content/image/1-s2.0-S2352340921003772-mmc3.xlsx
# cites.org refuses curl, so this is the Internet Archive's copy of the file.
curl -fL -o trade/long-list.xlsx 'https://web.archive.org/web/20251224182223id_/https://cites.org/sites/default/files/common/docs/meeting_info/songbirds/Supplementary%20material%20S1%20Table%20of%20priority%20songbirds.xlsx'
.venv/bin/python soundclocks/lists.py trade                # writes four of the lists
.venv/bin/python soundclocks/may_show.py iucn labels.txt   # labels.txt: the model's species list, one a line
```

`songbirds-asia-2025.txt` and `songbirds-brazil-2023.txt` are typed over from the
pages above: look there for changes. Change the dates in `lists.py` too.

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

## The dataset

What every recording came to is also kept in a **private** dataset on the Hugging Face Hub, `gainforest/soundclock-results`:
one row for each recording and model, with its time and place, the loudness, every species with its score, or why there is no
result. [`soundclocks/dataset-card.md`](soundclocks/dataset-card.md) has the columns, and is the page people see there.
It has no sound and no address of any. `state/` is the working copy and this is the lasting one.

- **When.** At the end of each run over everybody, after the soundclocks are published. Nothing that goes wrong there stops a
  run: the log says `dataset_failed`, and the next run sends what is missing. Without `HF_TOKEN` nothing is sent.
- **Private.** Before each write the job asks the Hub whether the dataset is private, and refuses if it is not or if the Hub does
  not say. It cannot make a dataset and never changes who sees one.
- **Files.** `data/<model>/<recorder>/<month>-<content>.parquet`, one for a recorder's rows of a month. The name says the
  content, so the list of files alone tells what is new, and a deletion costs one small file. No path or commit names anybody.
  126,500 recordings are about 10 MB in 130 files, sent in about 10 seconds.
- **Deletions.** What was deleted in the app, or left out, leaves with the next run. The dataset keeps **no earlier version**:
  after each commit the run has the Hub delete every content that the newest version does not name, for good, and looks again
  whether it did. A new commit alone, or a squashed history, [would leave it readable](https://huggingface.co/docs/hub/security-removing-sensitive-data).
  The Hub may show the bare names of old files, which say nothing, for about an hour more.
- **A fault of the index.** If more than a tenth of the recorders or rows are gone at once, they stay, and the log says
  `dataset_held`. A community that left whole counts as one. Once somebody has looked and they are gone indeed:
  `SOUNDCLOCKS_LET_GO=1 .venv/bin/python -m soundclocks.run --now`.
- **Another model.** A row belongs to a model and version. Give it an entry in `MODELS` (`soundclocks/dataset.py`) and a name of its own in
  the `pipeline` column of `settled`: it gets its own folder, and its own answer to what is new. Changing `PIPELINE` needs an entry too.

The rules are modelled in [`spec/Dataset.tla`](spec/Dataset.tla): an upload that failed or stopped half way, two runs at
once, and a deletion against an upload. **One machine sends.** With two, one could have the Hub delete what the other had just
sent and not yet listed. The next run would mend that, but a dataset that is always in step needs one sender.

```sh
java -cp tla2tools.jar tlc2.TLC -config OneMachine.cfg DatasetRuns.tla      # in spec/, two minutes; TwoMachines.cfg is the other
```

### Set it up

1. Sign in to huggingface.co as **gainforest**. [Make a new dataset](https://huggingface.co/new-dataset): name `soundclock-results`, **Private**.
2. [Make a token](https://huggingface.co/settings/tokens/new?tokenType=fineGrained&displayName=soundclocks-bumi-1&repos=dataset:gainforest/soundclock-results&repoPermissions=repo.write):
   fine-grained, with write access to that dataset and nothing else. Put it in `job.env` as `HF_TOKEN`, by hand, and nowhere else.
3. `.venv/bin/pip install -r requirements.txt`, then, with `job.env` read as in Setup:

```sh
.venv/bin/python -m soundclocks.dataset check   # writes a try file, replaces it and has the Hub delete both for good
.venv/bin/python -m soundclocks.run --now       # sends everything this machine has; it listens only to what is new
```

`check` has to say `"private": true`, `"for_this_dataset_only": true` and `"deleted_for_good": 2`. If it says that the token reaches
more, look at the token's page, and make it again if that is so.

### A new machine

Set it up as above, with the old one off, and take back what the dataset has before the first run, so nothing is listened to twice:

```sh
.venv/bin/python -m soundclocks.dataset restore
```

`state/` can be deleted and made again this way. The next run then publishes every soundclock once more, unchanged.

## How it stands

`python -m soundclocks.status` prints one line of JSON: whether a run is going, how the last one ended and what it left waiting,
the day that is done, and whether the dataset is in step. Counts only, never an account, a recorder, a place or a species.
The button of the sims (pi-durable-sims-ext, `soundclocks`) reads it. It comes from `state/last.json`, which each run over everybody writes.

## Where it runs, and how long

On **bumi-1**. bumi-0 answers the index for every app, and this takes most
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
| The first run, on 27 December 2026, with 103,839 of them listened to before | 126,121 | 6.8 |

Listing the index comes on top: 11 and 25 minutes on 26 December, under one minute since.

BirdNET 3.0 had listened to most recordings on 24 and 25 December, in a run of the lab's own.
`first-run.py` took those results and fetched the files for their loudness alone. It is kept as a
record of how the first soundclocks were made: `earlier/`, which it reads, is on bumi-1 only.

It takes about 4 GB of memory and 1 GB of disk (the models, the Python packages and
its own notes, about 0.6 KB a recording). No recording is written to the disk.
It costs nothing but the power: R2 charges nothing for what is fetched.

## Log

One JSON object a line in `logs/soundclocks.log`: `listed`, `worked`, `published`,
`waits` (recordings that could not be fetched), `left_out`, `taken_down`,
`not_taken_down`, `unread`, `kept` (nothing the index gave can be drawn, and what is up is still there), `done`.
It names accounts and recorders, never a species. The exit code is 1 when something is left for the next run.
It is 0 after `not_taken_down` too: what may be gone is looked at again after the next round, or with `--now`.
