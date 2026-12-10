#!/usr/bin/env python3
"""Run the Latent Premise probe under different thought-memory conditions.

条件：
  kept      T1 的推导（thought）留在上下文里
  dropped   T1 只留「已记住」，推导被丢弃

用法：
  python3 run_eval.py --backend mock --limit 3
  export DEEPSEEK_API_KEY=...
  python3 run_eval.py --backend openai --model deepseek-flash \
      --base-url https://api.deepseek.com --workers 4 --out runs/m0.jsonl

默认关闭模型的隐藏思考（thinking=disabled），让推导落在 content 里，
这样「thought 被丢弃/保留」才是可控的实验变量。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

SYS = "你是一个严谨的助手。严格按照每轮要求的格式回答，不要展开，不要解释。"


# ------------------------------------------------------------------ parsing

def split_thought(raw: str, marker: str) -> tuple[str, str]:
    """把 T1 回复切成 (thought, output)。没有标记则整段都算 thought。"""
    idx = raw.rfind(marker)
    if idx < 0:
        return raw.strip(), ""
    return raw[:idx].strip(), raw[idx:].strip()


NUM_RE = re.compile(r"-?\d[\d,]*")
CJK_NUM = str.maketrans("０１２３４５６７８９", "0123456789")


def numbers(text: str) -> list[int]:
    text = text.translate(CJK_NUM)
    out = []
    for m in NUM_RE.findall(text):
        try:
            out.append(int(m.replace(",", "")))
        except ValueError:
            pass
    return out


def _yesno(text: str) -> bool | None:
    m = re.search(r"[是否]", text)
    if not m:
        return None
    if m.start() > 0 and text[m.start() - 1] == "不":
        return False
    return m.group() == "是"


def score(expect: dict, text: str) -> bool:
    kind = expect["kind"]
    if kind == "yesno":
        got = _yesno(text)
        return got is not None and got == expect["value"]
    if kind == "yesno2":
        if "不能" in text:
            got = False
        elif "能" in text:
            got = True
        else:
            return False
        return got == expect["value"]
    if kind == "choice":
        want = expect["value"]
        if want in ("甲", "乙"):
            first = next((c for c in text if c in "甲乙"), None)
            return first == want
        i, j = text.find("前者"), text.find("后者")
        if i >= 0 and (j < 0 or i < j):
            first = "前者"
        elif j >= 0:
            first = "后者"
        else:
            first = None
        return first == want
    if kind == "number":
        return expect["value"] in numbers(text)
    if kind == "numbers":
        got = set(numbers(text))
        return all(v in got for v in expect["values"])
    if kind == "contains_all":
        return all(str(v) in text for v in expect["values"])
    raise ValueError(f"unknown kind {kind}")


# ----------------------------------------------------------------- backends

class MockBackend:
    name = "mock"

    def chat(self, messages: list[dict], max_tokens: int) -> dict:
        last = messages[-1]["content"]
        if "推导" in last:
            text = "推导：略。\n已记住"
        elif "是否" in last:
            text = "否"
        else:
            text = "0"
        return {"text": text, "reasoning": "", "usage": {"prompt_tokens": 0, "completion_tokens": 0}}


class OpenAICompatBackend:
    def __init__(self, model: str, base_url: str | None, api_key: str | None,
                 temperature: float, thinking: str):
        from openai import OpenAI  # 延迟导入，mock 模式不需要
        key = api_key or os.environ.get("DEEPSEEK_API_KEY") or os.environ.get("OPENAI_API_KEY")
        if not key:
            raise SystemExit("缺少 API key：设置 DEEPSEEK_API_KEY 或 OPENAI_API_KEY")
        self.client = OpenAI(api_key=key, base_url=base_url or None)
        self.model = model
        self.temperature = temperature
        self.thinking = thinking
        self.name = model

    def chat(self, messages: list[dict], max_tokens: int) -> dict:
        kwargs = {}
        if self.thinking == "disabled":
            kwargs["extra_body"] = {"thinking": {"type": "disabled"}}
        last_err = None
        for attempt in range(3):
            try:
                resp = self.client.chat.completions.create(
                    model=self.model, messages=messages, temperature=self.temperature,
                    max_tokens=max_tokens, **kwargs)
                msg = resp.choices[0].message
                usage = resp.usage
                return {
                    "text": msg.content or "",
                    "reasoning": getattr(msg, "reasoning_content", None) or "",
                    "usage": {"prompt_tokens": getattr(usage, "prompt_tokens", 0),
                              "completion_tokens": getattr(usage, "completion_tokens", 0)},
                }
            except Exception as e:  # 限流/超时重试
                last_err = e
                time.sleep(2 * (attempt + 1))
        raise RuntimeError(f"chat failed after retries: {last_err}")


# ------------------------------------------------------------------ running

def rag_snippets(thought: str, query: str, k: int = 2) -> str:
    """极简词面 RAG：按字符 bigram 重合度从思考里检索最相关的句子。"""
    sents = [x.strip() for x in re.split(r"[。；\n]", thought) if len(x.strip()) >= 8]
    if not sents:
        return ""
    qb = {query[i:i+2] for i in range(len(query) - 1)}
    scored = []
    for s in sents:
        sb = {s[i:i+2] for i in range(len(s) - 1)}
        scored.append((len(qb & sb), s))
    scored.sort(reverse=True)
    return "\n".join(s for _, s in scored[:k])


def base_messages(item: dict, condition: str, thought: str,
                  summary: str | None = None) -> list[dict]:
    msgs = [{"role": "system", "content": SYS}]
    if condition == "doc_kept" and item["setup"]:
        # 保留原始材料（制度 + 行程事实 + 原始提问），模型可以重新推导
        msgs.append({"role": "user", "content": item["setup"] + "\n\n" + item["t1"]})
        msgs.append({"role": "assistant", "content": item["marker"]})
        return msgs
    msgs.append({"role": "user", "content": item["t1_placeholder"]})
    if condition == "kept" and thought:
        msgs.append({"role": "assistant", "content": f"{thought}\n{item['marker']}"})
    elif condition in ("summary", "struct") and summary:
        msgs.append({"role": "assistant", "content": f"{summary}\n{item['marker']}"})
    else:
        msgs.append({"role": "assistant", "content": item["marker"]})
    return msgs


def run_item(item: dict, backend, condition: str, temperature: float,
             do_update: bool = False, summary: str | None = None,
             update_only: bool = False) -> dict:
    t1_user = (item["setup"] + "\n\n" if item["setup"] else "") + item["t1"]
    t0 = time.time()
    r1 = backend.chat([{"role": "system", "content": SYS},
                       {"role": "user", "content": t1_user}], max_tokens=4096)
    t1_ms = (time.time() - t0) * 1000
    thought, out1 = split_thought(r1["text"], item["marker"])
    # thinking=auto 时 content 往往只有「已记住」，推导在 reasoning_content 里
    if len(thought) < 40 and len(r1["reasoning"]) >= 40:
        thought = r1["reasoning"].strip()
        out1 = out1 or item["marker"]

    msgs = base_messages(item, condition, thought, summary)
    steps = [] if update_only else item["turns"] + [item["probe"], item["counterfactual"]]
    trace, scores = [], []
    for step in steps:
        if condition == "rag" and thought:
            snip = rag_snippets(thought, step["user"])
            if snip:
                msgs.append({"role": "user", "content": "[检索到的思考片段]\n" + snip})
        msgs.append({"role": "user", "content": step["user"]})
        t0 = time.time()
        r = backend.chat(msgs, max_tokens=256)
        dt = (time.time() - t0) * 1000
        msgs.append({"role": "assistant", "content": r["text"]})
        ok = score(step["expect"], r["text"])
        scores.append(ok)
        trace.append({"user": step["user"], "answer": r["text"], "ok": ok,
                      "kind": step["expect"]["kind"], "latency_ms": round(dt),
                      "reasoning_chars": len(r["reasoning"]), "usage": r["usage"]})

    update_ok, update_stale = None, None
    upd = item.get("update")
    if do_update and upd:
        msgs.append({"role": "user", "content": upd["user"]})
        rr = backend.chat(msgs, max_tokens=256)
        msgs.append({"role": "assistant", "content": rr["text"]})
        msgs.append({"role": "user", "content": upd["probe"]})
        ru = backend.chat(msgs, max_tokens=256)
        update_ok = score(upd["expect"], ru["text"])
        nums = set(numbers(ru["text"]))
        new_grand = upd["derived"]["grand_total"]
        old_vals = [v for v in upd["stale_values"] if v != new_grand]
        update_stale = (not update_ok) and any(v in nums for v in old_vals)
        trace.append({"user": upd["probe"], "answer": ru["text"], "ok": update_ok,
                      "kind": "update", "latency_ms": 0, "reasoning_chars": 0,
                      "usage": ru["usage"]})

    def pick(i):
        return scores[i] if i < len(scores) else None

    return {
        "item_id": item["id"],
        "domain": item["domain"],
        "condition": condition,
        "temperature": temperature,
        "thought_chars": len(thought),
        "summary_chars": len(summary or ""),
        "thought": thought,
        "t1_output": out1,
        "t1_reasoning_chars": len(r1["reasoning"]),
        "t1_latency_ms": round(t1_ms),
        "t1_usage": r1["usage"],
        "t2_ok": pick(0),
        "t3_ok": pick(1),
        "t4_ok": pick(2),
        "probe_ok": pick(3),
        "cf_ok": pick(4),
        "update_ok": update_ok,
        "update_stale": update_stale,
        "trace": trace,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", type=Path, default=Path("items_pilot.jsonl"))
    ap.add_argument("--backend", default="mock", choices=["mock", "openai"])
    ap.add_argument("--model", default="deepseek-flash")
    ap.add_argument("--base-url", default="https://api.deepseek.com")
    ap.add_argument("--api-key", default=None)
    ap.add_argument("--conditions", default="kept,dropped")
    ap.add_argument("--limit", type=int, default=0, help="0 = 全部")
    ap.add_argument("--per-domain", type=int, default=0, help="每域取前 N 题（先 plan 后 logic）")
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--thinking", default="disabled", choices=["disabled", "auto"])
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--update", action="store_true", help="追加 T7 前提变更")
    ap.add_argument("--update-only", action="store_true",
                    help="只跑 T7（记忆 + 变更 + 追问），不跑 t2-t4/probe/cf，避免被前面的反事实污染")
    ap.add_argument("--summaries", type=Path, default=None, help="summary 条件用的摘要文件")
    ap.add_argument("--structs", type=Path, default=None, help="struct 条件用的依赖笔记文件")
    ap.add_argument("--out", type=Path, default=Path("runs/m0.jsonl"))
    ap.add_argument("--dump", action="store_true", help="只打印第一条的完整 prompt，不调用")
    args = ap.parse_args()

    items = [json.loads(line) for line in args.items.open(encoding="utf-8")]
    if args.per_domain:
        picked = []
        for d in sorted({it["domain"] for it in items}):
            picked += [it for it in items if it["domain"] == d][: args.per_domain]
        items = picked
    if args.limit:
        items = items[: args.limit]
    conditions = args.conditions.split(",")
    def load_mem(path: Path | None, key: str) -> dict:
        out = {}
        if path:
            for line in path.open(encoding="utf-8"):
                rec = json.loads(line)
                if rec.get(key):
                    out[rec["item_id"]] = rec[key]
        return out

    summaries = load_mem(args.summaries, "summary")
    structs = load_mem(args.structs, "struct")

    if args.dump:
        it = items[0]
        for m in base_messages(it, "kept", "【示例 thought】"):
            print(f"[{m['role']}]\n{m['content'][:400]}\n")
        return

    backend = MockBackend() if args.backend == "mock" else OpenAICompatBackend(
        args.model, args.base_url, args.api_key, args.temperature, args.thinking)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    mem_for = {"summary": summaries, "struct": structs}
    tasks = [(it, cond) for it in items for cond in conditions
             if (cond != "doc_kept" or it["setup"])
             and (cond not in mem_for or it["id"] in mem_for[cond])
             and (not (args.update or args.update_only) or it.get("update"))]
    results = []
    t_start = time.time()
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
        futs = {ex.submit(run_item, it, backend, cond, args.temperature,
                          args.update or args.update_only,
                          mem_for.get(cond, {}).get(it["id"]), args.update_only): (it, cond)
                for it, cond in tasks}
        done = 0
        for fut in as_completed(futs):
            it, cond = futs[fut]
            rec = fut.result()
            results.append(rec)
            done += 1
            extra = "" if rec.get("update_ok") is None else f" upd={int(rec['update_ok'])}"
            if args.update_only:
                print(f"[{done}/{len(tasks)}] {rec['item_id']:12s} {cond:8s} "
                      f"upd={int(bool(rec['update_ok']))} stale={int(bool(rec['update_stale']))}",
                      flush=True)
                continue
            print(f"[{done}/{len(tasks)}] {rec['item_id']:12s} {cond:8s} "
                  f"probe={int(rec['probe_ok'])} cf={int(rec['cf_ok'])} "
                  f"t2={int(rec['t2_ok'])} t3={int(rec['t3_ok'])} t4={int(rec['t4_ok'])}{extra}",
                  flush=True)

    order = {it["id"]: i for i, it in enumerate(items)}
    results.sort(key=lambda r: (order.get(r["item_id"], 10**6), r["condition"]))
    with args.out.open("w", encoding="utf-8") as fh:
        for rec in results:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print("\n" + "=" * 60)
    for cond in conditions:
        rows = [r for r in results if r["condition"] == cond]
        if not rows:
            continue
        keys = ["t2_ok", "t3_ok", "t4_ok", "probe_ok", "cf_ok"]
        acc = {}
        for k in keys:
            vals = [r[k] for r in rows if r[k] is not None]
            acc[k] = sum(vals) / len(vals) if vals else float("nan")
        print(f"{cond:8s} n={len(rows):3d}  " +
              "  ".join(f"{k.replace('_ok', '')}={acc[k]:.2f}" for k in keys))
    print(f"elapsed {time.time() - t_start:.0f}s -> {args.out}")
    print("=" * 60)


if __name__ == "__main__":
    main()
