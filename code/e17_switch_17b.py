#!/usr/bin/env python3
"""E17 reanalysis: stratify the label effect by binding switch and operand order.

The E17 generator alternated switch every item and order every five items, so
the two factors are correlated: price_first has 90/150 switch items,
cap_first 60/150. This script reports the switch-stratified accuracies and the
paired rule-minus-nrule contrasts within switch and non-switch items.

Run from the release root: python3 code/e17_switch_17b.py
"""
from __future__ import annotations

import glob
import json
import random
from collections import defaultdict


def boot(pairs, n_boot=2000, seed=0):
    rng = random.Random(seed)
    ds = []
    for _ in range(n_boot):
        s = 0
        for _ in range(len(pairs)):
            a, b = pairs[rng.randrange(len(pairs))]
            s += int(a) - int(b)
        ds.append(s / len(pairs))
    ds.sort()
    return ds[int(0.025 * n_boot)], ds[int(0.975 * n_boot)]


def main() -> None:
    items = {}
    for f in glob.glob("data/e17/items_*.jsonl"):
        for r in map(json.loads, open(f, encoding="utf-8")):
            items[r["id"]] = r
    rows = []
    for f in glob.glob("results/e17_17b/e17_17b_*.jsonl"):
        rows += [json.loads(l) for l in open(f, encoding="utf-8")]

    print("joint counts (switch, order):")
    cnt = defaultdict(int)
    for it in items.values():
        cnt[(it["switch"], it["order"])] += 1
    for k, v in sorted(cnt.items()):
        print(" ", k, v)

    for cond in ("rule", "nrule", "sel", "cmp"):
        print(f"\n== {cond}")
        tab = defaultdict(lambda: [0, 0, 0])
        for r in rows:
            if r["condition"] != cond:
                continue
            it = items[r["item_id"]]
            k = (it["switch"], it["order"])
            tab[k][0] += 1
            tab[k][1] += int(r["all_ok"])
            tab[k][2] += int(r["stale"])
        for k, v in sorted(tab.items()):
            print(f"  switch={k[0]!s:5s} {k[1]:11s} n={v[0]:3d} acc={100*v[1]/v[0]:5.1f} stale={v[2]}")

    per = defaultdict(dict)
    for r in rows:
        per[(r["item_id"], r["condition"])] = r["all_ok"]
    for sw in (True, False):
        ids = [i for i, it in items.items() if it["switch"] is sw]
        pairs = []
        for i in ids:
            if (i, "rule") in per and (i, "nrule") in per:
                pairs.append((per[(i, "rule")], per[(i, "nrule")]))
        diff = 100 * sum(int(a) - int(b) for a, b in pairs) / len(pairs)
        lo, hi = boot(pairs)
        wins = sum(1 for a, b in pairs if a and not b)
        loss = sum(1 for a, b in pairs if b and not a)
        print(f"rule-nrule switch={sw}: {diff:+.1f} (win {wins}/loss {loss}) "
              f"CI [{100*lo:+.1f},{100*hi:+.1f}]")


if __name__ == "__main__":
    main()
