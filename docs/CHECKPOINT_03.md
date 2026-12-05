# Checkpoint 3 — Transactional persistence and API (0.3.0)

## Scope
Cumulative source from Checkpoint 2. The original rule and semantic engines, training data and thresholds are unchanged. SQLite repository, version-aware idempotency, local FastAPI service and a standard-library HTTP demo are implemented. Policies P008–P010 and semantic quality improvements remain pending.

## Verified results
Environment: Linux, Python 3.13.5, SQLite via stdlib, FastAPI 0.128.2, scikit-learn 1.8.0. Original 87 tests passed before changes; final 116 tests passed (29 added). The tests cover rollback after a partial write, concurrent identical and conflicting calls, lookup snapshot race, persistence across repository reopening, no raw transcript in SQL dump, API authentication, strict parsing and limits, pagination, per-call batch conflict handling, and degraded model behavior. Eight concurrent requests for identical input produced exactly one committed record; two conflicting requests produced one successful record and one conflict. The race regression failed on the original implementation and passed after the read-transaction fix. See AI usage log.

Actual Uvicorn HTTP smoke test against an empty SQLite file: 13/13 sample calls stored, 3 PASS / 8 FAIL / 2 REVIEW_REQUIRED. Single replay returned 200 and reused=true; retrieval matched stored output. Second full batch: 13 successful responses, zero new records, total audits still 13. See JSON reports. These are functional smoke tests, not performance benchmarks.

## Data and architecture
HTTP -> size-limited strict JSON parsing -> schema validation -> shared-token trust boundary -> AuditService -> canonical input digest/revision lookup -> existing hybrid engine (only if no prior result) -> transactional SQLite persistence -> JSON response. The normalized `calls` table binds each call ID to one input fingerprint. `audits` uniquely binds each call and revision to its immutable result. `violations` indexes confirmed findings and advisory candidate signals, and supports filtering without scanning JSON. Status and policy counts are computed from a consistent database snapshot. The complete result is retained as JSON, without raw utterances. Use opaque synthetic identifiers.

## Limitations and next steps
- Local prototype, not production security. Shared token is not producer attestation, tenant isolation, identity management, encryption or retention policy. The no-token mode is an unauthenticated sandbox; never expose it or reuse a protected database in it. No real customer data.
- SQLite is a single-writer database. Concurrent duplicate handling is tested, but there is no bounded worker pool, durable job queue, retry scheduling or 100,000-call benchmark yet. Batches execute sequentially, at most 100 calls/4 MB per request. HTTP request concurrency uses framework threads. Duplicate work may occur before the winning commit.
- First committed result is immutable for a given revision, including degraded per-call results. A later re-audit needs an explicit operator workflow or revised version; not implemented.
- Evidence pointers only, no persisted raw text; external secure evidence source is necessary for investigation. A plain SHA-256 digest is not anonymization. No centralized sanitized logging, encryption, or access control beyond the local shared token.
- No model changes. Prior 35-row held-out test still shows five missed unsafe calls. No audio, full context, language guarantees, or claim of production compliance.
- Tests and real HTTP smoke check were run in the available Linux environment using installed pinned dependencies. Clean-environment installation, Windows API operation, Docker and final Yubi one-command execution are still unverified. `SUBMISSION.md` is not final yet.

Next checkpoint: bounded concurrent processing, larger stress workloads, retry/error tracking and measured throughput; then minimal dashboard and reproducibility. Prioritize these before optional features.
