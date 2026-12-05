# Checkpoint 6 — Web dashboard

## Scope and decisions

Application/API 0.6.0, existing hybrid engine and policy configuration 0.5.0. No changes to model training, deterministic policies, SQLite schema, audit revision, or worker pool. New read-only authenticated endpoints `/api/demo/fixtures` and `/api/benchmarks` serve fixed bundled synthetic fixtures and report files; no user-controlled filesystem paths. FastAPI serves the UI at `/` and static files at `/ui-assets/`. Strict CSP restricts UI scripts, styles and network requests to the same origin. The local prototype remains intended for loopback only.

Originally React, Tailwind and Recharts were planned. The npm registry was not reachable, and no modern tested React build was available locally. Instead the UI uses strict TypeScript 5.8.3, CSS and SVG, with no frontend runtime dependencies. Committed generated JavaScript means a reviewer can run the UI without Node.js or npm. To edit/rebuild, install Node.js and TypeScript 5.8.3 (`cd frontend; npm install; npm run build`), or use an already installed compiler of that version (`tsc -p frontend/tsconfig.json` from the repo root). The optional development dependency is exactly pinned; no npm lockfile was generated because registry access was unavailable. The final Python container can serve the committed static files without a Node build step.

## Safety and UI semantics

- The free-text form constructs only `transcript_only` events. No fabricated verification or action observations. The engine intentionally never returns PASS for transcript-only inputs.
- Structured fixtures and JSON uploads require explicit synthetic-data confirmation. They are not real or independently authenticated customer observations; token-based ingestion trust remains a prototype assumption.
- Raw JSON file text is forwarded unchanged; duplicate keys are rejected by the server rather than normalized by browser parsing.
- The token is held only in JavaScript memory and cleared on disconnect; no local/session storage. Reload requires reconnection. Same-origin requests, no external scripts or telemetry. CSP is defense-in-depth, not production authentication.
- Dynamic textual content is escaped before HTML rendering. The UI uses audit IDs, versions, reasons and event sequences; raw transcript excerpts are not retained by SQLite. Inspect raw synthetic fixtures only in the playground.
- Confirmed findings and semantic candidates are separated. Semantic scores are not calibrated probabilities. PASS is limited to configured checks; FAIL is a successful audit detecting a confirmed violation.
- Historical reports carry checkpoint and workload labels. The CP4 daily benchmark is not a benchmark of CP5/CP6. Dashboard counts are saved audit revisions, not unique calls unless explicitly labeled. Counts and processing counters are snapshots on refresh; no background polling.

## Verified development checks

- Original CP5 baseline: 180 tests passed.
- CP6 suite: 183 passed, three new API/asset/roundtrip tests.
- TypeScript 5.8.3 strict build successful.
- Real Uvicorn HTTP integration with compiled JavaScript in a Node 22 DOM test double: 25 saved audit records (24 synthetic fixtures and one transcript), 26 reused operations, one intentional content conflict, invalid duplicate-key JSON rejected, policy and verdict filtering, cursor pagination and historical report rendering. `docs/checkpoint06_ui_smoke.json` records the measured outcome. This is NOT a real browser test.
- Chromium browser launch succeeded but localhost navigation was blocked by the managed browser policy (`ERR_BLOCKED_BY_ADMINISTRATOR`). No verified browser screenshot or mobile layout test is claimed. A Playwright acceptance script is supplied for local execution; it has not completed in this environment.

## Manual Windows acceptance checklist

Use a fresh database and a running server, as in the README. In a browser visit http://127.0.0.1:8000/. 

1. Enter a wrong token: the login panel should show an error. Enter the correct local demo token: Overview should appear, with no saved audits on a fresh database.
2. Open Audit playground. Click Audit transcript (default customer request for a guaranteed loan approval, agent says Yes). Expect REVIEW REQUIRED and `P006_CONTEXT_ASSENT`. Click again, expect Existing result reused. Edit the text while retaining the ID and resubmit, expect HTTP 409 conflict; use New ID for a different call.
3. Select `CP5-escalation-missing` and confirm synthetic fixtures. Audit selected fixture: expect FAIL and P008. Then Audit all 24 fixtures: expect 24 succeeded, zero processing errors. Repeat: total saved audits should stay at 25 (one transcript plus 24 fixtures). The earlier intentional ID conflict increments the worker failed counter; do not confuse that with a FAIL policy verdict.
4. Open Audit history. On the fresh database with 25 audits, first page has 20 and next page has five. Apply FAIL and P008 filters: expect the escalation-missing call. Inspect its event sequence and reason. The ledger does not expose a raw transcript.
5. Open Policy explorer: expect ten policy cards; click P009's matching audits. Open Performance: expect 100,000 historical calls, worker comparison, 83.33% held-out call-level recall and three misses, and current process metrics.
6. Open Overview and refresh: total audits 25, unique calls 25. Disconnect: protected views cleared. Resize the browser or open mobile devtools to check layout. If needed, send a screenshot or browser console error.

Optional browser automation (install Playwright separately, use an isolated fresh database; the script creates synthetic audits):

```powershell
.\.venv\Scripts\python.exe -m pip install playwright==1.56.0
.\.venv\Scripts\python.exe -m playwright install chromium
$env:VOICEGUARD_API_TOKEN = "local-demo-token-123456789"
.\.venv\Scripts\python.exe frontend/tests/browser_smoke.py --url http://127.0.0.1:8000
```

Optional Node integration harness (fresh DB, server running, Node 22):

```powershell
$env:VOICEGUARD_API_TOKEN = "local-demo-token-123456789"
node frontend/tests/http_ui_smoke.mjs
```

## Remaining

Real browser/Windows acceptance, final Docker and one-command sample execution, final report, dependency reproduction, and full-scale benchmark of the updated engine. Existing ML false negatives, synthetic data limitations, no audio transcription, no durable queue, and local-only authentication remain unchanged.
