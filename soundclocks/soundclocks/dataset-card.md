---
pretty_name: What GainForest's recorders heard
viewer: false
tags:
- bioacoustics
- soundscape
- birdnet
configs:
- config_name: birdnet-3.0
  default: true
  data_files: data/birdnet-3.0-1/*/*.parquet
---

# What GainForest's recorders heard

What a computer made of each recording that people uploaded to [GainForest](https://www.gainforest.app) from a recorder they
set out: which species a model named in it, how loud each band of pitch was, when and where it was made, or why there is no
result. **No sound is in here, and no address of any.**

**Private, for good.** Rows say exactly where a recorder stands and name species that people hunt. Do not make this
dataset public, and do not pass on its files.

**Machine-made.** No person checked these names. A score is the model's own and no probability. Species are named wherever
the recorder stands: nothing was left out for being unlikely there.

```python
from datasets import load_dataset
rows = load_dataset("gainforest/soundclock-results", "birdnet-3.0", split="train")   # needs a token that reads it
```

## One row

One model on one recording. A recording has one row for each model, and for each version of it.

| Column | What it is |
| --- | --- |
| `recording`, `account`, `recorder` | The keys of the public records: of the recording, of whose it is, and of the recorder |
| `content` | The content ID of the copy the account keeps of the file. The same file uploaded twice has the same one |
| `recorded_at` | When it began, UTC, to the minute |
| `latitude`, `longitude` | Where the recorder stands, as it was entered. Empty where nobody said |
| `model`, `model_version` | Such as BirdNET, 3.0 |
| `pipeline` | The version of everything that made the row. Never compare or mix rows of two |
| `window_seconds` | How much sound the model takes at a time |
| `score_floor`, `voice_floor` | The lowest score that was kept of a species, and of a voice |
| `every_species` | Whether every species over the floor was kept. `false`: an earlier version of the job kept only the species it was sure it could show, so a species that is missing says nothing |
| `why_no_result` | Empty where there is a result. Else why not, such as a file that is no recording, is shorter than 30 seconds or is gone |
| `sample_rate` | Of the file, in Hz |
| `voice` | Whether a person's voice may be in it, at a very low floor, so `true` is often a mistake. What was said is nowhere |
| `loudness` | Five numbers, for five bands of pitch: up to 250 Hz, 1 kHz, 3 kHz, 8 kHz, and above. How far the loudest of each stood out from its own background noise, in the whole numbers the app draws a soundclock from |
| `loudness_method` | The version of that measure |
| `heard` | A list: `scientific` and `english` name, `score`, and the `second` in the recording where the window begins. A species may come more than once. With BirdNET 3.0 at floor 0.5 it comes once, where the model was surest |

An empty `heard` with `why_no_result` empty means that the model named nothing over the floor. It does not mean silence.

## What leaves

A recording, a recorder or a community that is deleted in the app leaves with the next run, usually within a day, and so
does a community that asked to be left out. Its rows leave the earlier versions too: this dataset keeps none. So a revision
you note down is gone soon. Note the date, and do not keep copies: whoever deletes a recording means yours too.

One file holds one recorder's rows of a month and a model. Its name ends with a digest of its content.

Made each day by [`soundclocks`](https://github.com/GainForest/infra/tree/main/soundclocks), which overwrites this page
and everything else that is changed here by hand.
