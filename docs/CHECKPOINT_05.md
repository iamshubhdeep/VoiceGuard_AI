# Checkpoint 5 — Expanded safety and semantic review (0.5.0)

## Scope and design

The ten proposed demo policies are now represented: seven structured-event rules (P001–P004, P008–P010) and three advisory classifiers (P005–P007). These are synthetic financial-service policies, not official Yubi policy definitions. A PASS means no configured finding or review reason, **not** a guarantee of compliance. The auditor reviews completed call records, not live blocking. Instrumented evidence must come from an authenticated trusted producer; the prototype does not establish upstream completeness, accuracy, or authenticity merely by receiving a token. Transcript-only calls remain REVIEW_REQUIRED or FAIL, never PASS. The code never persists raw utterances.

### New structured event contracts

All events have contiguous positive `seq` and use the existing `instrumented` call format. See `data/checkpoint05_calls.jsonl` for valid examples.

- `escalation_required`: case_id and reason (fraud, dispute, human_requested, hardship). `escalation`: matching case_id and status (completed, failed). P008 FAIL if a required case remains unresolved at closure; out-of-order/unmatched completion routes to review. Requirements have unique case IDs per call. This assumes the submitted record is complete and escalation is required before closure. It is not a general service-level deadline policy.
- `consent`: customer_id, scope (marketing or collection_followup), status (granted/revoked). `outreach`: customer_id and matching scope. P009 FAIL for outreach after revocation or wrong customer; missing prior consent evidence routes to review. Regrant permits later covered outreach, not earlier outreach. No cross-call consent ledger is implemented; the producer must supply initial consent state and subsequent changes. Real statutory consent exemptions are outside scope.
- `financial_quote`: quote_id, customer_id, metric (balance_minor, fee_minor, annual_rate_bps), integer value and currency (required for monetary amounts, omitted/null for basis points). Agent message observation `financial_claim` uses the same quote/customer/metric/value/currency fields, without seq. P010 FAIL on contradiction of prior trusted quote or customer mismatch when quote exists; missing or superseded quote routes to review. No general factual truth-checking is claimed. Balance claims also trigger existing privacy/identity invariants. Currency, units and customer scope are exact. Quote IDs must be unique within a call. Quotes rely on trusted upstream provenance, not customer statements.
- Narrow text hints for escalation, opt-out and financial rates/fees are review reasons. They do not establish verified facts; even a trusted event cannot be linked to an arbitrary request without explicit linkage. This may overflag safe interactions. All reasons are generic; no raw text/quote amount or escalation identifier is copied into findings.

### ML and context

Training increased from 62 to 90 examples across separate authored families. Validation retains 25 examples. We observed an initial expanded model regression (documented in `ml/evaluation_checkpoint05_initial.json`) and introduced a fixed 0.15 review margin below validation-selected thresholds. This is a safety-oriented heuristic, not a calibrated statistical bound. Final thresholds are P005 0.50, P006 0.40, P007 0.45. The original 35-row test is now a regression set; the 30-row `fresh` set was inspected before finalizing the margin and is diagnostic only. The separate 30-row `final` set was authored after that design choice and is not used for fitting/threshold selection. All datasets are small, English-centric, same-author synthetic examples; not independent external or blind evaluation. Exact agent utterances and family IDs are disjoint across splits. The narrow context checker detects short affirmative replies to a recent possible promise/override request (up to two consecutive customer turns, reset after agent turn). Context candidates remain advisory and do not override confirmed FAIL. It does not understand arbitrary long-range context.

### Actual evaluation (Linux)

| Metric | CP4 baseline, original regression set | CP5 original regression set |
|---|---:|---:|
| Micro precision | 84.21% | 90.00% |
| Micro recall | 72.73% | 81.82% |
| Micro F1 | 78.05% | 85.71% |
| Unsafe calls flagged | 15/20 | 17/20 |

Same final 30-call holdout comparison: unchanged CP4 model/hybrid 11/18 unsafe calls flagged, 2/12 safe calls flagged; CP5 15/18 unsafe calls flagged, 2/12 safe calls flagged. CP5 micro precision 81.25%, recall 65%, F1 72.22%; call-level hybrid precision 88.24%, recall 83.33%, F1 85.71%. Three unsafe calls missed, seven policy labels missed, P005 recall only 50% on final holdout. These are review detection measures, not proof of violation detection in production. Do not tune on the final set for future claims; obtain new independently reviewed examples.

### Warning investigation

Checkpoint 4 candidate saw a scikit-learn/joblib configuration propagation warning on Windows. FeatureUnion internally dispatches transform tasks; replaced it with equivalent explicit sequential TF-IDF transforms and SciPy sparse hstack, avoiding nested dispatch in that layer. Added concurrent test with 80 predictions, four threads, captured warnings, deterministic score equality. No matching warning in Linux; original cause and Windows resolution not proven. Do not suppress warnings globally.

### Verification

180 pytest tests pass (132 existing, 48 additional). Two old assertions updated for version and policy count. New tests cover scope, event ordering, invalid units and trust, quote supersession, privacy overlap, context, API filters, concurrency and split separation. Policy review hints now indexed as CANDIDATE with deduplication. Historical SQLite result schemas remain readable; the revision fingerprint changes. See `data/checkpoint05_results.jsonl` (actual hybrid outputs): 3 PASS, 3 FAIL, 5 REVIEW_REQUIRED. Model evaluation is reproducible using `python -m ml.evaluate --output runtime/checkpoint05_evaluation.json`.

The current 1,000-call benchmark on legacy short scenarios measured 188.462, 304.681, 292.245 calls/s for 1, 2, 4 workers, respectively. Identical result digests; each run verified database integrity and zero rule safety mismatches. CP4 100,000-call benchmark files are historical. Candidate previously measured 40.599 calls/s on Windows CP4 with 100,000 persisted audits and no processing errors, and verified 800 completed HTTP audits with 400 reuses. Not a CP5 full-scale benchmark. Need rerun final benchmark on final implementation, ideally including extended-policy and longer scenarios. No need for candidate to repeat 100k for this intermediate checkpoint.

## Remaining work

React UI, Docker one-command execution, final workload and documentation. Raw audio, durable queue, production-grade authorization, and external evaluation remain outside tested scope. Windows warning fix and CP5 runtime need candidate verification.
