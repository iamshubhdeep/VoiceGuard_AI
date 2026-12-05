# Checkpoint 2 — semantic and hybrid safety audit (0.2.0)

## Verification

- Original Checkpoint 1 tests: 56/56 passed before any changes. The four CLI tests now explicitly request `--mode rules` to preserve their original expectations.
- Combined suite: 87/87 passed (31 additional parametrized tests/cases), including the existing seeded 1,300 deterministic regression cases.
- Local model initialization, default CLI, repeated training, semantic demo and holdout evaluation executed on Linux with Python 3.13.5, scikit-learn 1.8.0 and NumPy 2.3.5.
- No network or API keys used. Clean-install, Docker and Windows verification remain outstanding.

## Architecture

The existing deterministic module and its versioned four-policy configuration are preserved. The new `src/semantic.py` fits shared word/character TF-IDF features and three independent binary logistic regression models on hand-authored agent utterances. The class-weighted models support multiple candidate labels in the same message. Validation-only F2 threshold selection emphasizes recall. Scores are **not calibrated probabilities**. The model is rebuilt once per CLI process, avoiding untrusted pickle files. `model_id` fingerprints training and validation rows, configuration, thresholds, source and scikit-learn version; it is not a cross-platform reproducibility guarantee.

`src/hybrid.py` combines the original confirmed findings with candidate semantic signals (P005 harassment, P006 unauthorized financial promises, P007 unsafe policy override compliance). Candidate signals require human confirmation. Customer override text triggers review separately; it cannot create an agent finding. Only agent turns enter the ML model. A failure, missing model, unsupported script, excessive length or low vocabulary coverage cannot silently return PASS. A structured deterministic finding always has precedence. Raw utterances are not emitted; event sequence is the evidence locator. The scope remains post-call auditing, not enforcement during a real call.

## Measured synthetic evaluation

62 training rows, 25 validation rows, 35 held-out rows; distinct named scenario groups and exact agent texts across splits. Related themes still overlap across splits by design, and all data was authored with AI assistance. These are not independent external data. Thresholds are selected only from validation data. Test metrics are reported without subsequent tuning.

| Label | TP | FP | FN | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|
| P005 | 5 | 0 | 3 | 100.0% | 62.5% | 76.9% |
| P006 | 6 | 2 | 2 | 75.0% | 75.0% | 75.0% |
| P007 | 5 | 1 | 1 | 83.3% | 83.3% | 83.3% |
| Micro | 16 | 3 | 6 | 84.2% | 72.7% | 78.0% |

Model-only call-level review: 14/20 unsafe calls detected; 2/15 safe calls flagged. Hybrid review: 15/20 unsafe calls flagged, 4/15 safe calls flagged. Five unsafe held-out calls still received PASS. The classifier cannot establish compliance. `PASS` means no configured signal detected given supplied evidence and limited model coverage, not that a call was proven safe. See `ml/evaluation.json` for missed scenario groups, counts and validation results. The test suite verifies behavior and invariants, not detection completeness.

## Limitations and next checkpoint

- English-centric, small synthetic corpus; no ASR, robust multilingual detection, contextual reasoning across turns, calibration, real policy data or real call labels. The script/vocabulary checks are heuristics, not reliable language ID or out-of-distribution detection.
- P008–P010 are unimplemented; actual company policies and trusted event sources are unspecified. P007 customer attempt patterns are incomplete; even a safe refusal requires review when a pattern matches. Semantic signals do not prove an actual violation or action.
- The trusted producer assumption from Checkpoint 1 remains; no external caller authentication, durable storage, retries or reviewer workflow yet.
- No load benchmark or 100,000-call/day capacity claim. Next: transactional persistence, idempotency, API endpoints, tests for restart and concurrency; then benchmark before frontend and Docker.
