# Checkpoint 1 — deterministic audit core

Implemented: repository scaffold, strict ordered event schemas, four mandatory proposed policies, per-call state machine, scope-bound single-use grants, deterministic findings and verdicts, evidence locations, limited review hints, synthetic JSONL generator, streaming CLI, tests and pinned runtime/dev dependencies.

Validation: Python 3.13.5 on Linux using installed dependencies. Run `python -m pytest -q` and `python -m src.cli --input data/sample_calls.jsonl` to reproduce. The test suite includes 1,300 seeded randomized fixture evaluations plus repeatability checks; this is not an exhaustive proof, independent semantic evaluation, or measured production load benchmark. No Docker executable was present in the development environment. Hypothesis was unavailable, so the checkpoint uses pytest and seeded regression tests instead.

Known limits: only four policy predicates; trusted instrumentation assumed, not authenticated; transcript-only inputs always need review; no verified semantic detection; no persistent deduplication or concurrency; no performance claim; no fresh dependency installation or Windows testing. Version metadata is configurable, not arbitrary policy execution. This intentionally does not claim completion of Yubi PS 4.

## Next checkpoint (2)

Add transcript-based semantic detection for threats, unauthorized promises and agent response to prompt injection. Design a held-out dataset with manually reviewed adversarial examples and split by template family. Implement a local baseline, compare results, and preserve deterministic failure precedence. Ensure incomplete evidence does not accidentally become PASS. Only then move to API and durable persistence.
........................................................                 [100%]
56 passed in 0.15s
