# Public portfolio demo

Guest mode is opt-in. It requires a private administrator token and does not change the core safety engine, ML model, or benchmark results.

## Render deployment

Apply the patch files at their existing relative paths (do not replace the entire `src`, `frontend`, or `tests` directory). Keep your existing README and submission documentation. If the Yubi submission is frozen, create a separate deployment branch and configure Render to use it.

Set `VOICEGUARD_GUEST_ENABLED=1` in the Render service's Environment settings. Keep the existing private `VOICEGUARD_API_TOKEN` (minimum 16 characters); do not publish it. Save changes and deploy the branch containing this patch. The native Python build/start commands remain unchanged. Use a single Uvicorn process.

Open `/guest/status` and check `{"enabled":true}`. Open the root URL in a private browser window; the "Explore Live Demo" button should be visible and require no token. Select it, explore the dashboard, audit the default text, replay synthetic fixtures, inspect audit history, policies and benchmarks. Disconnect and verify administrator login still works. `/api/dashboard/stats` must reject unauthenticated access with HTTP 401.

## Local verification (PowerShell)

```powershell
.\.venv\Scripts\python.exe -m pytest -q
$env:VOICEGUARD_API_TOKEN = "local-demo-token-123456789"
$env:VOICEGUARD_GUEST_ENABLED = "1"
$env:VOICEGUARD_DB = "runtime/public_demo_test.sqlite3"
.\.venv\Scripts\python.exe -m uvicorn src.main:app --host 127.0.0.1 --port 8000
```

Tested: 195 Python tests; TypeScript compilation; both guest and administrator compiled-JavaScript integration against live Uvicorn using a minimal DOM test double. Actual browser rendering and Render redeployment are not yet verified. No extra dependencies are needed at runtime.

## Security and scope

- The administrator API remains under `/api/`; guest endpoints are explicitly defined under `/guest/api/` and never read or write the administrator ledger.
- The 24 bundled synthetic fixtures are audited once on startup into a separate temporary SQLite database. Guest history, statistics and fixture replay read only this fixed ledger. Replaying a fixture returns its precomputed result, not a new audit.
- Custom guest text is processed by the actual hybrid auditor and returned directly, not persisted. No arbitrary instrumented events, JSON imports or custom batch requests are allowed.
- A guest-only dispatcher permits one worker and at most four admitted custom audits. Custom calls are limited to 20 turns, 500 characters per turn and a 16 KiB HTTP body. Fixture replay accepts only an index or an all-fixtures selector, with a 256-byte body limit.
- Process-wide sliding windows allow 180 guest API requests and 30 guest audit/replay requests per minute, returning HTTP 429 and Retry-After. These limits are shared across visitors and reset on restart. They are not distributed or per-user denial-of-service protection; public demo traffic can still contend for CPU.
- Use synthetic data only. This is not a production authentication, data protection, or compliance system. Disable guest mode by setting `VOICEGUARD_GUEST_ENABLED=0` and redeploying.
