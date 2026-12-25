#!/usr/bin/env python3
"""Recompute the LP headline, joint table and post-hoc 78/22 split.

Uses only frozen items and frozen model runs in data/lp; no model or API call.
The five conditions are:
  full       = kept rows of runs/full.jsonl
  no note    = dropped rows of runs/full.jsonl
  summary120 = runs/summary120.jsonl
  summary30  = runs/summary30.jsonl
  rag        = runs/rag.jsonl
"""
from __future__ import annotations
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LP = ROOT / "data" / "lp"

def load(path, cond=None):
    rows = [json.loads(l) for l in (LP / path).open(encoding="utf-8")]
    if cond is not None:
        rows = [r for r in rows if r["condition"] == cond]
    out = {r["item_id"]: r for r in rows}
    assert len(out) == len(rows), f"duplicate item IDs in {path}"
    return out

def number(text):
    text = (text or "").replace("，", ",")
    nums = re.findall(r"-?\d[\d,]*", text)
    return float(nums[-1].replace(",", "")) if nums else None

items = {r["id"]: r for r in (json.loads(l) for l in (LP / "items_200.jsonl").open(encoding="utf-8"))}
raw_full = [json.loads(l) for l in (LP / "runs/full.jsonl").open(encoding="utf-8")]
assert len(items) == 200
assert len(raw_full) == 400
assert {r["condition"] for r in raw_full} == {"kept", "dropped"}
conds = {
    "full": load("runs/full.jsonl", "kept"),
    "summary120": load("runs/summary120.jsonl"),
    "summary30": load("runs/summary30.jsonl"),
    "rag": load("runs/rag.jsonl"),
    "none": load("runs/full.jsonl", "dropped"),
}
for name, d in conds.items():
    assert len(d) == 200, name
    assert set(d) == set(items), name

def old_target(it):
    if it["domain"] == "planning":
        return float(it["derived"]["grand_total"])
    if it["domain"] == "config":
        return float(it["derived"]["page_size"])
    return None

def changed(it):
    if it["domain"] not in ("planning", "config"):
        return None
    return abs(old_target(it) - float(it["counterfactual"]["expect"]["value"])) > 1e-9

summary = {}
for name, d in conds.items():
    summary[name] = {
        "t5": sum(bool(r["probe_ok"]) for r in d.values()),
        "t6": sum(bool(r["cf_ok"]) for r in d.values()),
    }

# Expected paper values (v4 second-round revision).
assert summary["full"] == {"t5": 200, "t6": 182}
assert summary["summary120"] == {"t5": 200, "t6": 175}
assert summary["summary30"] == {"t5": 196, "t6": 124}
assert summary["rag"] == {"t5": 140, "t6": 127}
assert summary["none"] == {"t5": 0, "t6": 57}

s30 = conds["summary30"]
joint = {
    "both": sum(bool(r["probe_ok"]) and bool(r["cf_ok"]) for r in s30.values()),
    "t5_only": sum(bool(r["probe_ok"]) and not bool(r["cf_ok"]) for r in s30.values()),
    "t6_only": sum(not bool(r["probe_ok"]) and bool(r["cf_ok"]) for r in s30.values()),
    "neither": sum(not bool(r["probe_ok"]) and not bool(r["cf_ok"]) for r in s30.values()),
}
assert joint == {"both": 120, "t5_only": 76, "t6_only": 4, "neither": 0}, joint

# Post-hoc split: planning/config target changes under T6, from frozen target values only.
changed_ids = [i for i, it in items.items() if changed(it) is True]
unchanged_ids = [i for i, it in items.items() if changed(it) is False]
assert len(changed_ids) == 78 and len(unchanged_ids) == 22
# Per-domain counts.
for dom, n in (("planning", 50), ("config", 50)):
    assert sum(1 for i in items if items[i]["domain"] == dom) == n
split = {}
for label, ids in (("changed", changed_ids), ("unchanged", unchanged_ids)):
    split[label] = {
        "n": len(ids),
        "short_t6": sum(bool(conds["summary30"][i]["cf_ok"]) for i in ids),
        "full_t6": sum(bool(conds["full"][i]["cf_ok"]) for i in ids),
    }
assert split["changed"] == {"n": 78, "short_t6": 2, "full_t6": 61}, split
assert split["unchanged"] == {"n": 22, "short_t6": 22, "full_t6": 21}, split
assert {d: sum(1 for i in changed_ids if items[i]["domain"] == d) for d in ("planning", "config")} == {"planning": 35, "config": 43}

# Errors in the changed group: exactly the old target vs other failures.
exact_old = other = 0
for i in changed_ids:
    r = s30[i]
    if r["cf_ok"]:
        continue
    trace = r.get("trace") or []
    ans = number(trace[-1].get("answer", "")) if trace else None
    if ans is not None and abs(ans - old_target(items[i])) < 1e-9:
        exact_old += 1
    else:
        other += 1
assert exact_old == 66 and other == 10, (exact_old, other)
# All joint failures sit in the changed group; unchanged group has no T5/T6 failures in summary.
assert all(conds["summary30"][i]["probe_ok"] and conds["summary30"][i]["cf_ok"] for i in unchanged_ids)
assert all(conds["summary30"][i]["probe_ok"] for i in changed_ids)
assert all(conds["full"][i]["probe_ok"] for i in items)

print("LP conditions (T5/T6):")
for name in ("full", "summary120", "summary30", "rag", "none"):
    print(f"  {name:10s} {summary[name]['t5']:3d}/200  {summary[name]['t6']:3d}/200")
print("Summary joint (both/T5-only/T6-only/neither):", joint["both"], joint["t5_only"], joint["t6_only"], joint["neither"])
print("Target-change split:")
for label in ("changed", "unchanged"):
    x = split[label]
    print(f"  {label:9s} n={x['n']:3d} short={x['short_t6']:2d} full={x['full_t6']:2d}")
print("Changed-group short errors: exactly-old", exact_old, "other", other)
print("LP recount checks: PASS")
