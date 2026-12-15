#!/usr/bin/env bash
# E17: three-seed replication of the note-format ablation.
# Run from the release root; set MODEL to a local Qwen3-4B path.
# The frozen outputs are already in results/e17/; this regenerates them on a GPU.
set -euo pipefail
MODEL="${MODEL:-/path/to/Qwen3-4B}"
for s in 20261213 20261214 20261215; do
  python3 code/f1_run.py --items "data/e17/items_${s}.jsonl" --backend local \
    --model "$MODEL" --conditions rule,nrule,sel,cmp --field hotel \
    --out "results/e17/e17_${s}.jsonl"
done
