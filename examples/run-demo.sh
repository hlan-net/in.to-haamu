#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
python3 haamu-sandbox/main.py init
python3 in.haamu/main.py \
  --hints examples/hints.json --policy examples/policy.json \
  --goal "Move from cell 0 to cell 3 and observe the final position" \
  --script examples/demo.json
python3 haamu-sandbox/main.py inspect
