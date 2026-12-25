# Revision-Ready Memory: Evaluating Compressed Agent Memory Under Changing Premises

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Data: CC BY 4.0](https://img.shields.io/badge/Data-CC%20BY%204.0-lightgrey.svg)](LICENSE-DATA)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25040233.svg)](https://doi.org/10.5281/zenodo.25040233)
[![arXiv](https://img.shields.io/badge/arXiv-2612.16362-b31b1b.svg)](https://arxiv.org/abs/2612.16362)

Artifact for the paper

> **Evaluating Compressed Agent Memory Under Changing Premises**
> Dongwu Qian · 2026 · [arXiv:2612.16362](https://arxiv.org/abs/2612.16362)

> **v1.0.5 (2026-12-25).** Adds LP frozen runs/recount and corrects the v1.0.4 count/percentage typo. The current paper (v4) is an evaluation-validity study; E12 and E16 are withdrawn. See `CORRECTIONS.md`.

The current paper is an evaluation-validity study. This repository supports:

1. **LP compression (200 items).** 32-character-target summaries preserve T5 at 196/200 but achieve 124/200 T6; full traces achieve 182/200. The post-hoc planning/configuration split is 2/78 vs 61/78 on changed targets and 22/22 vs 21/22 on unchanged targets; the joint table is 120/76/4/0.
2. **E17 note-format ablation (300 per arm).** Four rendered-note arms at Qwen3-4B and Qwen3-1.7B, direction cells, and the generator shortcuts (300/300 and 219/300). These are descriptive; the paper does not claim labels are necessary.
3. **E3d/E4 execution and identity.** 400 grammar selections answer all day changes; cap-crossing identity is 259/400. E4 writer joint outcomes are 345/29/0/26 and oracle outcomes 363/37/0/0; E18 ten-probe identity and the held-out `max` audit are also supported.
4. **Withdrawn claims.** E12 (natural-trace pilot) and E16 (C arm unavailable) are not current paper claims. Historical component results remain in `data/` and `results/` for traceability; see `CORRECTIONS.md`.

The LP runs use DeepSeek-V4.1-Flash for the T1 trace/summary/reader; E17/E3d/E4 use Qwen3-4B or Qwen3-1.7B. The current article is the evaluation-validity revision of arXiv:2612.16362 (v4 local candidate); old v3 is public but superseded.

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
| Grammar-trained writer, held-out operator `max` | identity **106/200** (53.0%; parseable **150/200**, 75.0%; corrected parser, two-probe) |
| Paired-dependency scorer self-check + saved ledgers | **PASS**, pairs **68/100** |
| Ambiguity: rule-set writer on ambiguous items | 150/150 two-member sets |
| E8 data self-check | 0 problems (3,309 training ledgers) |
| E8 reviser vs untuned, id / chain / ood | tuned **100/100/95**, base **38/46/34** |
| E8 five-step hard cascade (tuned) | **100** at every step |
| E8 true rollout, chains fully exact | tuned **89/90**, base **17/90** |
| E9 wrong-rule detection (reviser) | consistent 100, conflict **9**, malformed **34** |
| E10 mixed adapter detection | conflict **98**, malformed **100**; update stays **100** |
| E11 conditional policy | inconsistent **100% refused** (0 harmful), consistent **100% updated** (0 false refusal) |
| Historical E16 (withdrawn) | 4B: **98 / 80 / 58**; 1.7B: **65 / 55 / 49** (labeled / unlabeled / selected value, 100 items) |
| Table 3 identity audit | writer identity **374/400**, revision **345/400**, 0 right-answer-wrong-rule; oracle **400/400**, **363/400** |
| E17 three-seed replication | rule **97.0**, unlabeled **82.3**, selected **59.7**, comparison **69.0** (n=300/arm) |
| E17 binding-switch split | switch: labeled **94.7**, unlabeled **64.7** (rule − unlabeled **+30.0**); non-switch **99.3 / 100**; unlabeled order within switch **45.6 / 93.3**; the two order halves are **60/40** switch |
| E17 1.7B three-seed replication | rule **67.7**, unlabeled **62.7**, selected **45.0**, comparison **64.3** (n=300/arm); label **+5.0** [−1.0, 11.3], rule−selected **+22.7** [15.7, 29.3], comparison−selected **+19.3** [14.7, 24.3]; label switch **+8.0** vs non-switch **+2.0** |
| E18 ten-probe identity audit | writer **374/400**, selector **259/400** (unchanged); ambiguous writer **82/300** (27.3%); oracle **400/400** |
| E3q menu and E20 explicit enumeration | free **100/150** (67%), menu **126/150** (84%), filter **150/150**; explicit **150/150**, behavioral **150/150**; E20 shuffled **95/100** |
| E20 fixed probe vs candidate-set filter | fixed **143/200** (balanced **50/100**); filter **200/200** (balanced **100/100**) |

Rows for E8--E11, E16, E3q/E20 and the binding-switch split are historical component checks. The current paper's claims are LP, E17, E3d/E4, E18 and the held-out `max` audit; see the text above and `CORRECTIONS.md`.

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

Rows marked historical are retained for traceability and are not current v4 paper claims.

| Paper item | Data | Script / saved result |
|---|---|---|
| Table 1, compression | `data/lp/items_200.jsonl` | `code/run_eval.py` (API) |
| Table 2, note ablation | `data/f1/items.jsonl` | `code/f1_gen.py`, `f1_run.py`, `f1_analyze.py` |
| Historical E16 fourth arm (withdrawn) | `data/e16/items.jsonl` | `code/e16_gen.py`; `results/e16/out.jsonl` |
| E17 three-seed replication and switch split (4B / 1.7B) | `data/e17/items_*.jsonl` | `code/e17_gen.py`, `e17_run.sh`, `e17_run_17b.sh`, `e17_eval.py`, `e17_switch.py`, `e17_switch_17b.py`; `results/e17/`, `results/e17_17b/` |
| Table 3, identity (writer 94 / selector 65 / oracle 100) | `data/e4` (writer preds), `data/e3d` | `code/e3_audit.py`; saved `results/grammar.jsonl` |
| E18 ten-probe identity audit | `data/e4`, `data/e3a` | `code/e18_probe_stress.py`; `results/e18/output.txt` |
| E20 probe selection and explicit enumeration | `data/e20/items*.jsonl` | `code/e20_gen.py`, `e20_select.py`, `e3q_menu_cot.py`; `results/e20/`, `results/probe_menu_cot*.jsonl` |
| Grammar writer, seen rules (100) and `max` audit (106/200; parseable 150/200) | `data/e3m` | `code/e3_audit.py` |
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
