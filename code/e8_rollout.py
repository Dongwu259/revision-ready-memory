#!/usr/bin/env python3
"""E8 rollout：用模型自己的输出接下一步，测真级联的误差累积。

每一步的 prompt = 上一步模型输出（step 0 用 gold 初始台账）+ 该步的更正。
按 step 同步批处理所有链；每步都对照该步 gold 台账打分。
"""
from __future__ import annotations
import argparse, json, sys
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
                rules[name.strip()] = parts[0].strip()
                der[name.strip()] = float(parts[-1])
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

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=Path("e8/test_hard.jsonl"))
    ap.add_argument("--model", default="/train/dwphoto/dual-stream/models/Qwen3-4B")
    ap.add_argument("--adapter", default="/train/dwphoto/dual-stream/ckpt/e8-4b")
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
        if "chain" in it:
            chains.setdefault(it["chain"], []).append(it)
    for cid in chains:
        chains[cid].sort(key=lambda r: r["step"])
    cids = list(chains)
    print(f"chains={len(cids)} max_steps={max(len(v) for v in chains.values())}")

    state = {cid: {"prompt": chains[cid][0]["prompt"], "step": 0, "alive": True} for cid in cids}
    rows = []
    max_steps = max(len(v) for v in chains.values())
    for step in range(max_steps):
        active = [cid for cid in cids if state[cid]["alive"] and state[cid]["step"] == step]
        if not active:
            break
        prompts = [state[cid]["prompt"] for cid in active]
        outs = lm.text_batch(prompts, args.max_new, args.bs)
        for cid, out in zip(active, outs):
            it = chains[cid][step]
            case = it["case"]; fam = it["family"]
            prem, rules, der = parse(clean(out))
            want_prem = case["new_premises"]; want_der = recompute(fam, want_prem)
            prem_ok = all(abs(prem.get(k, -1) - v) < 1e-6 for k, v in want_prem.items())
            rules_ok = all(rules.get(k) == FAMILIES[fam]["rule_text"][k] for k, _ in FAMILIES[fam]["rules"])
            der_ok = all(abs(der.get(k, -1) - v) < 1e-6 for k, v in want_der.items())
            self_ok = False
            try:
                own = recompute(fam, prem) if prem else None
                self_ok = own is not None and all(abs(der.get(k, -1) - v) < 1e-6 for k, v in own.items())
            except Exception:
                pass
            rows.append({"chain": cid, "step": step, "family": fam, "out": clean(out),
                         "prem": prem_ok, "rules": rules_ok, "der": der_ok,
                         "exact": prem_ok and rules_ok and der_ok, "self": self_ok})
            # 下一步 prompt：用模型输出（清理后）作为当前台账
            nxt = step + 1
            if nxt < len(chains[cid]):
                _, corr = split_prompt(chains[cid][nxt]["prompt"])
                state[cid]["prompt"] = INSTRUCTION.format(ledger=clean(out), correction=corr)
                state[cid]["step"] = nxt
            else:
                state[cid]["alive"] = False
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w") as fh:
        for r in rows: fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    n = len(rows)
    for step in range(max_steps):
        rs = [r for r in rows if r["step"] == step]
        if not rs: continue
        print(f"step {step}: n={len(rs):3d} exact={100*sum(r['exact'] for r in rs)/len(rs):3.0f} "
              f"prem={100*sum(r['prem'] for r in rs)/len(rs):3.0f} rules={100*sum(r['rules'] for r in rs)/len(rs):3.0f} "
              f"der={100*sum(r['der'] for r in rs)/len(rs):3.0f} self={100*sum(r['self'] for r in rs)/len(rs):3.0f}")
    chain_all = {}
    for r in rows:
        chain_all.setdefault(r["chain"], []).append(r["exact"])
    full = sum(all(v) for v in chain_all.values())
    print(f"chains with all steps exact: {full}/{len(chain_all)} ({100*full/len(chain_all):.0f}%)")

if __name__ == "__main__":
    main()
