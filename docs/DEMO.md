# Five-minute technical defense demo

1. Show README and run `python -m src.release_demo` (or the verified Docker command). Explain PASS/FAIL/REVIEW and replay counters.
2. Open UI overview; audit all 24 fixtures in a fresh demo DB. Show confirmed and review categories, then repeat to show unchanged ledger counts.
3. Inspect CP5-escalation-missing (P008) and CP5-quote-mismatch (P010). Explain event order, trusted telemetry, integer minor units, and why a transcript cannot certify identity.
4. Audit default contextual promise in the playground. Show P006 advisory review; repeat same ID then modify input to demonstrate conflict. Do not mistake deliberate HTTP 409 for a policy FAIL.
5. Show performance and test reports. Explain the 100k synthetic legacy workload, longer mixed workload, Windows CP4 measurements, ML holdout and three misses. Explain SQLite single writer, bounded queue and future durable queue.
6. Show `tests/test_cli.py::test_duplicate_json_keys_cannot_override_observations` and the read snapshot regression from `tests/test_repository.py`; explain original bugs and fixes. Be ready to change a test input or threshold live; rerun tests.
