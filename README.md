# gainforest-infra

Operational tooling for GainForest that runs outside the web app.

| Directory | What it does | Where it runs |
|---|---|---|
| [`audio-archive/`](audio-archive/) | Backs up AudioMoth original recordings from Cloudflare R2 to the shared archive bucket | bumi-0, hourly via launchd |
| [`soundclocks/`](soundclocks/) | Makes each recorder's soundclock after a BioBlitz round, with BirdNET 3.0 | bumi-1, hourly via launchd |
| [`hyperindex-lexicons/`](hyperindex-lexicons/) | Full Lexicon set for the GainForest Hyperindex (api-hi), with build, check, and upload scripts | run by hand |
| [`hyperindex-lexicon-updates/`](hyperindex-lexicon-updates/) | Lexicon zips and upload scripts applied to the GainForest Hyperindex (api-hi) | run by hand |
| [`marketing/`](marketing/) | Prompts for making films and other material from communities' own data: [the soundclock film](marketing/soundclock-film.md) | given to a coding agent by hand |
