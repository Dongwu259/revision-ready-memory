#!/usr/bin/env bash
# Reproduce the headline numbers. Run from the release root: bash run/reproduce.sh
set -euo pipefail
export PYTHONPATH="$(pwd)/code:${PYTHONPATH:-}"

echo "[1] rule-identity audit, grammar selector (expect ALL identity 65; min 100, cap 3, actual 91)"
python3 code/e3_audit.py --pred data/e3d/grammar.jsonl --items data/e3d/test.jsonl --rule-source picked

echo "[2a] grammar-trained writer, seen rules (expect identity 100)"
python3 code/e3_audit.py --pred data/e3m/pred_test.jsonl --items data/e3m/test.jsonl

echo "[2b] grammar-trained writer, held-out operator max (expect parseable 75, identity 53; corrected parser)"
python3 code/e3_audit.py --pred data/e3m/pred_max.jsonl --items data/e3m/max_test.jsonl

echo "[3] paired-dependency scorer: self-check + saved ledgers (expect PASS, pairs 68/100)"
python3 code/e7_check.py

echo "[4] ambiguity: rule-set writer output sizes (expect amb 150/150 two-member)"
python3 - <<'PY'
import json
from collections import Counter
sizes = Counter(len([m for m in (json.loads(l)["values"][5] or "").split("|") if m.strip()])
                for l in open("results/pred_amb.jsonl", encoding="utf-8"))
print("amb", dict(sizes))
PY

echo "[5] E8 data self-check (expect 0 problems)"
python3 code/e8_check.py --dir data/e8

echo "[6] E8 reviser vs untuned baseline (expect tuned 100/100/95, base 38/46/34)"
for split in id chain ood; do
  echo "-- $split base"
  python3 code/e8_eval.py --data data/e8/test_$split.jsonl --pred results/e8/base_$split.jsonl
  echo "-- $split tuned"
  python3 code/e8_eval.py --data data/e8/test_$split.jsonl --pred results/e8/tuned_$split.jsonl
done
echo "-- hard (5 steps, tuned)"
python3 code/e8_eval.py --data data/e8/test_hard.jsonl --pred results/e8/pred_hard.jsonl

echo "[7] E8 true rollout (expect tuned 89/90 chains, base 17/90)"
python3 - <<'PY'
import json
for name in ("tuned", "base"):
    rows = [json.loads(l) for l in open(f"results/e8/rollout_{name}.jsonl", encoding="utf-8")]
    chains = {}
    for r in rows:
        chains.setdefault(r["chain"], []).append(r["exact"])
    full = sum(all(v) for v in chains.values())
    print(name, "chains_all_exact", full, "/", len(chains))
PY

echo "[8] E9 wrong-rule robustness (expect conflict detect 9, malformed 34; consistent 100)"
python3 - <<'PY2'
import json
rows = [json.loads(l) for l in open("results/e9/out.jsonl", encoding="utf-8")]
for kind in ("consistent", "conflict", "malformed"):
    rs = [r for r in rows if r["kind"] == kind]
    print(kind, "n", len(rs), "detect_ok", round(100*sum(r["det_ok"] for r in rs)/len(rs)),
          "gold", round(100*sum(r["gold"] for r in rs)/len(rs)))
PY2

echo "[9] E10 mixed update+verify adapter (expect detect 98/100, update 100; e9-4b untuned 9/34)"
python3 - <<'PY2'
import json
rows = [json.loads(l) for l in open("results/e9/out_e10.jsonl", encoding="utf-8")]
for kind in ("consistent", "conflict", "malformed"):
    rs = [r for r in rows if r["kind"] == kind]
    print(kind, "detect_ok", round(100*sum(r["det_ok"] for r in rs)/len(rs)))
PY2

echo "[10] E11 conditional policy (expect consistent update 100 / false refusal 0; conflict+malformed refused 100)"
python3 - <<'PY2'
import json
rows = [json.loads(l) for l in open("results/e11/pred_e9.jsonl", encoding="utf-8")]
kinds = [json.loads(l)["kind"] for l in open("data/e9/test.jsonl", encoding="utf-8")]
from collections import Counter
ref = Counter()
for r, k in zip(rows, kinds):
    raw = (r.get("raw") or "").strip().upper()
    ref[(k, raw.startswith("INCONSISTENT"))] += 1
