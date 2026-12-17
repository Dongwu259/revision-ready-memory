#!/usr/bin/env bash
# E17: three-seed 1.7B replication of the note-format ablation.
# Run from the release root; set MODEL to a local Qwen3-1.7B path.
# The frozen outputs are already in results/e17_17b/.
set -euo pipefail
MODEL="${MODEL:-/path/to/Qwen3-1.7B}"
for s in 20261213 20261214 20261215; do
  python3 code/f1_run.py --items "data/e17/items_${s}.jsonl" --backend local \
    --model "$MODEL" --conditions rule,nrule,sel,cmp --field hotel \
    --out "results/e17_17b/e17_17b_${s}.jsonl"
done
