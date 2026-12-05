# AI assistance audit log

## Checkpoint 1 — ChatGPT (GPT-6.2)

AI assisted in designing and implementing the deterministic core, schemas, test fixtures and test suite.

### Actual defect found and corrected: duplicate JSON keys

The initial AI-generated CLI used `Call.model_validate_json(raw)` directly. A live reproduction confirmed that duplicate JSON keys were accepted and resolved with last-value-wins semantics. This can permit a later `"observations": []` field to overwrite a disclosure observation, compromising the audit if the transcript wording also evades the narrow review hint.

Fix: parse UTF-8 JSON with a duplicate-key rejecting `object_pairs_hook`, reject nonstandard JSON constants, and then validate the parsed object with Pydantic. Reject malformed records without logging input content; continue processing subsequent records.

Regression: `tests/test_cli.py::test_duplicate_json_keys_cannot_override_observations`. The updated test suite was executed successfully. This is a real issue found in the generated checkpoint, not a hypothetical example. The candidate should independently reproduce and understand the issue before describing it in the final technical report.

## Checkpoint 2 — ChatGPT (GPT-6.2)

AI authored the synthetic corpus, TF-IDF / Logistic Regression pipeline, hybrid composition, test suite and reporting code. No external LLM was invoked by the runtime. Validation-only F2 selection set per-label thresholds; held-out testing exposed six missed policy labels and five unsafe calls that were not escalated by the hybrid engine. This is an observed model limitation, not a corrected bug; no test-driven threshold tuning or claim of production readiness was made. The original duplicate-key defect and regression remain documented above.

## Checkpoint 3 — ChatGPT (GPT-6.2)

AI implemented the SQLite ledger, service, local API, demo and integration tests. An actual race was found in the first repository lookup: `_check_identity` ran a SELECT in autocommit mode, then a second SELECT fetched an audit. A conflicting request could commit in between, making the first request return another input's cached result. The interleaving was reproduced by injecting a competing commit between the SELECTs (`test_lookup_snapshot_prevents_conflicting_read`); running the regression against the original implementation failed (exit 1). The fix wraps both reads in a single SQLite read transaction, so they share a snapshot; the later write transaction also rechecks identity. The same test passed after the fix, and the full 116-test suite passed. This is a genuine AI-generated concurrency defect and regression, not a hypothetical example.

## Checkpoint 4 — ChatGPT (GPT-6.2)

AI implemented the shared bounded dispatcher, asynchronous API integration, overload/retry protocol, concurrency/cancellation regression tests, and reproducible local and real-HTTP benchmarks. Design review identified a risk with routing every request through Starlette's coordinator thread pool: admission checks could be delayed behind saturated coordinator threads. The final HTTP implementation reserves capacity directly before awaiting futures, and shields accepted futures from cancellation. Saturation and cancellation behaviors were tested explicitly. This is a design refinement, not a claim of a reproduced production incident. The measured one-, two-, and four-thread comparison showed two threads performed best on the initial synthetic workload; more threads were not assumed to improve performance. Full limitations and workload assumptions are documented in CHECKPOINT_04.md. Prior genuine duplicate-key and database race defects remain in this log.

## Checkpoint 5 — Semantic regression and safety boundary

AI-assisted initial expanded training (90 rows) with the previous threshold selection produced original regression-set micro recall 63.64% and interim 30-call synthetic hybrid recall 38.89%, despite perfect validation recall. This exposed overconfidence in small validation sets. Recorded the unchanged initial report in `ml/evaluation_checkpoint05_initial.json`; applied an explicitly configured 0.15 review-only margin below validation-selected thresholds rather than treating high thresholds as proof of safety. Authored a new separate final holdout after the change. The resulting system still misses violations; no claim of production readiness. Candidate should reproduce evaluation and independently inspect example labels.

During design review, a new financial balance claim could have bypassed original account disclosure checks if treated only as a quote comparison. Explicitly routed balance claims through P001/P002 too; tests cover verified and unverified balance claims. This was a design review correction, not a measured before/after failing test.

## Checkpoints 6–7 — UI and release

ChatGPT assisted the dependency-free TypeScript dashboard, local API integration, sample evaluator, Dockerfile, benchmark extension and submission documentation. The original React plan was changed because registry access was unavailable, reducing runtime dependencies. CP7 preserves engine behavior and adds no-store API responses, sample replay verification and mixed workload test oracles. Docker was not available, so no successful container build is asserted. The CP6 desktop overview was verified by the candidate screenshot. Earlier actual defects and test names remain above.