for k in ("consistent", "conflict", "malformed"):
    tot = ref[(k, True)] + ref[(k, False)]
    print(k, "n", tot, "refused", round(100*ref[(k, True)]/tot))
PY2

echo "[11] E11 strict + split audit (expect standalone refusals 683, exact controls 346, non-overlap update 209/209)"
python3 - <<'PY2'
import json
train = set(json.loads(l)["prompt"] for l in open("data/e8/train.jsonl"))
items = [json.loads(l) for l in open("data/e9/test.jsonl")]
preds = [json.loads(l) for l in open("results/e11/pred_e9.jsonl")]
ref = [r for r, it in zip(preds, items) if (r.get("raw") or "").strip().upper().startswith("INCONSISTENT")]
print("refused", len(ref), "standalone", sum(1 for r in ref if "=" not in (r.get("raw") or "")))
for split in ("test_id",):
    rows = [json.loads(l) for l in open(f"data/e8/{split}.jsonl")]
    print(split, "prompts also in train:", sum(1 for r in rows if r["prompt"] in train), "/", len(rows))
PY2

echo "[12] E12 natural-trace pilot, n=219 (expect flash 52/51/52; 4B 6/8/10)"
python3 - <<'PY2'
import json
for f, name, key in (("results/e12/read200.jsonl", "flash", "mem"), ("results/e12/read4b200.jsonl", "4B", "mem")):
    rows = [json.loads(l) for l in open(f, encoding="utf-8")]
    for k in ("raw", "ledger_mech", "ledger_sym"):
        rs = [r for r in rows if r[key] == k]
        print(name, k, round(100*sum(r["ok"] for r in rs)/len(rs)))
PY2

echo "[13] E12 hidden-question variant (expect flash 40/26/23; 4B 5/6/6)"
python3 - <<'PY2'
import json
for f, name in (("results/e12/hidden_flash.jsonl", "flash"), ("results/e12/hidden4b.jsonl", "4B")):
    rows = [json.loads(l) for l in open(f, encoding="utf-8")]
    for k in ("raw", "ledger_mech", "ledger_sym"):
        rs = [r for r in rows if r["mem"] == k]
        print(name, k, round(100*sum(r["ok"] for r in rs)/len(rs)))
PY2

echo "[14] E13 long-horizon retention (expect none 100/100; fold/state/ruleonly 0; premise_lru 11)"
python3 - <<'PY2'
import json
for pol in ("none", "fold", "state", "premise_lru", "ruleonly"):
    rows = [json.loads(l) for l in open(f"results/e13/res_{pol}.jsonl", encoding="utf-8")]
    pre = [r for r in rows if r["step"] < 10]; post = [r for r in rows if r["step"] >= 10]
    print(pol, "pre", round(100*sum(r["exact"] for r in pre)/len(pre)),
          "post", round(100*sum(r["exact"] for r in post)/len(post)))
PY2

echo "[15] E14 observation-based identifiability (expect random 38/78%, balanced 100% at k=2)"
PYTHONPATH=code python3 code/e14_eval.py --items data/e14/items.jsonl
PYTHONPATH=code python3 code/e14_eval.py --items data/e14/items_bal.jsonl

echo "[16] E15 notation gradient (expect A 91, B 98, C 0, D 82)"
python3 - <<'PY2'
import json
for f in ("A","B","C","D"):
    rows=[json.loads(l) for l in open(f"results/e15/read4b_{f}.jsonl", encoding="utf-8")]
    print(f, round(100*sum(r["ok"] for r in rows)/len(rows)))
PY2

