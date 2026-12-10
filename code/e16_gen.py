#!/usr/bin/env python3
"""E16: the missing cell of the 2x2.

F1 compares three notes that carry the same operands and result:
  min   operator + operand labels  (paper: 98)
  cmp   selected value + comparison (paper: 58)
  pad   selected value + neutral restate (paper: 58)
E16 adds the fourth cell: operator WITHOUT operand labels,
  nolabel  min(520, 450) x 4 days = 1800
so the 2x2 over (operator present?) x (labels present?) is complete.

Uses the frozen f1_items.jsonl; only the rendering changes.
"""
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from f1_gen import LABELS, PER_DIEM, TIERS  # noqa: E402

SRC = Path("data/f1/items.jsonl")
OUT = Path("data/e16/items.jsonl")
OUT.parent.mkdir(parents=True, exist_ok=True)


def render_nolabel(item: dict) -> str:
    c, lab = item["case"], LABELS[item["template"]]
    d, r, f, cap = c["days"], c["rate"], c["flight"], c["cap"]
    fcap = TIERS[c["tier"]][1]
    old = item["old"]
    return "\n".join([
        f"{lab['hotel']} = min({r}, {cap}) × {d} 天 = {old['hotel']}",
        f"{lab['per']} = {PER_DIEM} × {d} 天 = {old['per']}",
        f"机票 = min({f}, {fcap}) = {old['flight']}",
        f"{lab['total']} = {old['hotel']} + {old['per']} + {old['flight']} = {old['total']}",
    ])


rows = []
for line in SRC.open(encoding="utf-8"):
    it = json.loads(line)
    it["notes"]["nolabel"] = render_nolabel(it)
    it["chars"]["nolabel"] = len(it["notes"]["nolabel"])
    rows.append(it)

with OUT.open("w", encoding="utf-8") as fh:
    for r in rows:
        fh.write(json.dumps(r, ensure_ascii=False) + "\n")

for k in ("min", "nolabel", "pad", "cmp"):
    v = [r["chars"][k] for r in rows]
    print(f"{k:8s} mean {sum(v)/len(v):6.1f}  min {min(v)}  max {max(v)}")
print("wrote", len(rows), "->", OUT)
