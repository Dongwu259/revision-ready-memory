# Revision-Ready Memory: Evaluating Compressed Agent Memory Under Changing Premises

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Data: CC BY 4.0](https://img.shields.io/badge/Data-CC%20BY%204.0-lightgrey.svg)](LICENSE-DATA)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25040233.svg)](https://doi.org/10.5281/zenodo.25040233)
[![arXiv](https://img.shields.io/badge/arXiv-2612.16362-b31b1b.svg)](https://arxiv.org/abs/2612.16362)

Artifact for the paper

> **Evaluating Compressed Agent Memory Under Changing Premises**
> Dongwu Qian · 2026 · [arXiv:2612.16362](https://arxiv.org/abs/2612.16362)

> **v1.0.4 correction release (2026-12-23).** This release fixes the `max` parser, adds gold tests, and records the paper's correction from 57% to 62%. The paper is now an evaluation-validity study; see `CORRECTIONS.md`. Some v1.0.3 README component claims (for example 0% held-out `max`, the 392/132 joint count, and the 27% guessing baseline) are superseded and should not be cited as the v4 paper's results.

A memory of a model's own reasoning is usually compressed to a budget and scored on recall.
This repository contains the benchmark, the frozen model outputs, and the scripts behind every
number in the paper. The four results it backs:

1. **Recall does not imply revision.** A 32-character summary keeps recall at 98% while revision
   drops from 91% to 62%, and to 14% on configuration items.
2. **What revision needs is the rule and the roles of its operands.** At a 4B reader, a note in
   rule form lifts the corrected quantity from 58% to 98%; the same rule with unlabeled operands
   reaches 80%, and recording which operand was chosen adds nothing in the first draw. A
   three-seed replication reproduces the ranking (97.0% rule, 82.3% unlabeled, 59.7% selected;
   the comparison clause is 69.0%, +9.3 over selected) and localizes the label effect to items
   where the correction flips which operand binds: 94.7% vs 64.7% on those items, 99–100%
   otherwise. At 1.7B, three seeds give rule 67.7%, unlabeled 62.7%, selected 45.0%, comparison
   64.3%; the label contrast is only +5.0 (95% CI [−1.0, 11.3]) and is not switch-localized,
   while the comparison clause (+19.3 over selected) and the rule-over-selected contrast
   (+22.7) persist. The 4B label/switch pattern is model-size dependent.
3. **Answer accuracy is not rule preservation.** A writer that transcribes the trace preserves
   the intended rule on 94% of items and answers 86% (oracle: 100% and 91%); a grammar selector
   answers 98% but matches the rule only 65%, so a third of its correct answers rest on the
   wrong rule. A ten-probe audit that adds equality, extreme ratios and day changes leaves
   writer and selector identity unchanged (374/400 and 259/400).
4. **Ambiguity has to be represented, not guessed.** A rule set plus one verified question
   recovers the true rule on 100% of constructed ambiguous items, against 27% for guessing;
   the guessed rule answers the correction correctly 36% of the time. A ten-probe audit
   lowers the ambiguous-writer figure from 88/300 to 82/300 (27.3%), the paper's conservative
   number. The 100% is for the constructed {min,cap} pair: on the 200-item observation study a
   fixed probe separates 143/200 pairs (50/100 balanced), while candidate-set filtering separates
   all 200. Explicit enumeration lets the model pick a separating question on all 150 ambiguous
   items (95/100 with the menu shuffled), so the earlier 84% is a short-answer-protocol artifact
   rather than a capability limit.

## Quick start

```bash
git clone https://github.com/Dongwu259/revision-ready-memory.git
cd revision-ready-memory
bash run/reproduce.sh
```

Runs in seconds. Needs only Python 3.11 — no GPU, no API key, no network.

## Repository layout

```
code/       generators, writer/reader harnesses, evaluators, training script
data/       items, writer predictions, summaries needed to rerun
results/    saved outputs behind the tables (frozen; read-only)
            results/e8/ holds the learned-reviser runs (base vs tuned, hard cascade, rollout)
run/        reproduce.sh — fast checks that need no GPU and no API key
```

Model outputs in `results/` are frozen; the CPU checks recompute the reported numbers from them and from `data/`. The GPU steps that produced the frozen outputs are sketched below.

## What reproduces in seconds

`bash run/reproduce.sh` prints, in order:

| Check | Expected |
|---|---|
| Rule-identity audit on the grammar selector | identity **65** overall (min 100, cap 3, actual 91) |
| Grammar-trained writer, rules it has seen | identity **100** on all three |
| Grammar-trained writer, held-out operator `max` | identity **53** (parseable 75; corrected parser, two-probe) |
| Paired-dependency scorer self-check + saved ledgers | **PASS**, pairs **68/100** |
| Ambiguity: rule-set writer on ambiguous items | 150/150 two-member sets |
| E8 data self-check | 0 problems (3,309 training ledgers) |
| E8 reviser vs untuned, id / chain / ood | tuned **100/100/95**, base **38/46/34** |
| E8 five-step hard cascade (tuned) | **100** at every step |
| E8 true rollout, chains fully exact | tuned **89/90**, base **17/90** |
| E9 wrong-rule detection (reviser) | consistent 100, conflict **9**, malformed **34** |
| E10 mixed adapter detection | conflict **98**, malformed **100**; update stays **100** |
| E11 conditional policy | inconsistent **100% refused** (0 harmful), consistent **100% updated** (0 false refusal) |
| E16 fourth note arm | 4B: **98 / 80 / 58**; 1.7B: **65 / 55 / 49** (labeled / unlabeled / selected value, 100 items) |
| Table 3 identity audit | writer identity **374/400**, revision **345/400**, 0 right-answer-wrong-rule; oracle **400/400**, **363/400** |
| E17 three-seed replication | rule **97.0**, unlabeled **82.3**, selected **59.7**, comparison **69.0** (n=300/arm) |
| E17 binding-switch split | switch: labeled **94.7**, unlabeled **64.7** (rule − unlabeled **+30.0**); non-switch **99.3 / 100**; unlabeled order within switch **45.6 / 93.3**; the two order halves are **60/40** switch |
| E17 1.7B three-seed replication | rule **67.7**, unlabeled **62.7**, selected **45.0**, comparison **64.3** (n=300/arm); label **+5.0** [−1.0, 11.3], rule−selected **+22.7** [15.7, 29.3], comparison−selected **+19.3** [14.7, 24.3]; label switch **+8.0** vs non-switch **+2.0** |
| E18 ten-probe identity audit | writer **374/400**, selector **259/400** (unchanged); ambiguous writer **82/300** (27.3%); oracle **400/400** |
| E3q menu and E20 explicit enumeration | free **100/150** (67%), menu **126/150** (84%), filter **150/150**; explicit **150/150**, behavioral **150/150**; E20 shuffled **95/100** |
| E20 fixed probe vs candidate-set filter | fixed **143/200** (balanced **50/100**); filter **200/200** (balanced **100/100**) |

These are the numbers behind the paper's results and appendices.

## What needs a GPU or an API key

| Step | Needs | Command sketch |
|---|---|---|
| Writer training (LoRA, Qwen3-4B) | GPU | `python3 code/sft_single.py --model <Qwen3-4B> --data data/e3m/train.jsonl --out <ckpt> --epochs 2` |
| Writer prediction | GPU | `python3 code/e2_predict2.py --model <Qwen3-4B> --adapter <ckpt> --data <items> --out <preds>` |
| Local reader (4B) runs | GPU | `python3 code/e3d_read.py --items ... --pred ... --memory learned --backend local` |
| E17 three-seed reader runs | GPU | `MODEL=<Qwen3-4B> bash code/e17_run.sh` |
| E17 1.7B three-seed reader runs | GPU | `MODEL=<Qwen3-1.7B> bash code/e17_run_17b.sh` |
| E20 probe selection (flash) | API | `python3 code/e20_select.py --items data/e20/items.jsonl --out results/e20/model_menu.jsonl` |
| E20 local 4B probe selection | GPU | `python3 code/e20_local.py --items data/e20/items_bal.jsonl --out results/e20/local4b_desc_bal.jsonl` |
| True rollout cascade | GPU | `python3 code/e8_rollout.py --data data/e8/test_hard.jsonl --adapter <ckpt> --out results/e8/rollout_tuned.jsonl` |
| Flash steps (summaries, grammar selection, probing) | `DEEPSEEK_API_KEY` | export the key; `code/run_interrupt.py` is a thin env-var shim |
| Compression curve (Table 1) | API | `python3 code/run_eval.py --items data/lp/items_200.jsonl ...` |

Training used LoRA (r=8) for two epochs on templated items with held-out wordings and an
operand-order reversal set; readers were Qwen3-4B / Qwen3-1.7B and deepseek-flash.

## Mapping from the paper to files

| Paper item | Data | Script / saved result |
|---|---|---|
| Table 1, compression | `data/lp/items_200.jsonl` | `code/run_eval.py` (API) |
| Table 2, note ablation | `data/f1/items.jsonl` | `code/f1_gen.py`, `f1_run.py`, `f1_analyze.py` |
| Table 2, fourth arm (unlabeled rule) | `data/e16/items.jsonl` | `code/e16_gen.py`; `results/e16/out.jsonl` |
| E17 three-seed replication and switch split (4B / 1.7B) | `data/e17/items_*.jsonl` | `code/e17_gen.py`, `e17_run.sh`, `e17_run_17b.sh`, `e17_eval.py`, `e17_switch.py`, `e17_switch_17b.py`; `results/e17/`, `results/e17_17b/` |
| Table 3, identity (writer 94 / selector 65 / oracle 100) | `data/e4` (writer preds), `data/e3d` | `code/e3_audit.py`; saved `results/grammar.jsonl` |
| E18 ten-probe identity audit | `data/e4`, `data/e3a` | `code/e18_probe_stress.py`; `results/e18/output.txt` |
| E20 probe selection and explicit enumeration | `data/e20/items*.jsonl` | `code/e20_gen.py`, `e20_select.py`, `e3q_menu_cot.py`; `results/e20/`, `results/probe_menu_cot*.jsonl` |
| Grammar writer, seen rules (100) and `max` (0) | `data/e3m` | `code/e3_audit.py` |
| Ambiguity: guess vs rule set vs probe | `data/e3a`, `data/e3s` | `code/e3a_gen.py`, `e3s_build.py`, `e3s_eval.py`, `e3q_*.py` |
| Unfamiliar families (E5/E6) | `data/e5`, `data/e6` | `code/e5_gen.py`, `e6_gen.py`, `e6_down.py` |
| Paired dependency (E7) | `data/e7/test.jsonl`, `data/e7/pred.jsonl` | `code/e7_rescore.py`, `e7_check.py` |
| Learned reviser (E8): single/cascade/OOD/rollout | `data/e8/` | `code/e8_gen.py`, `e8_check.py`, `e8_eval.py`, `e8_rollout.py`; `results/e8/` |
| Wrong-rule robustness (E9) | `data/e9/test.jsonl` | `code/e9_gen.py`, `e9_run.py`; `results/e9/out.jsonl` |
| Mixed update+verify adapter (E10) | `data/e10/train.jsonl` | `code/sft_single.py`; `results/e10/pred_id.jsonl`, `results/e9/out_e10.jsonl` |
| Conditional refuse/update (E11) | `data/e11/train.jsonl` | `code/e11_build.py`, `e11_eval.py`; `results/e11/pred_e9.jsonl` |
| Natural-trace pilot (E12, n=219) | `data/e12/items200.jsonl` | `code/e12_build.py`, `e12_run.py`, `e12_run4b.py`; `results/e12/read*.jsonl` |
| Long-horizon retention (E13) | `data/e13/long.jsonl` | `code/e13_gen.py`, `e13_run.py`; `results/e13/` |
| Observation-based rule induction (E14) | `data/e14/items*.jsonl` | `code/e14_gen.py`, `e14_eval.py`, `e14_select.py`; `results/e14/` |
| Notation gradient (E15) | `data/e15/test.jsonl`, `pred_4b.jsonl` | `code/e15c_run.py`; `results/e15/` |
| Writer / renderer / repair matrices | `data/e2` | `code/e2_predict2.py`, `e2_rulecheck.py`, `e2_repair` (research repo) |

## Data format

Each item is one JSON line with `prompt` (the trace and the schema instruction), `response`
(the target ledger, `<END>`-terminated), `case` (ground-truth values, rule, and the correction
used later), and, where relevant, `split`. Writer predictions are JSON lines with `values`
(one string per field) or `raw` (free-form ledger). Reader outputs carry `rule`, `ok`, and
optionally `copy`.

The note-ablation items (E16/E17) instead use `notes` for the rendered arms, with `correction`,
`probe`, `expect`/`expect_hotel` and `switch` (E17 also has `seed` and `order`); their result
files are reader outputs (`item_id`, `condition`, `hotel_ok`, `stale`). E20 items store the
candidate rule set, a six-question menu, and each candidate's deterministic answer; their
result files store the selected `qid` and an `informative` flag.

All items are synthetic; no human subjects, no personal data.

## Caveats

- The "user" in the probing experiments is simulated by flash from the hidden rule; the probe
  menu is filtered to be discriminative by construction (see Section 7 of the paper).
- Main results use one seed; three-seed checks are on a 100-item subset.
- The rule families are synthetic and templated; schemas are fixed per family.
- Model weights and LoRA adapters are not included. Train them with the commands above.
- On a 219-item GSM8K pilot, a ledger did not beat raw solution text for correction
  recomputation (flash 52/51/52, 4B 6/8/10), and with the question hidden it was worse
  (flash 40/26/23, 4B 5/6/6); the synthetic advantage is a controlled-setting result.
- Retention: a 20-step ledger sequence is stable at 100% without pruning, but post-hoc pruning
  (dropping rules/values or old premises at step 10) drops revision to 0-11%.
- The E8 test split shares 137/346 prompts with training (small value space); on the 209
  non-overlapping prompts, update accuracy is 209/209.
- The E11 refusal set overlaps the training prompts on 270 of the 683 corrupted inputs; the
  model refuses all 683, including 413 of 413 that it never saw.
- E9 shows the reviser is not a verifier: it flags only 9% of rule-value conflicts and 34% of
  malformed rules.
- The E8 "hard" split uses gold chains; the separate rollout experiment feeds each step the
  model's own output, which is the error-accumulation test reported in the paper.

## License

Code: MIT (see `LICENSE`). Data and saved outputs: CC BY 4.0 (see `LICENSE-DATA`).

## Citation

If you use this artifact, please cite the paper:

```bibtex
@misc{qian2026revision,
  author = {Qian, Dongwu},
  title  = {Revision-Ready Memory: What a Note Must Keep So That a Changed Premise Can Be Recomputed},
  year   = {2026},
  eprint = {2612.16362},
  archivePrefix = {arXiv},
  primaryClass = {cs.CL},
  doi    = {10.48550/arXiv.2612.16362}
}
```

Paper: [arXiv:2612.16362](https://arxiv.org/abs/2612.16362) (DOI: [10.48550/arXiv.2612.16362](https://doi.org/10.48550/arXiv.2612.16362))

Artifact DOI (all versions): [10.5281/zenodo.25040233](https://doi.org/10.5281/zenodo.25040233)

A machine-readable record is in `CITATION.cff`.