echo "[17] E16 fourth note arm (4B: 98/80/58; 1.7B: 65/55/49)"
python3 - <<'PY2'
import json
for name, f in (("4B", "results/e16/out.jsonl"), ("1.7B", "results/e16/out_17b.jsonl")):
    rows=[json.loads(l) for l in open(f, encoding="utf-8")]
    for cond in ("min","nolabel","pad"):
        rs=[r for r in rows if r["condition"]==cond]
        ok=sum(r["hotel_ok"] for r in rs)
        print(name, cond, ok, "/", len(rs), "stale", sum(r["stale"] for r in rs))
PY2

echo "[18] Table 3 identity audit (expect writer 374/400 identity, 345 revision, 0 right-wrong-rule)"
python3 - <<'PY2'
import json
for name, f in (("writer", "data/e4/read_writer.jsonl"), ("oracle", "data/e4/read_oracle.jsonl")):
    rows=[json.loads(l) for l in open(f, encoding="utf-8")]
    n=len(rows)
    ident=sum(bool(r["identity"]) for r in rows); rev=sum(bool(r["rev_ok"]) for r in rows)
    bad=sum(1 for r in rows if r["rev_ok"] and not r["identity"])
    print(name, "identity", ident, "/", n, "revision", rev, "/", n, "right-wrong-rule", bad)
PY2

echo "[19] E17 three-seed replication (expect rule 97.0, unlabeled 82.3, selected 59.7, comparison 69.0)"
python3 code/e17_eval.py --items data/e17/items_20261213.jsonl data/e17/items_20261214.jsonl data/e17/items_20261215.jsonl \
  --runs results/e17/e17_20261213.jsonl results/e17/e17_20261214.jsonl results/e17/e17_20261215.jsonl

echo "[20] E17 binding-switch split (expect switch 94.7 vs 64.7; non-switch 99.3 vs 100; rule-nrule +30.0 / -0.7)"
python3 code/e17_switch.py

echo "[21] E18 ten-probe identity audit (expect writer 374/400, selector 259/400, ambiguous 82/300)"
python3 code/e18_probe_stress.py

echo "[22] E3q menu and E20 explicit enumeration (expect free 100/150, menu 126/150, filter 150/150, explicit 150/150, behavioral 150/150, E20 shuffled 95/100)"
python3 - <<'PY2'
import json
for f, key in [("results/probe_gen.jsonl", "ok"), ("results/probe_menu.jsonl", "ok"),
               ("results/probe.jsonl", "ok"), ("results/probe_menu_cot.jsonl", "ok"),
               ("results/probe_menu_cot_behavioral.jsonl", "ok"),
               ("results/e20/model_cot_bal_shuffle2.jsonl", "informative")]:
    rows = [json.loads(l) for l in open(f, encoding="utf-8")]
    print(f, sum(bool(r[key]) for r in rows), "/", len(rows))
PY2

echo "[23] E20 fixed probe vs candidate-set filter (expect fixed 143/200, fixed_bal 50/100, filter 200/200, filter_bal 100/100)"
python3 - <<'PY2'
import json
for f in ("results/e20/fixed.jsonl", "results/e20/fixed_bal.jsonl",
          "results/e20/oracle.jsonl", "results/e20/oracle_bal.jsonl"):
    rows = [json.loads(l) for l in open(f, encoding="utf-8")]
    print(f, sum(bool(r["informative"]) for r in rows), "/", len(rows))
PY2

echo "[24] E17 1.7B three-seed replication (expect rule 67.7, unlabeled 62.7, selected 45.0, comparison 64.3; rule-nrule +5.0 [-1.0,11.3])"
python3 code/e17_eval.py --items data/e17/items_20261213.jsonl data/e17/items_20261214.jsonl data/e17/items_20261215.jsonl   --runs results/e17_17b/e17_17b_20261213.jsonl results/e17_17b/e17_17b_20261214.jsonl results/e17_17b/e17_17b_20261215.jsonl

echo "[25] E17 1.7B binding-switch split (expect label +8.0 [-0.7,17.3] switch, +2.0 non-switch)"
python3 code/e17_switch_17b.py

echo "[27] rule parser gold tests (expect PASS)"
python3 code/test_rulecheck.py

echo "[28] LP recount: 196/124/182, joint 120/76/4/0, 78/22 split (expect PASS)"
python3 code/lp_recount.py
