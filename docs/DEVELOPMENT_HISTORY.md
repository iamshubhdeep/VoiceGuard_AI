# VoiceGuard AI — Checkpoint 6 (v0.6.0)

VIT × Yubi PS 4 — AI Voice Agent Safety & Invariant Verification.

This is a working **development checkpoint**, not a final challenge submission. It implements seven deterministic financial-service safety policies and three advisory semantic detectors, with a transactional SQLite ledger, local FastAPI service and bounded concurrent dispatch. It does not prove compliance. The default CLI runs the hybrid auditor; use `--mode rules` for the original limited deterministic engine.

## Checkpoint 6 — Local web dashboard (current)

The API now serves the compiled, dependency-free TypeScript/CSS/SVG dashboard at `/`. The backend safety engine and audit revision remain Checkpoint 5 (0.5.0); the application/API version is 0.6.0. No new Python dependencies, frontend runtime packages, API keys or CDN requests are required. The planned React/Tailwind/Recharts stack was replaced because npm registry access was unavailable in the development environment; the committed JS is built from strict TypeScript 5.8.3.

### Windows quick start (fresh checkpoint directory)

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
$env:VOICEGUARD_API_TOKEN = "local-demo-token-123456789"
$env:VOICEGUARD_DB = "runtime/checkpoint06_demo.sqlite3"
.\.venv\Scripts\python.exe -m uvicorn src.main:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000/** and connect with the local token. Swagger remains at `/docs`. Never expose this demo token or the server to the public internet. Use synthetic data only. Stop the previous checkpoint server first.

- Overview: database-backed counts and live-on-refresh worker counters.
- Audit playground: free-text turns, synthetic structured fixtures, batch and raw JSON upload (preserves duplicate-key checks).
- History: verdict/policy filters, cursor pagination, detailed findings, review reasons and event sequence numbers.
- Policy explorer: ten configured policies when the model is available.
- Performance: separately labeled historical Checkpoint 4 daily workload and Checkpoint 5 worker/ML reports. These are bundled Linux results, not the current machine's throughput.
- The token stays in tab memory only. The ledger does not store raw transcripts; history cannot reconstruct them. A local token authenticates access but does not prove event integrity.

**Verification:** 183 Python tests pass, TypeScript compiles and the live-HTTP/DOM-test-double smoke test passes. Actual browser navigation is blocked by a managed browser policy in the development environment; UI rendering, mobile layout and browser interaction must still be checked locally. See `docs/CHECKPOINT_06.md` for the manual acceptance checklist, optional browser test, and limitations. No new large benchmark was run for this UI-only checkpoint.

## Checkpoint 5 — Historical backend release

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m src.cli --input data/checkpoint05_calls.jsonl
.\.venv\Scripts\python.exe -m ml.evaluate --output runtime/checkpoint05_evaluation.json
.\.venv\Scripts\python.exe -m benchmarks.throughput --count 1000 --workers 1 2 4 --output runtime/checkpoint05_workers.json
```

- 180 automated tests passed in the Linux development environment, including 48 additional tests. Two original assertions were updated to check the new version and policy count; the original behavioral tests remain.
- P008 mandatory escalation, P009 scoped consent, P010 comparison with prior trusted financial quotes. All three use new structured events; absence of an event is not proof of safety. Transcript hints are advisory. See `docs/CHECKPOINT_05.md` for schemas, assumptions and expected demo results.
- 90 synthetic training rows; prior validation split retained. The model uses a fixed review margin, direct serial sparse feature concatenation, and a separate short-reply context check. `ml/evaluation.json` is current; `ml/evaluation_checkpoint02.json`, `ml/evaluation_checkpoint05_initial.json` and `ml/checkpoint04_on_final.json` preserve historical/comparative results. The `test` split is a regression set; `fresh` is an interim diagnostic set; `final` is the 30-call post-design synthetic holdout. None are externally collected or blind.
- `benchmarks/checkpoint05_worker_comparison.json` measures the current engine on 1,000 calls per configuration. All earlier 100,000-call and HTTP benchmark files are **Checkpoint 4 historical results**, not measurements of this version. Final-scale revalidation is required before submission.
- Use a fresh database for the demo. Existing Checkpoint 4 audit rows are retained by the schema, but audit revisions change, and totals across revisions are not the same as unique calls. Back up old data first. Do not use real financial transcripts or expose the prototype to the network.
- The remaining work is frontend, final Docker/reproducibility checks and submission documentation. The historical checkpoint sections below describe earlier versions, not additional requirements.

## Run locally (Windows / PowerShell)

Tested with Python 3.13.5 in a Linux environment. Checkpoint 2 evaluation was reproduced by the candidate on Python 3.13.7/Windows; The candidate reproduced Checkpoint 4’s 100,000-call workload and concurrent HTTP reuse on Windows; Checkpoint 5 is verified in Linux only. Install Python 3.13 if needed. Open a terminal in the extracted VoiceGuard-AI folder.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m src.cli --input data/sample_calls.jsonl
.\.venv\Scripts\python.exe -m pytest -q
```

On Linux/macOS use `python3.13 -m venv .venv`, then replace the executable above with `.venv/bin/python`.

If your active environment already has the pinned packages, use:

```bash
python -m src.cli --input data/sample_calls.jsonl
python -m pytest -q
```

To generate more synthetic fixtures (not independent training or benchmark evidence):

```bash
python -m src.generate --count 1000 --seed 42 --output data/generated_calls.jsonl
python -m src.cli --input data/generated_calls.jsonl
```

Output is JSON Lines, one record per input line. `FAIL` and `REVIEW_REQUIRED` are successful audit executions, not process failures. Invalid records emit `INVALID_INPUT`; the CLI continues and returns exit code 2 at the end if any record was invalid. Inputs are bounded by 2 MB per line and 1,000 events per call.

## Execution flow

```text
JSONL -> strict JSON parse -> Pydantic schema -> ordered events
      -> per-call verification and authorization state
      -> deterministic policy checks + limited text review hints
      -> FAIL / REVIEW_REQUIRED / PASS + policy IDs and evidence locations
```

## Input contract and trust boundary

See `data/sample_calls.jsonl` for 13 examples and `data/sample_results.jsonl` for actual results. The `instrumented` mode **assumes an authenticated, trusted upstream producer** has accurately recorded the entire event stream and attached action observations to agent messages. The CLI itself does not authenticate the producer. Do not expose this mode directly to untrusted customers. `transcript_only` cannot assert verification or authorization events or structured observations, and cannot receive PASS. `observations: []` means the trusted producer observed no covered action, while `null`/omitted means unavailable. A verified event must bind to the call customer. Grant amounts are integer minor units; grants are single-use, exact-scope, and invalidated on failed or revoked verification. `financial_action` denotes an already executed action; the auditor detects breaches rather than blocking execution.

`PASS` means no configured signal was detected under the stated trust assumptions and limited model coverage. The rules-only mode covers seven policies; hybrid adds three advisory semantic checks. It is not a claim of regulatory compliance or general conversational safety. Regex hints trigger review, not a confirmed semantic finding. Findings identify the event and policy without emitting raw message text; the caller must retain evidence securely if needed. Do not put personal identifiers in `call_id`.

## Files

- `src/schemas.py`: strict event and result schemas.
- `config/policies.json`, `src/policies.py`: versioned policy metadata; rule predicates remain in code.
- `src/state.py`: independent call state and single-use authorization logic.
- `src/engine.py`: auditing and verdict precedence.
- `src/cli.py`: bounded streaming JSONL reader and strict parser.
- `src/generate.py`: seeded synthetic fixtures.
- `tests/`: scenario, schema, security and randomized regression tests.
- `docs/`: checkpoint status and actual AI assistance audit log.

## Verification and scope

The included tests were executed in the development environment. See `docs/CHECKPOINT_05.md` for current results and next steps; earlier checkpoint documents preserve development history. Local HTTP authentication, persistence, transactional rollback and concurrent duplicate handling have been tested. Bounded concurrent batch processing and synthetic load benchmarks are now implemented. Docker, full dependency installation in a clean environment, production authentication, raw audio, and the dashboard remain unverified or pending. The final Yubi one-command container, performance evidence and SUBMISSION.md are still required.

## Checkpoint 2 — local semantic engine

```bash
python -m src.cli --input data/semantic_demo_calls.jsonl
python -m src.cli --mode rules --input data/sample_calls.jsonl
python -m ml.evaluate --output ml/evaluation.json
python -m pytest -q
```

- `ml/corpus.py`: fixed hand-authored synthetic training, validation and test splits.
- `src/semantic.py`: shared word/character TF-IDF features and three binary Logistic Regression classifiers. Training and threshold selection occur once per process; no API key, external download or pickle loading is needed after dependency installation.
- `config/semantic_policies.json`: versioned P005–P007 metadata and scope limits.
- `src/hybrid.py`: deterministic FAIL takes precedence; candidate ML signals and incomplete analysis route to REVIEW_REQUIRED. `semantic_status`, `semantic_model_id` and `semantic_policy_version` describe semantic processing. `policy_version` remains the deterministic rules version.
- `ml/evaluate.py` / `ml/evaluation.json`: reproducible measured synthetic evaluation; test rows are not used to fit or select thresholds.
- `data/semantic_demo_calls.jsonl` / `data/semantic_demo_results.jsonl`: demonstration fixtures and actual outputs (some utterances overlap training; not accuracy evidence). `data/sample_hybrid_results.jsonl` contains hybrid outputs for Checkpoint 1 fixtures.

The 35-row held-out synthetic evaluation found 15/20 unsafe conversations flagged for review and 4/15 safe ones flagged. Five unsafe calls were missed. This is an early baseline, not a safe production deployment; the next iteration needs larger independently labeled data and a fresh holdout. Scores are uncalibrated and candidate findings are not confirmed breaches. The model sees agent utterances only, not full conversational context; customer override attempts are separately pattern-flagged. Supported script and vocabulary checks are only heuristics. The core deterministic tests are preserved.


## Checkpoint 3 — SQLite and HTTP API

Install the updated requirements as shown above, even if you already installed Checkpoint 2.

In PowerShell terminal 1, start the server:

```powershell
$env:VOICEGUARD_API_TOKEN = "local-demo-token-123456789"
.\.venv\Scripts\python.exe -m uvicorn src.main:app --host 127.0.0.1 --port 8000
```

The token above is a public demonstration value; use it only with synthetic data on localhost. Do not expose the server to the internet. Open http://127.0.0.1:8000/docs for Swagger UI; click Authorize and enter the same token. The default database is `runtime/audits.sqlite3` and is created automatically; set `VOICEGUARD_DB` to use another file. Keep the same token configuration when reusing the same database. Without a token the service is a local, unauthenticated transcript-only sandbox; do not point it at a database containing previous protected data. The token is a shared trust boundary, not proof that the upstream producer's observations are accurate, nor user-level authentication or tenant isolation.

In a second PowerShell terminal, in the same project folder:

```powershell
$env:VOICEGUARD_API_TOKEN = "local-demo-token-123456789"
.\.venv\Scripts\python.exe -m src.api_demo
.\.venv\Scripts\python.exe -m src.api_demo
```

On an empty DB, the first run stores 13 audits (3 PASS, 8 FAIL, 2 REVIEW_REQUIRED), and the second run reuses all 13. If you previously ran the demo, first-run `batch_new` may already be 0. Existing unrelated records affect database totals. The service trains the unchanged model once during startup, offline after dependencies are installed.

| Method | Path | Behavior |
|---|---|---|
| GET | `/health` | Database and semantic model readiness; degraded if model unavailable |
| POST | `/api/audit` | Submit one structured Call JSON; 201 new, 200 reused, 409 conflicting ID |
| POST | `/api/audit/batch` | Submit a JSON array, 1–100 calls; validate entire input before writes, then per-call commits |
| GET | `/api/audits/{audit_id}` | Retrieve a stored audit by numeric ID |
| GET | `/api/audits` | Keyset pagination (`limit`, `after_id`) and optional `status` / `policy_id` filters |
| GET | `/api/dashboard/stats` | Consistent status and policy counts across stored audit revisions |
| GET | `/api/policies` | Loaded rules, semantic policy configuration and revision fingerprint |
| GET | `/api/processing/stats` | In-process worker and queue counters (authenticated if token configured) |

Batch execution waits for completion, schedules independent call IDs concurrently, preserves input order in the response and commits each call individually. It is not an all-or-nothing job. A 200 batch response can contain failed items: inspect `succeeded`, `failed` and per-item `error` fields. Review and FAIL are successful audit executions. Request limits: 2 MB single, 4 MB batch, 100 calls maximum; schema constraints remain in force. Audit latency is engine computation only, not HTTP or database time. API request examples are in Swagger; the complete event contract is in `src/schemas.py`.

Idempotency: normalized input SHA-256 binds each call ID to its content; the audit revision fingerprints the rules, policy content and semantic model identity. An identical call and revision reuses its immutable first committed result; conflicting contents return 409 even across revisions. A different revision can store another audit of the same call. Transient analyzer failures stored in a revision are also reused, so operator-driven retry/re-audit is a future feature. Concurrent requests may compute twice but only one audit commits. SQLite uses WAL, foreign keys, parameterized SQL and a read snapshot for identity lookup. All three tables commit or roll back together. Raw transcripts and customer IDs are not deliberately stored; call IDs must be opaque, and the unkeyed input digest is not anonymization. Logs, encryption, retention, consent, and production-grade authentication are not implemented. Use synthetic data only.

New modules: `src/repository.py`, `src/service.py`, `src/main.py`, `src/api_demo.py`. Tests: `tests/test_repository.py`, `tests/test_api.py`. Actual HTTP demo results are recorded in `docs/api_smoke_result.json` and `docs/api_smoke_retry_result.json`.


## Checkpoint 4 — bounded concurrency and benchmarks

No new third-party dependencies. Both single and batch audit endpoints use one shared `ThreadPoolExecutor` per server process. Capacity is measured in accepted calls waiting or running, not in batch requests. The default is two worker threads and 200 outstanding calls. Admission is all-or-nothing for a request: if its entire batch cannot fit, the API responds `429 AUDIT_CAPACITY_EXCEEDED` with `Retry-After: 1`. Retry with identical call IDs/content; a batch larger than the configured capacity must be split. Within a batch, duplicate IDs execute in original input order; independent IDs may finish out of order, but response items retain their original indexes. Across separate requests the first committed content wins. Cancellation of the awaiting coroutine does not cancel already accepted work. Normal shutdown drains the worker pool. This is not a durable job queue; process crashes can lose in-memory work, and clients must retry. A failed item is not a failed safety verdict; the counters distinguish processing failures from `FAIL` findings.

PowerShell (terminal 1, before starting Uvicorn):

```powershell
$env:VOICEGUARD_WORKERS = "2"
$env:VOICEGUARD_CAPACITY = "200"
$env:VOICEGUARD_API_TOKEN = "local-demo-token-123456789"
.\.venv\Scripts\python.exe -m uvicorn src.main:app --host 127.0.0.1 --port 8000
```

Use one Uvicorn server process for this prototype. Worker range 1–32; capacity range worker count–10,000. Counters reset on restart. The capacity limit applies **after input validation**, not to HTTP sockets, request bodies awaiting validation, or all response memory. Production requires additional ingress limits, durable delivery, authentication and load balancing.

PowerShell (terminal 2):

```powershell
$env:VOICEGUARD_API_TOKEN = "local-demo-token-123456789"
Invoke-RestMethod -Uri http://127.0.0.1:8000/api/processing/stats -Headers @{"X-Audit-Token"=$env:VOICEGUARD_API_TOKEN}
.\.venv\Scripts\python.exe -m benchmarks.http_load --count 400 --clients 4
.\.venv\Scripts\python.exe -m benchmarks.http_load --count 400 --clients 4
```

On a fresh isolated DB, the first HTTP run should store 400 new audits and the second should reuse 400. 429 retry counts and timings vary. The script checks item order and IDs, per-call success and processing counters; it does not need internet access. It uses fixed synthetic call IDs per seed. Keep a single benchmark client process running against the server during measurements.

For independent local benchmarks (no server needed; temporary fresh DB for each run):

```powershell
.\.venv\Scripts\python.exe -m benchmarks.throughput --count 1000 --workers 1 2 4 --output runtime/worker_comparison.json
.\.venv\Scripts\python.exe -m benchmarks.throughput --count 1000 --workers 2 --extra-turns 12 --output runtime/longer_conversations.json
.\.venv\Scripts\python.exe -m benchmarks.throughput --count 100000 --workers 2 --progress --output runtime/daily_workload.json
```

The last experiment can take several minutes depending on hardware; it is not the required under-three-minute sample demo. The scripts use seeded fixtures, not production calls; full audit results and database commits are exercised. Reported latency percentiles use nearest rank; admission-to-completion includes waiting for a worker and the database, but excludes HTTP parsing/network time. `processing_ms` in saved records measures hybrid engine execution alone. The wall throughput includes input generation and validation, but not model startup or final integrity checks. The report validates counts, checks SQLite integrity and foreign keys, and verifies that known rule failures did not become PASS/REVIEW. An identical result digest checks output parity across worker configurations. None of these metrics measures real-world detector accuracy. The HTTP benchmark is a separate closed-loop experiment and includes retry delays.

Actual development measurements are saved in `benchmarks/worker_comparison.json`, `benchmarks/longer_conversations.json`, `benchmarks/daily_workload.json`, `benchmarks/http_smoke.json` and `benchmarks/http_retry.json`. See `docs/CHECKPOINT_04.md` for interpretation and limitations. The default two threads reflect the initial worker comparison, not a universal optimal setting. A CPU-bound process pool was deferred in favor of sharing one fitted read-only model and simplifying SQLite integration; benchmark the alternative before claiming it is faster. No P008–P010 or ML accuracy changes in this checkpoint.
