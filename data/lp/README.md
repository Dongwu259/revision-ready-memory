# LP (Latent Premise) frozen data

This directory supports the 200-item compression/revision table and the post-hoc
78/22 target-change split.

- `items_200.jsonl`: 200 frozen items. `planning` and `config` each have an old
  target (`derived.grand_total` or `derived.page_size`) and a T6 target
  (`counterfactual.expect.value`). The 78/22 split uses only these frozen values.
- `runs/full.jsonl`: 400 rows: `condition=kept` is the full-trace arm, and
  `condition=dropped` is the no-retained-note arm.
- `runs/summary120.jsonl`, `runs/summary30.jsonl`: 120- and 30-character-target
  summaries (the 30 target averaged 32.25 characters; 110/200 exceeded 30).
- `runs/rag.jsonl`: top-2 retrieved sentences.
- `summaries/summaries120.jsonl`, `summaries/summaries30.jsonl`: frozen summary
  text. The prompt is in `code/make_summaries.py`.
- `code/lp_recount.py`: CPU-only recomputation and assertions for the headline,
  joint table and 78/22 split. Run `python3 code/lp_recount.py` from the release
  root, or `bash run/reproduce.sh`.

The 200-item compression rows use DeepSeek-V4.1-Flash for the T1 trace, summary
and reader; E17 uses Qwen3-4B and Qwen3-1.7B. The scoring code is `code/run_eval.py`.
The summary files contain no API keys; generation requires an external key and is
not rerun by the CPU checks.

The post-hoc split is defined from frozen target values, not model answers. Of 78
changed planning/config targets, the short summary answers 2 and the full trace 61;
on 22 unchanged targets it is 22/22 versus 21/22. The 76 T5-pass/T6-fail cases all
lie in the changed group (66 exactly the old target, 10 other errors).
