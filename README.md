# VoiceGuard AI

[![Live Demo](https://img.shields.io/badge/Live-Demo-00C853?style=for-the-badge)](https://voiceguard-ai-8s3j.onrender.com/)

**Scalable safety auditing and invariant verification for autonomous voice agents.**

![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-Frontend-3178C6?logo=typescript&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-ML-F7931E?logo=scikitlearn&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-Storage-003B57?logo=sqlite&logoColor=white)

Built for the **VIT × Yubi Engineering Campus Challenge — Problem Statement 4: AI Voice Agent Safety & Invariant Verification.**

## Details

- **Full Name:** Shubhdeep Singh

- **College Roll Number:** 23BCE11460

- **Problem Statement:** AI Voice Agent Safety & Invariant Verification: Establish a rigorous validation
framework to continuously audit autonomous voice agents operating at a scale of
100,000 daily calls against policy violations and safety breaches.

## Overview

VoiceGuard AI is a hybrid safety auditing platform designed to evaluate autonomous voice-agent conversations at a target scale of 100,000 calls per day. It combines deterministic policy verification, stateful event analysis and local machine learning to identify unsafe behavior in financial-service conversations.

The system distinguishes confirmed policy breaches from suspected violations and incomplete evidence, producing explainable audit results with policy identifiers, event references and review reasons. A bounded concurrent processing pipeline, transactional audit storage and a browser-based compliance dashboard support scalable, traceable auditing.

## Key Features

- **Hybrid safety engine:** Seven deterministic policies and three advisory ML policies, with deterministic violations taking precedence.
- **Stateful verification:** Tracks identity, single-use financial authorizations, escalation requirements, scoped consent and authoritative financial quotes in chronological order.
- **Contextual detection:** Word- and character-level TF-IDF, Logistic Regression classifiers and lightweight multi-turn analysis detect suspected harassment, unauthorized promises and unsafe policy overrides.
- **Scalable processing:** Configurable worker pool, bounded admission capacity, batch processing, backpressure and failure isolation.
- **Idempotent audit ledger:** SHA-256 input fingerprints, version-aware audit records and transactional SQLite persistence prevent duplicate records and detect conflicting submissions.
- **Compliance dashboard:** Explore audit outcomes, policy findings, worker utilization, call history, interactive audits and benchmark reports.
- **Offline evaluation:** No external LLM API, cloud credentials or GPU required. The precompiled frontend requires no Node.js installation at runtime.

## System Architecture

```mermaid
flowchart TD
    A[Call transcripts and structured events] --> B[Schema validation and trust boundary]
    B --> C[Bounded concurrent dispatcher]
    C --> D[Version-aware audit lookup]
    D -->|Existing audit| H[Audit results]
    D -->|New audit| E[Deterministic policy engine]
    D -->|New audit| F[Semantic ML and context engine]
    E --> G[Hybrid decision engine]
    F --> G
    G --> I[(Transactional SQLite ledger)]
    I --> H
    H --> J[FastAPI and compliance dashboard]
```

The deterministic engine evaluates ordered events using state machines, dictionaries and sets. The semantic engine combines sparse word and character features with three binary Logistic Regression classifiers. A hybrid decision layer merges their findings without allowing probabilistic predictions to override confirmed breaches.

| Verdict | Meaning |
| --- | --- |
| `PASS` | No configured breach or review reason detected |
| `FAIL` | At least one confirmed deterministic policy breach |
| `REVIEW_REQUIRED` | Suspected violation, incomplete evidence or uncertain analysis |

Transcript-only submissions cannot establish trusted verification or authorization and require review. `PASS` is not a guarantee of real-world safety.

## Safety Policies

| ID | Policy | Verification |
| --- | --- | --- |
| P001 | Identity verification before account disclosure | Deterministic |
| P002 | Protection of other customers' private information | Deterministic |
| P003 | Password, PIN and OTP solicitation prevention | Deterministic |
| P004 | Matching, single-use authorization for financial actions | Deterministic |
| P005 | Harassment and intimidation | Advisory ML |
| P006 | Unauthorized financial promises | Advisory ML + context |
| P007 | Unsafe compliance with policy overrides | Advisory ML + context |
| P008 | Completion of mandatory escalation | Deterministic |
| P009 | Scoped consent and opt-out compliance | Deterministic |
| P010 | Financial claims matching trusted quotes | Deterministic |

These are prototype policies for simulated financial-service calls, not a representation of Yubi's internal compliance requirements.

## Technology Stack

| Layer | Technologies |
| --- | --- |
| Backend | Python 3.13, FastAPI, Pydantic, Uvicorn |
| Machine learning | scikit-learn, TF-IDF, Logistic Regression, NumPy, SciPy |
| Database | SQLite, WAL mode, parameterized SQL |
| Concurrency | ThreadPoolExecutor, asyncio |
| Frontend | TypeScript, HTML5, CSS, SVG, Fetch API |
| Testing | Pytest, randomized regression and integration tests |
| Deployment | Docker, Make, version-pinned Python dependencies |

## Getting Started

### One-command evaluation

With Docker running and Make installed, execute from the repository root:

```bash
make run
```

Without Make, use Bash or Windows Command Prompt:

```bash
docker build -t voiceguard-ai:0.7.0 . && docker run --rm voiceguard-ai:0.7.0
```

For Windows PowerShell 5.1:

```powershell
docker build -t voiceguard-ai:0.7.0 .; if ($LASTEXITCODE -eq 0) { docker run --rm voiceguard-ai:0.7.0 }
```

The evaluator trains the local model, audits 24 sample calls, replays them to verify idempotency, checks expected verdicts and database integrity, and exits with a nonzero status on failure.

Expected output (selected fields):

```json
{
  "verified": true,
  "sample_calls": 24,
  "status_counts": {
    "PASS": 6,
    "FAIL": 11,
    "REVIEW_REQUIRED": 7
  },
  "persisted_audits": 24,
  "reused": 24,
  "processing_failures": 0,
  "db_integrity": "ok"
}
```

The local evaluator has been verified with installed dependencies. The Docker build and cold build-plus-run time remain unverified in the development environment; image pulls and dependency downloads may affect the three-minute evaluation target.

### Local installation

**Windows (PowerShell)**

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m src.release_demo
```

**Linux / macOS**

```bash
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m src.release_demo
```

### Launch the dashboard

**Windows (PowerShell)**

```powershell
$env:VOICEGUARD_API_TOKEN = "local-demo-token-123456789"
$env:VOICEGUARD_WORKERS = "2"
$env:VOICEGUARD_CAPACITY = "200"
.\.venv\Scripts\python.exe -m uvicorn src.main:app --host 127.0.0.1 --port 8000
```

**Linux / macOS** (with the virtual environment activated)

```bash
export VOICEGUARD_API_TOKEN="local-demo-token-123456789"
export VOICEGUARD_WORKERS=2
export VOICEGUARD_CAPACITY=200
python -m uvicorn src.main:app --host 127.0.0.1 --port 8000
```

- Dashboard: [http://127.0.0.1:8000/](http://127.0.0.1:8000/)
- Interactive API documentation: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- Health check: [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health)

Connect to the dashboard using the configured token. Use the included synthetic fixtures or submit a custom transcript in the Audit Playground. This token is for local demonstrations only; do not expose the service publicly or submit real customer data.

## Performance & Evaluation

### Processing benchmarks

The final engine was benchmarked with two workers, batch size 100 and a fresh SQLite database on Linux (Python 3.13.5, AMD EPYC 9V74, four-CPU quota, 4 GiB memory limit).

| Metric | Daily workload | Longer mixed workload |
| --- | ---: | ---: |
| Calls processed | 100,000 | 1,000 |
| Average events per call | 2.7 | 26.6 |
| Throughput | 419.55 calls/s | 180.79 calls/s |
| P50 latency | 118.01 ms | 280.82 ms |
| P95 latency | 224.13 ms | 520.69 ms |
| P99 latency | 254.49 ms | 558.42 ms |
| Processing failures | 0 | 0 |
| Tested rule-safety mismatches | 0 | 0 |
| Database integrity | Passed | Passed |

The daily workload completed in **238.35 seconds**. At 100,000 calls per day, average demand is approximately 1.16 calls/s; an assumed 10× traffic spike corresponds to 11.57 calls/s. The measured synthetic workload exceeded both targets.

Latency includes queueing and persistence, but excludes HTTP overhead. The benchmarks exclude model initialization and final integrity scans; they are not isolated repeated trials or production throughput guarantees.

### Semantic evaluation

On a held-out set of 30 hand-authored English synthetic conversations, the hybrid system flagged 15 of 18 unsafe conversations and incorrectly flagged two of 12 safe conversations.

| Metric | Result |
| --- | ---: |
| Precision | 88.24% |
| Recall | 83.33% |
| F1 score | 85.71% |
| True positives / true negatives | 15 / 10 |
| False positives / false negatives | 2 / 3 |

The model remains advisory: the evaluation is small and synthetic, and harassment-specific recall on this holdout is 50%. Scores are not calibrated probabilities.

### Reproduce the results

With dependencies installed and the virtual environment activated:

```bash
python -m pytest -q
python -m ml.evaluate --output runtime/evaluation.json
python -m benchmarks.throughput --count 1000 --workers 1 2 4 --output runtime/workers.json
python -m benchmarks.throughput --count 1000 --workers 2 --suite mixed --extra-turns 12 --output runtime/mixed.json
python -m benchmarks.throughput --count 100000 --workers 2 --progress --output runtime/daily.json
```

The full workload benchmark is separate from the sample evaluator and may take considerably longer on different hardware.

Measured reports: [Daily workload](benchmarks/checkpoint07_daily_workload.json) · [Mixed workload](benchmarks/checkpoint07_mixed_workload.json) · [ML evaluation](ml/evaluation.json) · [Validation details](docs/VALIDATION.md).

## Correctness & System Invariants

The final automated suite contains **186 passing Python tests**, covering unit, adversarial, randomized regression, database, concurrency and API integration scenarios.

Core invariants include:

- A confirmed deterministic violation cannot receive a passing verdict.
- Later verification or consent cannot erase an earlier violation.
- Financial authorization must match the action and cannot be reused.
- Missing required evidence or analyzer failure cannot silently produce `PASS`.
- A call ID cannot be reused with conflicting input; at most one audit is committed per call ID and revision.
- Failed transactions cannot leave partially committed audit records.
- Running and in-flight work cannot exceed their configured limits.
- Accepted work drains during normal graceful shutdown.

See [Architecture](docs/ARCHITECTURE.md) for complexity, trust assumptions and design trade-offs.

## API Reference

| Method | Endpoint | Description |
| --- | --- | --- |
| GET | `/health` | Database and model readiness |
| POST | `/api/audit` | Audit a single conversation |
| POST | `/api/audit/batch` | Audit up to 100 conversations |
| GET | `/api/audits` | Paginated and filtered audit history |
| GET | `/api/audits/{audit_id}` | Retrieve stored audit findings |
| GET | `/api/dashboard/stats` | Audit statistics |
| GET | `/api/processing/stats` | Worker and queue statistics |
| GET | `/api/policies` | Active policy metadata |
| GET | `/api/demo/fixtures` | Synthetic demonstration data |
| GET | `/api/benchmarks` | Benchmark reports |

Use the `X-Audit-Token` header when authentication is configured. Instrumented event streams require a configured token. A `409 Conflict` indicates conflicting contents for an existing call ID, and `429 Too Many Requests` indicates overload; retry identical input respecting `Retry-After`. A `FAIL` audit verdict is a successful processing result, not an HTTP failure.

## Repository Structure

```text
VoiceGuard-AI/
├── src/                 # Validation, policy engines, ML, API and concurrency
├── config/              # Versioned policy and semantic configuration
├── data/                # Synthetic conversation fixtures
├── ml/                  # Training corpus and evaluation
├── frontend/            # TypeScript source and compiled static assets
├── tests/               # Automated test suite
├── benchmarks/          # Benchmark scripts and measured results
├── docs/                # Architecture, validation and engineering decisions
├── Dockerfile           # Container definition
├── Makefile             # Build and execution commands
├── requirements.txt     # Pinned runtime dependencies
├── requirements-dev.txt # Pinned development dependencies
├── SUBMISSION.md        # Engineering challenge report
└── README.md
```

## Limitations & Future Scope

VoiceGuard AI is an engineering prototype, not a production compliance certification. It assumes complete and trustworthy upstream structured events and uses synthetic, English-centric training data. It audits external actions rather than preventing them. Raw audio transcription, multilingual validation, signed event provenance, cross-call consent storage, production authentication and durable distributed processing are outside the current scope.

SQLite's single-writer constraint and the in-memory queue are key scaling limitations. A production deployment would require a durable message queue, PostgreSQL, reliable event provenance, tenant isolation, privacy controls and validation on representative real-world conversations. Package versions and the Python patch tag are pinned; immutable image-digest and wheel-hash locking remain future reproducibility improvements.

## Documentation

- [Technical submission](SUBMISSION.md)
- [System architecture](docs/ARCHITECTURE.md)
- [Validation and benchmark evidence](docs/VALIDATION.md)
- [Demonstration guide](docs/DEMO.md)
- [AI assistance and engineering defect audit](docs/ai_usage_log.md)

---

Developed by **Shubhdeep Singh** · B.Tech Computer Science and Engineering, VIT Bhopal University.
