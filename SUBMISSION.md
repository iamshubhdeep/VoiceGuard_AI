# Problem 4 — AI Voice Agent Safety & Invariant Verification

**Candidate Name:** Shubhdeep Singh  
**Institution & Roll Identifier:** VIT Bhopal University | 23BCE11460  
**GitHub Repository Link:** [REPLACE_WITH_REVIEWER_ACCESSIBLE_URL]  
**Target Commit Hash:** [PENDING_CODE_FREEZE_SHA; confirm convention with coordinator]

## 1. Problem Definition

VoiceGuard AI audits autonomous financial-service voice agents at a target of 100,000 calls/day. We assume ordered transcripts and trusted upstream action observations; neither raw audio nor official Yubi policies/datasets were supplied. The prototype detects confirmed policy breaches and routes uncertain evidence to review. It cannot certify compliance from free text alone.

## 2. Solution Approach with usecase

1. Ingest a structured call or transcript-only conversation.
2. Validate schema, ordering and trust boundary; reject malformed data.
3. Evaluate seven deterministic policies and three advisory semantic policies.
4. Return FAIL for confirmed breaches, REVIEW_REQUIRED for incomplete or suspected evidence, otherwise PASS.
5. Persist versioned findings and expose history. A repeated identical call reuses its audit; conflicting content is rejected.

Example: an account disclosure before trusted identity verification fails P001, even if verification succeeds later. An agent's short affirmative response to an unauthorized loan promise triggers review, not a confirmed violation.

## 3. User Interface Design

A local, same-origin TypeScript/CSS/SVG dashboard provides overview statistics, transcript and fixture playground, audit history, event-indexed findings, policy explorer and separately labeled benchmark evidence. Compiled assets avoid runtime Node or CDN dependencies. Raw transcripts are not persisted.

## 4. System Architecture & Technical Approach

Python/FastAPI and Pydantic enforce input contracts. A chronological state machine uses hash maps/sets for verification, one-use authorization, escalation, scoped consent and authoritative financial quotes. Monetary values use integer minor units and rates use basis points. A rule scan is approximately linear in events and observations.

Sparse word/character TF-IDF feeds three binary logistic regressions; each estimates sigmoid(w·x+b). Validation-only F2 selects thresholds, with a fixed review margin. Predictions are advisory, not calibrated probabilities. Lightweight preceding-turn context detects assent. Two bounded worker threads share the fitted local model. SQLite WAL, indexed queries, input SHA-256 and revision fingerprints support durable, transactional audit storage.

## 5. Invariants, Concurrency & Edge Conditions

Confirmed findings cannot be downgraded by ML; later events cannot erase earlier breaches; authorization is scoped and single-use; missing required evidence cannot silently pass. A unique (call_id, revision) constraint and transactional recheck prevent duplicate commits. Read snapshots prevent conflicting cached results. Batch admission is atomic with HTTP 429 backpressure; individual commits are atomic. Worker and in-flight counters never exceed configured bounds. Tests cover duplicate JSON keys, replay, wrong customer, malformed chronology, analyzer failure, conflicts, rollback, overload and cancellation. These tested invariants do not prove universal detection coverage.

## 6. Empirical Benchmarks & Performance Metrics

186 Python tests pass. Linux/Python 3.13.5, sklearn 1.8.0, SQLite 3.46.1, AMD EPYC environment (five visible logical CPUs, four-CPU quota); seed 42, two workers, batch 100, fresh database. Final legacy workload: 100,000 short synthetic calls in 238.349 s (419.553/s), P95 admission-to-completion 224.126 ms. Mixed longer workload: 1,000 calls averaging 26.6 events, 180.788/s, P95 520.685 ms. Both had zero processing failures, zero tested safety mismatches and intact ledgers. Timings exclude HTTP, model startup and final integrity checks. Candidate-reported CP4 Windows benchmark: 40.599/s. Final 30-call synthetic holdout: 88.24% precision, 83.33% recall, 85.71% F1; three unsafe calls missed. No production SLA or external accuracy claim.

## 7. Trade-Off Analysis & Scalability Limits

Threads share one model; SQLite simplifies deployment but serializes writes. Queue waiting and commit I/O dominate latency; 10× traffic or longer transcripts may expose CPU, ingress and aggregate-query bottlenecks. At one million calls/day average demand is 11.57/s, excluding bursts. Proposed scaling: durable queue, idempotent consumers, PostgreSQL partitions/aggregates, batching and measured process-level parallelism. The current queue is volatile; signed telemetry, tenant isolation and production authentication remain future work. Local sample evaluation passed; Docker build/time remains to be verified before submission.

## 8. AI Assistance Audit Log

ChatGPT (GPT-6.2) assisted development, fixtures, testing and documentation. Initial AI-generated JSON parsing accepted duplicate keys, allowing later observations to overwrite earlier ones; reproduced and fixed using duplicate-key rejection with regression tests. A second generated database lookup used independent reads, allowing a conflicting commit between identity and audit queries. A deterministic interleaving test exposed this; a single read transaction plus write-time identity recheck fixed it. See `docs/ai_usage_log.md`. No external LLM runs during auditing.
