#!/bin/sh
# One community, now: ./run-one.sh <did>
cd "$(dirname "$0")"; set -a; . ./job.env; set +a
exec nice -n 15 .venv/bin/python -m soundclocks.run --now --only "$1"
