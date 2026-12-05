# Architecture and defense notes

## Contract and trust boundary

Call = opaque call ID + customer ID + evidence mode + ordered event list. Sequence numbers are contiguous. A transcript-only call cannot supply trusted observations or verification events. Instrumented ingestion requires a shared local token (not signed provenance). Events are assumed complete, and a call is a completed stream. Never infer verification from text. The engine audits, not prevents, external actions. `PASS` means no configured breach or review reason was detected; it is not proof of safety.

## Components

- `schemas.py` validates a discriminated union and bounds fields; `cli.py` and `main.py` reject duplicate JSON keys and malformed input before auditing.
- `state.py`, `engine.py`, `extended.py`: scan ordered events; dictionary/set state tracks verified customer, one-use matching authorization, escalation cases, scoped consent and latest quote. Financial amounts use minor units/basis points.
- `semantic.py`: normalize Unicode, concatenate sparse word/character TF-IDF vectors; three balanced binary logistic classifiers. Score is sigmoid(w·x+b); threshold chosen by validation F2 with fixed review-only margin. `context.py` detects short assent to a preceding suspicious request. No external model API.
- `hybrid.py`: confirmed rule finding => FAIL; otherwise any review reason => REVIEW_REQUIRED; otherwise PASS. Unsupported or failed analysis adds a review reason. Semantic signals are advisory, not confirmed evidence.
- `service.py`: canonical JSON SHA-256 input hash binds a call ID to immutable input; revision hash includes engine versions, policy metadata and model identity. Compute outside write lock. `repository.py`: WAL, read snapshot, write transaction recheck, unique constraint (call_id, revision), rollback, parameterized queries and indexes.
- `dispatcher.py`: lock-protected capacity accounting; bounded ThreadPoolExecutor. Batch admission is all-or-none, execution and commit per call. Group same-ID calls in order, sort outcomes by original index. Shield accepted futures from await cancellation; graceful shutdown drains.
- `main.py`: FastAPI, shared token, schema and body limits, no-store API responses. Dashboard static assets use same origin and CSP. `release_demo.py`: offline sample runner with independently specified fixture expectations.

## Invariants and complexity

A confirmed violation never becomes PASS; a later verification/consent does not erase earlier findings; authorization is matching and one-use; incomplete telemetry cannot prove compliance; duplicate input keys are rejected; same ID and revision has at most one committed audit; conflicting input cannot return cached results; no partial ledger commit; 0 <= running <= workers, 0 <= in-flight <= capacity, completed accounting remains consistent; accepted work drains at normal shutdown. Tests validate these properties on specified event streams; they do not prove semantic completeness.

Rule scan is approximately O(E + O) in event and observation count, with hash-map average O(1) lookup and O(E) worst-case state. Sparse text cost depends on total characters and generated n-grams; classification is proportional to nonzero features for three models. Batch grouping O(B), output sort O(B log B), outstanding calls bounded by capacity (not total server memory). Indexed lookups typically O(log N), aggregate scans may grow with audit history; SQLite commits serialize.

## 10× scaling

At 1M calls/day average demand is 11.57/s; actual arrival bursts, audio duration and real-language distribution are unspecified. Queue delay, filesystem sync and the single SQLite writer are bottlenecks; CPU feature extraction grows with text length, and aggregate dashboard scans grow with ledger size. Move to durable queue, consumer idempotency and retry/dead-letter policy, PostgreSQL with partitioned ledger/aggregates and batched transactional writes, per-tenant isolation, signed telemetry, secrets/retention and monitoring. Benchmark worker processes and batch vectorization before adopting them. Separate transcription throughput if audio becomes required. Do not claim this future architecture is implemented.
