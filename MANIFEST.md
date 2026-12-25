# Manifest

## code/ (scripts)
Generators: `e3_gen.py`, `e3m_gen.py`, `e3d_gen.py`, `e3a_gen.py`, `e3s_build.py`, `e5_gen.py`, `e6_gen.py`, `e7_gen.py`, `f1_gen.py`, `e13_gen.py`, `e16_gen.py`
Reviser: `e8_gen.py`, `e8_check.py`, `e8_predict.py`, `e8_eval.py`, `e8_rollout.py`; wrong-rule robustness: `e9_gen.py`, `e9_run.py`
Harnesses: `e3_summarize.py`, `e3_read.py`, `e3d_read.py`, `e3q_probe.py`, `e3q_gen.py`, `e3q_menu.py`, `e3q_local.py`, `e5_down.py`, `e6_down.py`, `e7_run.py`, `e2_predict2.py`, `run_eval.py`, `make_summaries.py`, `gen_items.py`
Evaluators: `e3_audit.py`, `e3m_eval.py`, `e3s_eval.py`, `e5_eval.py`, `e7_rescore.py`, `e7_check.py`, `e2_rulecheck.py`, `test_rulecheck.py` (gold min/max tests), `lp_recount.py` (LP headline/joint/78-22 assertions), `f1_analyze.py`, `analyze.py`
Support: `lp_local.py` (batched local reader), `sft_single.py` (LoRA training), `run_interrupt.py` (API-key shim)
E17/E18: `e17_gen.py`, `e17_eval.py`, `e17_switch.py`, `e17_run.sh`, `e17_switch_17b.py`, `e17_run_17b.sh`, `e18_probe_stress.py`
E20: `e20_gen.py`, `e20_select.py`, `e20_local.py`, `e3q_menu_cot.py`
Conditional/long-horizon: `e11_build.py`, `e11_eval.py`, `e13_run.py`

## data/
- `lp/items_200.jsonl` — Latent Premise items (200, four domains)
- `f1/items.jsonl` — paired note-format ablation items (100)
- `e16/items.jsonl` — fourth note-arm items (100, labeled / operator-only; see E16)
- `e17/items_*.jsonl` — three-seed note-ablation items (3 × 100; `switch`/`order` fields)
- `e20/items*.jsonl` — first-observation residual candidate pairs and six-question menus (200 natural / 100 balanced)
- `e2/test_heldout.jsonl`, `e2/test_reversed.jsonl`, `e2/pred_1.7b_heldout.jsonl`, `e2c/dev.jsonl` — writer/renderer matrices
- `e3/`, `e3z/` — paired rule items (400) and zero-shot rule items (200), with summaries
- `e3d/` — days-correction items (400), writer predictions, grammar selections
- `e3m/` — grammar-writer training/test items and held-out-operator test
- `e3a/`, `e3s/` — ambiguous-trace items and rule-set training/test items
- `e5/`, `e6/` — cross-family ledger items (unseen family, name-referencing variant)
- `e7/` — paired pricing traces (100 pairs) and frozen writer ledgers
- `e10/` — mixed training set (3,309 update + 4,000 consistency items)
- `e15/` — notation gradient: same 400 paired items, four note forms (symbolic / worded / rule-free / raw trace)
- `e14/` — multi-observation rule-induction items (random and regime-balanced)
- `e13/` — 30 twenty-step correction sequences for retention experiments
- `e12/` — 219 GSM8K items with a changed number, three memory forms, and gold answers
- `e11/` — conditional training set (update when consistent, refuse when not)
- `e9/` — wrong-rule variants (consistent / rule-value conflict / malformed) over the E8 test items
- `e8/` — learned-reviser splits: train (3,309 ledgers), dev, test_id (+ test_id_clean, the 209 prompts absent from train), test_chain, test_ood (unseen shipping), test_hard (5-step, half double-premise)

## results/
- `read4b_oracle/free.jsonl`, `readflash_*.jsonl` — E3 reader runs; `results/e3/read4b_learned.jsonl` is the E3
  "learned" condition, which is byte-identical to that experiment's oracle run (not the Table 3 writer run)
- `data/e4/read_writer.jsonl`, `data/e4/read_oracle.jsonl` — the 400-item paired identity audit behind Table 3
  (writer identity 374/400, revision 345/400; oracle 400/400, 363/400)
- `grammar.jsonl` — E3d grammar selections (identity 65)
- `probe.jsonl`, `probe_gen.jsonl`, `probe_menu.jsonl` — probing variants (100 / 67 / 84)
- `probe_menu_cot.jsonl`, `probe_menu_cot_behavioral.jsonl` — E3q explicit enumeration (150/150; behavioral 150/150)
- `pred_amb.jsonl`, `pred_unamb.jsonl` — rule-set writer outputs (150/150 sets)
- `e5_pred_new.jsonl`, `e6_pred_new.jsonl` — cross-family writer outputs
- `pred.jsonl` — E7 frozen ledgers (68/100 pairs)
- `e9/out.jsonl` — e8-4b answers on the E9 variants (detection + update behaviour)
- `e9/out_e10.jsonl`, `e10/pred_id.jsonl` — mixed adapter: detection and update regression
- `e15/read4b_{A,B,C,D}.jsonl` — notation gradient, 4B reader
- `e14/select.jsonl` — selector identity on the observationally ambiguous residue (49%)
- `e13/res_*.jsonl` — retention policies (none / fold / state / premise_lru / ruleonly)
- `e12/read200.jsonl`, `e12/read4b200.jsonl` — natural-trace pilot (n=219), question visible
- `e12/hidden_flash.jsonl`, `e12/hidden4b.jsonl` — same pilot with the question hidden
- `e11/pred_e9.jsonl` — conditional adapter: refusal on corrupted ledgers, updates on consistent ones
- `e8/` — base and tuned reviser outputs on id/chain/ood/hard, plus rollout_tuned and rollout_base (true cascade)
- `e16/out.jsonl`, `e16/out_17b.jsonl` — fourth note-arm reader outputs (4B / 1.7B)
- `e17/e17_*.jsonl` — three-seed reader outputs (4B; 3 × 400 rows)
- `e17_17b/e17_17b_*.jsonl` — three-seed reader outputs (1.7B; 3 × 400 rows)
- `e18/output.txt` — ten-probe identity-audit output
- `e20/` — E20 fixed-probe/filter outputs and model/4B probe-selection outputs (`fixed*`, `oracle*`, `model_cot_bal_shuffle2`, etc.); see `e20/RESULTS.md`

## v1.0.4 correction notes
- `CORRECTIONS.md` — max-parser/gold-test fix, paper 57→62 correction, and deprecated v1.0.3 component claims.
- `code/test_rulecheck.py` — gold min/max parser regression test.

## data/lp/ (v1.0.5 candidate)
- `items_200.jsonl`, `runs/{full,summary120,summary30,rag}.jsonl`, `summaries/*.jsonl`, and `README.md`.
- The full file has 200 `kept` (full trace) and 200 `dropped` (no-note) rows.
