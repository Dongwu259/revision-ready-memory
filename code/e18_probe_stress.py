#!/usr/bin/env python3
"""E18: stress-test the rule-identity audit beyond the two fixed probes.

The paper audits identity by executing a stored expression on two hidden premises
(actual 100 / cap 300, and actual 300 / cap 100, both with days = 1) and requiring
both results to match the intended rule's. Two probes leave blind spots: they never
vary days, never test equality, never test extremes. E18 re-runs the same audit with
ten probes and asks how many "identity" verdicts survive.

Sources compared (no model calls; expressions are executed directly):
  writer   400 items, data/e4/pred_writer.jsonl (field 5 of `values`)
  selector 400 items, results/grammar.jsonl (`picked`)
  oracle   the intended rule itself (sanity: must be 100% under every probe set)

Usage (from the release root): python3 code/e18_probe_stress.py
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "code"))
from e2_rulecheck import eval_rule  # noqa: E402

ORIG = [
    {"actual_price": 100.0, "cap": 300.0, "days": 1.0},
    {"actual_price": 300.0, "cap": 100.0, "days": 1.0},
]

STRESS = ORIG + [
    {"actual_price": 200.0, "cap": 200.0, "days": 1.0},   # equality, days 1
    {"actual_price": 50.0, "cap": 300.0, "days": 3.0},    # low actual, days 3
    {"actual_price": 900.0, "cap": 300.0, "days": 3.0},   # high actual, days 3
    {"actual_price": 100.0, "cap": 50.0, "days": 2.0},    # low cap, days 2
    {"actual_price": 100.0, "cap": 900.0, "days": 2.0},   # high cap, days 2
    {"actual_price": 500.0, "cap": 200.0, "days": 5.0},   # days 5, cap binds
    {"actual_price": 150.0, "cap": 600.0, "days": 5.0},   # days 5, actual binds
    {"actual_price": 250.0, "cap": 250.0, "days": 4.0},   # equality, days 4
]

GOLD = {"min": "min(actual_price,cap)*days", "cap": "cap*days", "actual": "actual_price*days"}


def sig(rule: str, probes):
    try:
        return tuple(round(eval_rule(rule, dict(p)), 6) for p in probes)
    except Exception:
        return None


def audit(cands, golds, labels, probes, tag):
    n = len(cands)
    ok = 0
    fails = Counter()
    for c, g, lab in zip(cands, golds, labels):
        s, gs = sig(c, probes), sig(g, probes)
        if s is not None and s == gs:
            ok += 1
        else:
            # first probe at which the candidate diverges (or unparseable)
            if s is None:
                fails["unparseable"] += 1
                continue
            for i, (x, y) in enumerate(zip(s, gs)):
                if abs(x - y) > 1e-6:
                    fails[f"probe{i+1}"] += 1
                    break
    print(f"  {tag:10s} identity={ok:3d}/{n} = {100*ok/n:5.1f}%   breaks: {dict(fails)}")
    return ok


def main() -> None:
    e4_items = [json.loads(l) for l in open(ROOT / "data/e4/test.jsonl", encoding="utf-8")]
    e4_preds = [json.loads(l) for l in open(ROOT / "data/e4/pred_writer.jsonl", encoding="utf-8")]
    gram = [json.loads(l) for l in open(ROOT / "results/grammar.jsonl", encoding="utf-8")]

    writer_c = [p["values"][5] for p in e4_preds]
    writer_g = [p["gold_values"][5] for p in e4_preds]
    writer_lab = [it["rule"] for it in e4_items]
    sel_c = [g["picked"] for g in gram]
    sel_g = [GOLD[g["rule"]] for g in gram]
    sel_lab = [g["rule"] for g in gram]

    print("writer (400 paired items, e4):")
    audit(writer_c, writer_g, writer_lab, ORIG, "2 probes")
    audit(writer_c, writer_g, writer_lab, STRESS, "10 probes")

    print("selector (400 grammar items):")
    audit(sel_c, sel_g, sel_lab, ORIG, "2 probes")
    audit(sel_c, sel_g, sel_lab, STRESS, "10 probes")

    amb_items = [json.loads(l) for l in open(ROOT / "data/e3a/test.jsonl", encoding="utf-8")]
    amb_preds = [json.loads(l) for l in open(ROOT / "data/e3a/pred_4b.jsonl", encoding="utf-8")]
    amb_c = [p["values"][5] for p in amb_preds]
    amb_g = [GOLD[it["hidden"]] for it in amb_items]
    amb_lab = [it["hidden"] for it in amb_items]

    print("ambiguous writer (300 items, e3a):")
    audit(amb_c, amb_g, amb_lab, ORIG, "2 probes")
    audit(amb_c, amb_g, amb_lab, STRESS, "10 probes")

    print("oracle sanity (gold vs gold):")
    audit(writer_g, writer_g, writer_lab, STRESS, "10 probes")

    print("blind-spot check (synthetic, not in the data):")
    gold = GOLD["min"]
    for cand in ("min(actual_price,cap)", "cap*days", "min(actual_price,cap)*days"):
        a = sig(cand, ORIG) == sig(gold, ORIG)
        b = sig(cand, STRESS) == sig(gold, STRESS)
        print(f"  {cand:32s} 2-probe identity={a}  10-probe identity={b}")

    print("\nidentity by intended rule (10 probes):")
    for tag, cands, golds, labels in (("writer", writer_c, writer_g, writer_lab),
                                      ("selector", sel_c, sel_g, sel_lab)):
        per = {}
        for c, g, lab in zip(cands, golds, labels):
            ok = 1 if (sig(c, STRESS) is not None and sig(c, STRESS) == sig(g, STRESS)) else 0
            a, b = per.get(lab, (0, 0))
            per[lab] = (a + ok, b + 1)
        print(f"  {tag}: " + "  ".join(f"{k} {v[0]}/{v[1]}" for k, v in sorted(per.items())))


if __name__ == "__main__":
    main()
