#!/usr/bin/env python3
"""E13 rollout：20 步序列，第 10 步施加不同遗忘策略，测此后修订是否还成立。"""
from __future__ import annotations
import argparse, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
for cand in (ROOT / "explore", ROOT.parent / "eval", ROOT / "eval", ROOT / "code" / "eval"):
    if cand.exists(): sys.path.insert(0, str(cand))
from e8_gen import INSTRUCTION, FAMILIES, recompute  # noqa: E402

def parse(text):
    prem, rules, der = {}, {}, {}
    for line in (text or "").splitlines():
        line = line.replace("<END>", "").strip()
        if not line or "=" not in line:
            continue
        name, rhs = line.split("=", 1)
        parts = rhs.split("=")
        if len(parts) == 1:
            try: prem[name.strip()] = float(parts[0])
            except ValueError: pass
        else:
            try:
                rules[name.strip()] = parts[0].strip(); der[name.strip()] = float(parts[-1])
            except ValueError: pass
    return prem, rules, der

def clean(text):
    out = []
    for line in (text or "").splitlines():
        line = line.replace("<END>", "").strip()
        if line and line != "**":
            out.append(line)
        if line.startswith("<END>"):
            break
    return "\n".join(out)

def split_prompt(prompt):
    body = prompt.split("台账：\n", 1)[1]
    ledger, rest = body.split("\n\n", 1)
    correction = rest.rsplit("\n\n输出：", 1)[0]
    return ledger, correction

def prune(text, policy, recent_changes):
    if policy == "none":
        return text
    lines = text.splitlines()
    if policy == "fold":  # 保留值，丢掉算式（规则）
        out = []
        for line in lines:
            if "=" in line:
                name, rhs = line.split("=", 1)
                parts = rhs.split("=")
                if len(parts) > 1:
                    out.append(f"{name}={parts[-1]}")
                else:
                    out.append(line)
            else:
                out.append(line)
        return "\n".join(out)
    if policy == "state":  # 只留派生值
        keep = []
        for line in lines:
            if "=" in line:
                name, rhs = line.split("=", 1)
                if len(rhs.split("=")) > 1:
                    keep.append(line)
        return "\n".join(keep) or text
    if policy == "ruleonly":  # 保留前提与规则，丢掉派生值（理论上可重算）
        out = []
        for line in lines:
            if "=" in line:
                name, rhs = line.split("=", 1)
                parts = rhs.split("=")
                if len(parts) > 1:
                    out.append(f"{name}={parts[0].strip()}")
                    continue
            out.append(line)
        return "\n".join(out) or text
    if policy == "premise_lru":  # 丢掉最近 3 步没被改过的前提
        out = []
        for line in lines:
            if "=" in line:
                name, rhs = line.split("=", 1)
                if len(rhs.split("=")) == 1 and name.strip() not in recent_changes:
                    continue
            out.append(line)
        return "\n".join(out) or text
    return text

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=Path("e13/long.jsonl"))
    ap.add_argument("--model", default="/train/dwphoto/dual-stream/models/Qwen3-4B")
    ap.add_argument("--adapter", default="/train/dwphoto/dual-stream/ckpt/e8-4b")
    ap.add_argument("--prune", choices=["none", "fold", "state", "premise_lru", "ruleonly"], default="none")
    ap.add_argument("--prune-at", type=int, default=10)
    ap.add_argument("--bs", type=int, default=16)
    ap.add_argument("--max-new", type=int, default=160)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    from lp_local import LocalLM
    lm = LocalLM(args.model)
    if args.adapter:
        from peft import PeftModel
        lm.model = PeftModel.from_pretrained(lm.model, args.adapter)

    items = [json.loads(l) for l in args.data.open(encoding="utf-8")]
    chains = {}
    for it in items:
        chains.setdefault(it["chain"], []).append(it)
    for c in chains: chains[c].sort(key=lambda r: r["step"])
    cids = list(chains)
    state = {c: {"prompt": chains[c][0]["prompt"], "step": 0, "alive": True,
                 "recent": []} for c in cids}
    rows = []
    max_steps = max(len(v) for v in chains.values())
    for step in range(max_steps):
        active = [c for c in cids if state[c]["alive"] and state[c]["step"] == step]
        if not active: break
        prompts = []
        for c in active:
            p = state[c]["prompt"]
            if step == args.prune_at and args.prune != "none":
                ledger, corr = split_prompt(p)
                ledger = prune(ledger, args.prune, set(state[c]["recent"]))
                p = INSTRUCTION.format(ledger=ledger, correction=corr)
            prompts.append(p)
        outs = lm.text_batch(prompts, args.max_new, args.bs)
        for c, out in zip(active, outs):
            it = chains[c][step]; case = it["case"]; fam = it["family"]
            prem, rules, der = parse(clean(out))
            want_prem = case["new_premises"]; want_der = recompute(fam, want_prem)
            prem_ok = all(abs(prem.get(k, -1) - v) < 1e-6 for k, v in want_prem.items())
            rules_ok = all(rules.get(k) == FAMILIES[fam]["rule_text"][k] for k, _ in FAMILIES[fam]["rules"])
            der_ok = all(abs(der.get(k, -1) - v) < 1e-6 for k, v in want_der.items())
            rows.append({"chain": c, "step": step, "prune": args.prune,
                         "prem": prem_ok, "rules": rules_ok, "der": der_ok,
                         "exact": prem_ok and rules_ok and der_ok})
            state[c]["recent"] = (state[c]["recent"] + list(case.get("changes", {}).keys()))[-3:]
            nxt = step + 1
            if nxt < len(chains[c]):
                _, corr = split_prompt(chains[c][nxt]["prompt"])
                state[c]["prompt"] = INSTRUCTION.format(ledger=clean(out), correction=corr)
                state[c]["step"] = nxt
            else:
                state[c]["alive"] = False
    with args.out.open("w") as fh:
        for r in rows: fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    pre = [r for r in rows if r["step"] < args.prune_at]
    post = [r for r in rows if r["step"] >= args.prune_at]
    print(f"prune={args.prune:12s} n={len(rows)} pre_exact={100*sum(r['exact'] for r in pre)/max(1,len(pre)):.0f} "
          f"post_exact={100*sum(r['exact'] for r in post)/max(1,len(post)):.0f}")

if __name__ == "__main__":
    main()
