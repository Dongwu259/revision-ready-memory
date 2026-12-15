#!/usr/bin/env python3
"""E17 evaluation: per-seed accuracy, paired win/loss, and stratified breakdown.

Usage:
  python3 e17_eval.py --items e17/items_20261213.jsonl e17/items_20261214.jsonl e17/items_20261215.jsonl \
      --runs runs/e17_20261213.jsonl runs/e17_20261214.jsonl runs/e17_20261215.jsonl
"""
from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path

CONDS = ("sel", "cmp", "rule", "nrule")


def load(paths):
    out = []
    for p in paths:
        with open(p, encoding="utf-8") as fh:
            out.extend(json.loads(l) for l in fh)
    return out


def boot_ci(pairs, n_boot=2000, seed=0):
    """pairs: list of (a_ok, b_ok) -> CI for mean(a) - mean(b)."""
    rng = random.Random(seed)
    diffs = []
    n = len(pairs)
    for _ in range(n_boot):
        s = 0
        for _ in range(n):
            a, b = pairs[rng.randrange(n)]
            s += int(a) - int(b)
        diffs.append(s / n)
    diffs.sort()
    return diffs[int(0.025 * n_boot)], diffs[int(0.975 * n_boot)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", nargs="+", required=True)
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()

    meta = {}
    for row in load(args.items):
        meta[row["id"]] = {"seed": row.get("seed"), "template": row.get("template"),
                           "order": row.get("order", "?"), "switch": row.get("switch")}

    rows = [r for r in load(args.runs) if r.get("condition") in CONDS]
    rows = [dict(r, **meta.get(r["item_id"], {})) for r in rows]
    by_cond = defaultdict(list)
    for r in rows:
        by_cond[r["condition"]].append(r)

    print("== accuracy by condition")
    for c in CONDS:
        rs = by_cond[c]
        if not rs:
            continue
        ok = sum(bool(r["hotel_ok"]) for r in rs)
        print(f"  {c:6s} n={len(rs):4d} acc={100*ok/len(rs):5.1f}  stale={sum(bool(r['stale']) for r in rs)}")

    print("== accuracy by condition x seed")
    seeds = sorted({r["seed"] for r in rows if r.get("seed") is not None})
    for s in seeds:
        line = f"  seed {s}: "
        for c in CONDS:
            rs = [r for r in by_cond[c] if r.get("seed") == s]
            if rs:
                line += f"{c}={100*sum(bool(r['hotel_ok']) for r in rs)/len(rs):5.1f}  "
        print(line)

    print("== paired contrasts (per item, 95% bootstrap CI)")
    per_item = defaultdict(dict)
    for r in rows:
        per_item[r["item_id"]][r["condition"]] = bool(r["hotel_ok"])
    for a, b in (("rule", "sel"), ("rule", "nrule"), ("cmp", "sel")):
        pairs = [(d[a], d[b]) for d in per_item.values() if a in d and b in d]
        if not pairs:
            continue
        wins = sum(1 for x, y in pairs if x and not y)
        loss = sum(1 for x, y in pairs if y and not x)
        diff = 100 * sum(int(x) - int(y) for x, y in pairs) / len(pairs)
        lo, hi = boot_ci(pairs)
        print(f"  {a} - {b}: {diff:+5.1f} pts  (win {wins} / loss {loss} / n {len(pairs)}), CI [{100*lo:+5.1f}, {100*hi:+5.1f}]")

    print("== rule accuracy by template / order")
    for key in ("template", "order"):
        vals = sorted({r.get(key, "?") for r in by_cond["rule"]})
        for v in vals:
            rs = [r for r in by_cond["rule"] if r.get(key) == v]
            if rs:
                print(f"  {key}={v}: n={len(rs)} rule_acc={100*sum(bool(r['hotel_ok']) for r in rs)/len(rs):5.1f}")

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
