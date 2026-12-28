#!/bin/sh
# The first run over every recorder (first-run.py). What could not be fetched is asked for again after a quarter of an hour, up to eight times.
cd "$(dirname "$0")"; set -a; . ./job.env; set +a
for turn in 1 2 3 4 5 6 7 8; do
  nice -n 19 .venv/bin/python first-run.py --now && exit 0
  sleep 900
done
