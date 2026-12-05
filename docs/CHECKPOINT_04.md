# Checkpoint 4 — bounded concurrent auditing (v0.4.0)

## Scope and changes

Preserves the complete Checkpoint 3 hybrid auditor, model, seven policies, event contract and SQLite schema. Adds a shared per-process bounded thread pool (`src/dispatcher.py`), asynchronous HTTP admission and processing counters (`GET /api/processing/stats`), and reproducible benchmarking scripts. No new dependencies. Existing audit revision is unchanged because scheduling does not alter safety semantics. This is a development checkpoint, not a final Yubi submission.

- Default 2 worker threads, 200 admitted calls (running + queued), configurable by `VOICEGUARD_WORKERS` and `VOICEGUARD_CAPACITY`. Batch limit remains 100 calls and 4 MB; single request limit 2 MB. An entire request is rejected with 429 and Retry-After if insufficient capacity exists. No work from a rejected request is scheduled. Within a batch, same-ID items execute in order. Independent calls execute concurrently and result indexes restore input order; across requests, transactional first-commit wins.
- The dispatcher protects counter/reservation updates with one lock. Worker execution and SQLite operations happen outside it. Awaiting HTTP tasks are shielded from cancelling accepted futures; normal shutdown drains accepted work. One call's exception becomes a sanitized item error and releases capacity. SQLite retains its previous transactional and version-aware idempotency guarantees.
- Thread workers share one fitted read-only local model. CPU-bound Python code may be limited by the GIL and SQLite has a single writer. Two threads were best in the initial experiment; a process pool, batched writes and a persistent external job queue are possible future optimizations, not measured improvements.

## Verification

All 116 previous tests passed before changes. Final suite: **132 passed in 2.65s** in the development environment (16 added tests, including parameterized cases). Tests cover saturation, all-or-nothing admission, duplicate ordering, independent concurrency, cancellation, shutdown, exceptions, authenticated metrics, real database counts, API 429s, benchmark percentile math and reproducibility. No change to model accuracy or remaining P008–P010.

## Actual benchmark evidence

Environment: Python 3.13.5, Linux x86-64, AMD EPYC 9V74 host CPU (5 visible logical CPUs, cgroup quota 4 CPU equivalents, memory limit 4 GiB), scikit-learn 1.8.0, NumPy 2.3.5, SQLite 3.46.1. Model ID 4d45131d6cc835fa. See JSON reports for exact environment and measurements. Initial worker comparisons ran before the async HTTP refactor; the synchronous dispatch behavior is equivalent. The 100,000-call run began before that refactor and overlapped some later development tests and the longer/HTTP smoke experiments. These are individual development runs, not controlled repeated trials. No production SLA is inferred.

| Run | Calls | Workers | Wall seconds | Calls/sec | P95 admission-to-completion ms |
|---|---:|---:|---:|---:|---:|
| Initial comparison | 1,000 | 1 | 3.342 | 299.211 | 316.229 |
| Initial comparison | 1,000 | 2 | 2.447 | 408.628 | 231.111 |
| Initial comparison | 1,000 | 4 | 2.711 | 368.882 | 226.120 |
| Daily workload | 100,000 | 2 | 261.703 | 382.113 | 248.342 |
| Longer calls, 12 extra exchanges | 1,000 | 2 | 5.445 | 183.652 | 511.543 |

Initial comparison: 36.6% throughput improvement with 2 threads vs 1; 1, 2 and 4 workers produced identical result hashes. In each offline experiment, all calls persisted with zero processing errors, no known rule-safety mismatches, no reuse, and SQLite quick_check and foreign key checks passed. The daily workload had 22,820 PASS, 61,796 FAIL, 15,384 REVIEW_REQUIRED. It used 1,000 batches of 100 fresh synthetic calls, average 2.7 events/41.87 message characters; the longer run averaged 26.74 events/2,502.41 characters. Generator labels are for deterministic scenarios, not independent semantic accuracy evaluation. The large volume is not evidence that 100,000 independent language variants were correctly classified. The unchanged 35-row held-out semantic evaluation misses five unsafe calls. Never claim production safety or compliance.

Daily latency: engine-only mean/P50/P95/P99 = 1.285/1.213/1.631/2.305 ms; admission-to-completion = 131.754/130.287/248.342/299.543 ms. Nearest-rank percentiles. Timing includes in-process queueing and DB operations but not HTTP; wall time additionally includes generation, schema validation and in-memory reconciliation, excluding model setup and final integrity check. Full 100k elapsed exceeds three minutes, which is not the separate required one-command sample evaluation.

Real local HTTP: 4 simultaneous client threads, 400 synthetic calls in 4 batches of 100, default server capacity 200 and 2 workers. First run: 400 new, 0 failed, 2 HTTP 429 retries, 1.564 seconds (255.797 calls/sec including retry delay). Second run: 400 reused, 0 new, 0 failed, 2 HTTP 429 retries, 1.127 seconds. Database stayed at 400 audits. Peak admitted calls 200; peak running workers 2. This is a small closed-loop HTTP experiment, not a sustained or open-loop load test. Exact reports: `benchmarks/http_smoke.json`, `benchmarks/http_retry.json`. Run commands and other report paths are in README.md.

## Limits / next steps

At 100k/day averaged over 24 hours the required rate is 1.157 calls/sec; 10× average is 11.574 calls/sec. These are workload assumptions, not an official peak SLA. The benchmark does not cover real audio transcription, long uncontrolled transcripts, production ingress, external models, resource exhaustion, hard process death, or sustained real traffic. The queue is bounded **after** validation, not a limit on total HTTP connections or memory. The per-process counters and pending jobs are not durable; process termination may lose work that has not committed. Retry identical calls to recover, and use a durable queue and a database with better write concurrency for production. No hard deadline for worker execution or distributed admission. No model accuracy changes, no UI, Docker or final submission report. Windows install and 100k throughput on candidate hardware remain unverified. Next checkpoint: improve safety coverage and/or add the React dashboard on top of this API; final Docker reproducibility and report remain mandatory.
