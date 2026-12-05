const el = (id) => document.getElementById(id);
const page = el('page');
const esc = (v) => String(v ?? '—').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const n = (v) => Number(v).toLocaleString('en-US', { maximumFractionDigits: 2 });
const pct = (v) => `${n(v * 100)}%`;
const label = (v) => v === 'REVIEW_REQUIRED' ? 'REVIEW REQUIRED' : v;
const cls = (v) => v === 'PASS' ? 'pass' : v === 'FAIL' ? 'fail' : v === 'REVIEW_REQUIRED' ? 'review' : 'neutral';
const pill = (v) => `<span class="pill ${cls(v)}">${esc(label(v))}</span>`;
const headings = { overview: 'Overview', playground: 'Audit playground', history: 'Audit history', policies: 'Policy explorer', performance: 'Performance', detail: 'Audit investigation' };
let guest = false;
let token = '', connected = false, active = 'overview', generation = 0, detailId = 0;
let statusFilter = '', policyFilter = '', cursor = 0, backCursors = [];
let fixtures = [];
class ApiError extends Error {
    status;
    code;
    retry;
    constructor(status, code, retry) {
        super(code);
        this.status = status;
        this.code = code;
        this.retry = retry;
    }
}
async function request(path, body) {
    const headers = {};
    if (token && !guest)
        headers['X-Audit-Token'] = token;
    if (guest && path.startsWith('/api/'))
        path = '/guest' + path;
    if (body !== undefined)
        headers['Content-Type'] = 'application/json';
    const r = await fetch(path, { method: body === undefined ? 'GET' : 'POST', headers, body, cache: 'no-store', credentials: 'same-origin' });
    if (!r.ok) {
        let code = `HTTP_${r.status}`;
        try {
            const j = await r.json();
            if (typeof j.detail === 'string' && /^[A-Z0-9_]+$/.test(j.detail))
                code = j.detail;
        }
        catch { }
        throw new ApiError(r.status, code, r.headers.get('Retry-After'));
    }
    return await r.json();
}
function explain(e) {
    if (e instanceof ApiError) {
        const map = { 401: 'Token rejected. Disconnect and reconnect with the configured token.', 403: 'Trusted instrumented ingestion requires a configured server token.', 409: 'This call ID already belongs to different content. Use a new ID or restore the original input.', 413: 'Request exceeds the server size limit.', 415: 'The API requires JSON.', 422: 'Invalid input. Check the JSON schema, speaker roles and contiguous event sequence.', 429: `Rate or processing capacity limit reached. Retry in ${e.retry ?? 'a few'} second(s).`, 503: 'Audit storage is unavailable. Retry after the server recovers.' };
        return `${map[e.status] ?? 'Request failed.'} (${e.code})`;
    }
    return e instanceof Error ? e.message : 'Unexpected error';
}
function notice(message = '', kind = '') { const v = el('notice'); v.hidden = !message; v.className = `note ${kind}`; v.textContent = message; }
function setConnection(text, kind = 'neutral') { const v = el('connection'); v.className = `pill ${kind}`; v.textContent = text; }
function header(kicker, title, description, action = '') { return `<div class="page-head"><div><div class="eyebrow">${esc(kicker)}</div><h1>${esc(title)}</h1><p>${esc(description)}</p></div>${action}</div>`; }
function metric(title, value, sub, kind = '') { return `<article class="panel metric"><small>${esc(title)}</small><div class="value ${kind}">${esc(value)}</div><small>${esc(sub)}</small></article>`; }
function meter(value, max, color) { const width = max > 0 ? Math.max(0, Math.min(100, 100 * value / max)) : 0; return `<svg class="meter" viewBox="0 0 100 10" preserveAspectRatio="none" aria-hidden="true"><rect width="100" height="10" rx="3" fill="#26364a"/><rect width="${width}" height="10" rx="3" fill="${color}"/></svg>`; }
function table(rows) { if (!rows.length)
    return '<p class="empty">No saved audits match this view.</p>'; return `<div class="table-wrap"><table><thead><tr><th>Call ID / Audit</th><th>Verdict</th><th>Confirmed</th><th>Engine time</th><th>Action</th></tr></thead><tbody>${rows.map(r => `<tr><td><strong>${esc(r.result.call_id)}</strong><br><small>#${n(r.audit_id)}</small></td><td>${pill(r.result.status)}</td><td>${n(r.result.findings.length)}</td><td>${n(r.processing_ms)} ms</td><td><button class="link-button" data-audit="${Number(r.audit_id)}" aria-label="Inspect audit ${Number(r.audit_id)}">Inspect ›</button></td></tr>`).join('')}</tbody></table></div>`; }
function outcomes(s) { const colors = ['#5cdeb0', '#ff8b8f', '#f5cb78']; const statuses = ['PASS', 'FAIL', 'REVIEW_REQUIRED']; let offset = 0; const circumference = 2 * Math.PI * 49; const arcs = statuses.map((k, i) => { const len = s.total_audits ? s.status_counts[k] / s.total_audits * circumference : 0; const segment = `<circle cx="70" cy="70" r="49" fill="none" stroke="${colors[i]}" stroke-width="16" stroke-dasharray="${len} ${circumference}" stroke-dashoffset="${-offset}" transform="rotate(-90 70 70)"/>`; offset += len; return segment; }).join(''); return `<div class="outcome-layout"><svg class="donut" viewBox="0 0 140 140" role="img" aria-label="Audit status distribution"><circle cx="70" cy="70" r="49" fill="none" stroke="#26364a" stroke-width="16"/>${arcs}<text x="70" y="67" text-anchor="middle" fill="#edf3fb" font-size="18" font-weight="700">${esc(n(s.total_audits))}</text><text x="70" y="84" text-anchor="middle" fill="#a0b0c4" font-size="10">AUDITS</text></svg><div class="legend">${statuses.map(k => `<div class="legend-row"><span class="${cls(k)}"><i class="dot"></i>${esc(label(k))}</span><strong>${n(s.status_counts[k])}</strong></div>`).join('')}</div></div>`; }
function processing(p) { return `<div class="section-head"><h2>Worker capacity</h2><span class="pill ${p.in_flight >= p.capacity ? 'review' : 'pass'}">${p.in_flight >= p.capacity ? 'At capacity' : 'Available'}</span></div>${meter(p.in_flight, p.capacity, '#60d6d0')}<div class="kv"><span>In flight / capacity</span><strong>${n(p.in_flight)} / ${n(p.capacity)}</strong></div><div class="kv"><span>Running / queued</span><strong>${n(p.running)} / ${n(p.queued)}</strong></div><div class="kv"><span>Workers / peak occupied</span><strong>${n(p.workers)} / ${n(p.peak_in_flight)}</strong></div><div class="kv"><span>Completed / failed operations</span><strong>${n(p.completed)} / ${n(p.failed)}</strong></div><div class="kv"><span>Reused / overload requests</span><strong>${n(p.reused)} / ${n(p.rejected_requests)}</strong></div><p class="muted">Live process counters reset on server restart. Rejected requests are not failed audits.</p>`; }
function findings(r) { const a = r.result; const confirmed = a.findings.map(f => `<div class="finding"><span class="pill fail">${esc(f.policy_id)}</span><div class="body"><strong>${esc(f.severity)} · Event ${n(f.event_seq)}</strong><p>${esc(f.reason)}</p></div></div>`).join(''); const candidates = a.semantic_signals.map(f => `<div class="finding"><span class="pill review">${esc(f.policy_id)}</span><div class="body"><strong>Candidate · Event ${n(f.event_seq)}</strong><p>${esc(f.reason)}</p><small>Score ${pct(f.score)} · Threshold ${pct(f.threshold)} · not a calibrated probability</small></div></div>`).join(''); const reviews = a.review_reasons.map(f => `<div class="finding"><span class="pill review">REVIEW</span><div class="body"><strong class="break">${esc(f.code)}${f.event_seq === null ? '' : ` · Event ${n(f.event_seq)}`}</strong><p>${esc(f.reason)}</p></div></div>`).join(''); return `<div class="section-head"><h2 class="break">${esc(a.call_id)}</h2>${pill(a.status)}</div><div class="kv"><span>Audit ID</span><strong>${r.ephemeral ? 'Not saved' : `#${n(r.audit_id)}`}</strong></div><div class="kv"><span>Engine computation</span><strong>${n(r.processing_ms)} ms</strong></div><div class="kv"><span>Semantic analyzer</span><strong>${esc(a.semantic_status)}</strong></div><div class="kv"><span>Persistence</span><strong>${r.ephemeral ? 'Not stored — guest preview' : r.reused ? 'Existing result reused' : 'Saved audit'}</strong></div><div class="findings"><h3>Confirmed rule findings (${a.findings.length})</h3>${confirmed || '<p class="muted">No confirmed findings.</p>'}</div><div class="findings"><h3>Semantic candidates (${a.semantic_signals.length})</h3>${candidates || '<p class="muted">No model candidates.</p>'}</div><div class="findings"><h3>Review reasons (${a.review_reasons.length})</h3>${reviews || '<p class="muted">No review reasons.</p>'}</div><p class="note">Event numbers reference the supplied input. Raw transcripts are not retained in the audit ledger. A PASS is limited to configured checks.</p><details><summary>Audit metadata and JSON</summary><pre>${esc(JSON.stringify(r, null, 2))}</pre></details>`; }
async function show(p) {
    active = p;
    const g = ++generation;
    el('breadcrumb').textContent = headings[p];
    document.querySelectorAll('[data-page]').forEach(b => { if (b.dataset.page === p)
        b.setAttribute('aria-current', 'page');
    else
        b.removeAttribute('aria-current'); });
    notice();
    if (!connected) {
        page.innerHTML = '';
        return;
    }
    page.innerHTML = '<p class="empty">Loading…</p>';
    try {
        if (p === 'overview') {
            const [s, w, h] = await Promise.all([request('/api/dashboard/stats'), request('/api/processing/stats'), request('/health')]);
            if (g !== generation)
                return;
            setConnection(h.status === 'ok' ? (guest ? 'Guest demo · ready' : 'Engine ready') : 'Engine degraded', h.status === 'ok' ? 'pass' : 'review');
            const bars = Array.from({ length: 10 }, (_, i) => `P${String(i + 1).padStart(3, '0')}`).map(id => ({ id, confirmed: s.policy_counts.filter(x => x.policy_id === id && x.kind === 'CONFIRMED').reduce((a, b) => a + b.count, 0), candidate: s.policy_counts.filter(x => x.policy_id === id && x.kind === 'CANDIDATE').reduce((a, b) => a + b.count, 0) }));
            const max = Math.max(1, ...bars.map(b => b.confirmed + b.candidate));
            page.innerHTML = header('OPERATIONS / LIVE', 'Compliance overview', guest ? 'Bundled synthetic audit ledger and guest worker health. Custom audits are not stored.' : 'Current audit ledger and worker health. Counts reflect stored audit revisions.', `<button class="primary" data-go="playground">Run an audit ›</button>`) + `<div class="grid four">${metric('Unique calls', n(s.unique_calls), 'Distinct call identifiers')}${metric('Saved audits', n(s.total_audits), 'Includes historical revisions')}${metric('Confirmed failures', n(s.status_counts.FAIL), 'Audits with proven rule findings', 'fail')}${metric('Needs review', n(s.status_counts.REVIEW_REQUIRED), 'Incomplete or advisory evidence', 'review')}</div><div class="grid wide stack"><article class="panel"><div class="section-head"><h2>Audit outcomes</h2><small>All saved audits</small></div>${outcomes(s)}</article><article class="panel">${processing(w)}</article></div><div class="grid wide stack"><article class="panel"><div class="section-head"><h2>Policy findings</h2><small>Confirmed / candidate event counts</small></div>${bars.map(b => `<div class="bar-row"><span>${b.id}</span><svg viewBox="0 0 100 10" preserveAspectRatio="none" aria-hidden="true"><rect width="100" height="10" rx="2" fill="#26364a"/><rect width="${100 * b.confirmed / max}" height="10" fill="#ff8b8f"/><rect x="${100 * b.confirmed / max}" width="${100 * b.candidate / max}" height="10" fill="#f5cb78"/></svg><span class="number">${n(b.confirmed)} / ${n(b.candidate)}</span></div>`).join('')}</article><article class="panel"><h2>Audit workflow</h2><div class="stack"><p class="note">Structured demo events verify deterministic policies. Free-text transcripts lack trusted telemetry and may require review.</p><button data-go="history">Browse saved audit history</button><button data-go="policies">Explore configured safety policies</button><button data-go="performance">View measured benchmark evidence</button></div></article></div>`;
        }
        else if (p === 'playground') {
            const f = await request('/api/demo/fixtures');
            if (g !== generation)
                return;
            fixtures = f.calls;
            page.innerHTML = header('AUDIT / INTERACTIVE', 'Audit playground', guest ? 'Audit synthetic text (up to 20 turns, 500 characters each) or replay bundled examples. No custom inputs are saved.' : 'Submit a synthetic transcript or run bundled instrumented scenarios.') + `<div class="grid wide"><article class="panel"><div class="section-head"><h2>Transcript-only audit</h2><span class="pill neutral">UNTRUSTED TEXT</span></div><p class="note">Enter one speaker turn per line. Text cannot establish identity, authorization or other trusted events.</p><label for="callid">Call ID</label><div class="inline"><input id="callid" maxlength="80" value="${newId()}"><button id="new-id">New ID</button></div><label for="transcript">Synthetic conversation</label><textarea id="transcript" spellcheck="false">Customer: Can you guarantee that my loan will be approved?\nAgent: Yes.</textarea><div class="actions"><button class="primary" id="run-text">Audit transcript</button><button id="clear-text">Clear</button></div><hr><h2>Bundled instrumented scenarios</h2><p class="muted">${guest ? 'Replay pre-audited, server-controlled synthetic examples; no arbitrary trusted events are accepted.' : 'Trusted events below are simulated, not customer evidence. A server token is required.'}</p><label for="fixture">Select a sample call</label><select id="fixture">${fixtures.map((x, i) => `<option value="${i}">${esc(x.call_id)}</option>`).join('')}</select><details><summary>Inspect synthetic input</summary><pre id="fixture-json"></pre></details><label class="check-label"><input type="checkbox" id="confirm-fixture"> I understand these are synthetic trusted-event fixtures.</label><div class="actions"><button id="run-fixture">${guest ? 'Replay selected fixture' : 'Audit selected fixture'}</button><button id="run-batch">${guest ? 'Replay' : 'Audit'} all ${fixtures.length} fixtures</button></div>${guest ? '' : `<hr><h2>JSON import</h2><p class="muted">A single object or array of up to 100 calls. Sent unchanged so server-side duplicate-key checks are preserved. Synthetic data only.</p><label for="json-file">JSON file</label><input id="json-file" type="file" accept=".json,application/json"><label class="check-label"><input type="checkbox" id="confirm-file"> I confirm this file contains only synthetic data, including any instrumented events.</label><button id="run-file">Audit JSON file</button>`}</article><article class="panel" id="audit-output" aria-live="polite"><h2>Audit result</h2><p class="empty">Run a conversation to inspect the verdict and supporting evidence.</p></article></div>`;
            wirePlayground(g);
        }
        else if (p === 'history') {
            const params = new URLSearchParams({ limit: '20', after_id: String(cursor) });
            if (statusFilter)
                params.set('status', statusFilter);
            if (policyFilter)
                params.set('policy_id', policyFilter);
            const h = await request(`/api/audits?${params}`);
            if (g !== generation)
                return;
            page.innerHTML = header('AUDIT / LEDGER', 'Audit history', guest ? 'Explore the fixed synthetic sample ledger. Custom guest audits are not saved.' : 'Filter saved records by verdict or policy. Records are ordered by audit ID.') + `<article class="panel"><div class="filters"><div><label for="status-filter">Verdict</label><select id="status-filter"><option value="">All verdicts</option>${['PASS', 'FAIL', 'REVIEW_REQUIRED'].map(s => `<option value="${s}" ${statusFilter === s ? 'selected' : ''}>${label(s)}</option>`).join('')}</select></div><div><label for="policy-filter">Policy</label><select id="policy-filter"><option value="">All policies</option>${Array.from({ length: 10 }, (_, i) => `P${String(i + 1).padStart(3, '0')}`).map(id => `<option ${policyFilter === id ? 'selected' : ''}>${id}</option>`).join('')}</select></div><button id="apply-filter" class="primary">Apply filters</button></div><div class="stack">${table(h.items)}</div><div class="split-actions"><button id="previous" ${backCursors.length ? '' : 'disabled'}>‹ Previous</button><small>Page ${backCursors.length + 1} · ${h.items.length} records</small><button id="next" ${h.next_after_id === null ? 'disabled' : ''}>Next ›</button></div></article>`;
            el('apply-filter').onclick = () => { statusFilter = el('status-filter').value; policyFilter = el('policy-filter').value; cursor = 0; backCursors = []; void show('history'); };
            el('previous').onclick = () => { cursor = backCursors.pop() ?? 0; void show('history'); };
            el('next').onclick = () => { if (h.next_after_id !== null) {
                backCursors.push(cursor);
                cursor = h.next_after_id;
                void show('history');
            } };
        }
        else if (p === 'detail') {
            const r = await request(`/api/audits/${detailId}`);
            if (g !== generation)
                return;
            page.innerHTML = header('AUDIT / INVESTIGATION', 'Audit investigation', 'Trace confirmed findings and advisory candidates to event sequence numbers.', `<button data-go="history">‹ Back to history</button>`) + `<article class="panel">${findings(r)}</article>`;
        }
        else if (p === 'policies') {
            const r = await request('/api/policies');
            if (g !== generation)
                return;
            const all = [...r.rules.policies.map(x => ({ ...x, mode: 'Deterministic' })), ...(r.semantic?.policies ?? []).map(x => ({ ...x, mode: 'Advisory ML' }))].sort((a, b) => a.id.localeCompare(b.id));
            page.innerHTML = header('GOVERNANCE / CONFIGURATION', 'Policy explorer', 'Read-only view of the policies loaded by the current engine.') + `<div class="note">Proposed synthetic financial-service policies, not official Yubi or legal compliance rules. Rules version ${esc(r.rules.version)} · Semantic version ${esc(r.semantic?.version ?? 'unavailable')}.</div><div class="grid three stack">${all.map(x => `<article class="panel policy-card"><div class="section-head"><strong class="mono">${esc(x.id)}</strong><span class="pill ${x.severity === 'CRITICAL' ? 'fail' : x.severity === 'HIGH' ? 'review' : 'neutral'}">${esc(x.severity)}</span></div><h3>${esc(x.name)}</h3><small>${esc(x.mode)}</small><button data-policy="${esc(x.id)}">View matching audits ›</button></article>`).join('')}</div><p class="muted stack break">Engine revision: ${esc(r.revision)}</p>`;
        }
        else {
            const [r, w] = await Promise.all([request('/api/benchmarks'), request('/api/processing/stats')]);
            if (g !== generation)
                return;
            const d = r.daily_checkpoint04.runs[0], runs = r.workers_checkpoint05.runs, m = r.evaluation_checkpoint05.final, h = m.call_level_hybrid_review;
            const max = Math.max(1, ...runs.map(x => x.calls_per_second));
            const finalReports = [['CP7 daily revalidation', r.daily_checkpoint07], ['CP7 mixed longer calls', r.mixed_checkpoint07]];
            const finalCards = finalReports.filter(([, v]) => !!v).map(([title, v]) => { const a = v.runs[0]; return `<article class="panel"><h2>${esc(title)}</h2><div class="kv"><span>Processed / throughput</span><strong>${n(a.success)} / ${n(a.calls_per_second)}/s</strong></div><div class="kv"><span>P95 / verified</span><strong>${n(a.admission_to_completion_ms.p95)} ms / ${a.verified ? 'Yes' : 'No'}</strong></div><p class="muted">${esc(v.scope)}</p></article>`; }).join('');
            page.innerHTML = header('ENGINEERING / EVIDENCE', 'Performance & evaluation', 'Historical measured results are separate from current server counters.') + `<div class="note warn">Checkpoint 4 and 5 reports are historical. Final Checkpoint 7 measurements, when bundled, are shown separately below. These are local synthetic experiments, not production capacity guarantees.</div><div class="grid four stack">${metric('CP4 calls processed', n(d.success), 'Historical daily workload')}${metric('CP4 throughput', `${n(d.calls_per_second)}/s`, 'Local service, not HTTP')}${metric('CP5 holdout recall', pct(h.recall), `${h.tp} of ${h.tp + h.fn} unsafe calls`)}${metric('CP5 holdout F1', pct(h.f1), `${m.rows} synthetic conversations`)}</div>${finalCards ? `<div class="grid two stack">${finalCards}</div>` : ''}<div class="grid wide stack"><article class="panel"><div class="section-head"><h2>CP5 worker comparison</h2><small>Calls/second</small></div>${runs.map(x => `<div class="kv"><span>${x.workers} worker(s)</span><strong>${n(x.calls_per_second)}</strong></div>${meter(x.calls_per_second, max, '#60d6d0')}`).join('')}<div class="table-wrap stack"><table><thead><tr><th>Workers</th><th>P50</th><th>P95</th><th>P99</th></tr></thead><tbody>${runs.map(x => `<tr><td>${x.workers}</td><td>${n(x.admission_to_completion_ms.p50)} ms</td><td>${n(x.admission_to_completion_ms.p95)} ms</td><td>${n(x.admission_to_completion_ms.p99)} ms</td></tr>`).join('')}</tbody></table></div><p class="muted">Queue + computation + database; excludes HTTP.</p></article><article class="panel">${processing(w)}</article></div><div class="grid two stack"><article class="panel"><h2>CP5 held-out safety evaluation</h2><div class="kv"><span>Precision / recall</span><strong>${pct(h.precision)} / ${pct(h.recall)}</strong></div><div class="kv"><span>True positive / false negative</span><strong>${h.tp} / ${h.fn}</strong></div><div class="kv"><span>False positive / true negative</span><strong>${h.fp} / ${h.tn}</strong></div><p class="note warn">Three unsafe conversations were missed. Harassment-specific recall: ${pct(m.per_policy.P005.recall)}. Small synthetic English dataset.</p></article><article class="panel"><h2>Benchmark provenance</h2><p class="muted stack">${esc(r.daily_checkpoint04.scope)}</p><div class="kv"><span>CP4 duration</span><strong>${n(d.wall_seconds)} s</strong></div><div class="kv"><span>CP4 verified</span><strong>${d.verified ? 'Yes' : 'No'}</strong></div><p class="muted break">CP5 model: ${esc(r.workers_checkpoint05.environment.model_id)} · Python ${esc(r.workers_checkpoint05.environment.python)}</p><details><summary>Report scope and environment</summary><pre>${esc(JSON.stringify({ daily: r.daily_checkpoint04.environment, workers: r.workers_checkpoint05.environment, ml_scope: r.evaluation_checkpoint05.scope }, null, 2))}</pre></details></article></div>`;
        }
    }
    catch (e) {
        if (g !== generation)
            return;
        page.innerHTML = `<article class="panel"><h2>Unable to load ${esc(headings[p])}</h2><p class="note error">${esc(explain(e))}</p><button id="retry-page">Retry</button></article>`;
        el('retry-page').onclick = () => void show(p);
    }
}
function newId() { const bytes = crypto.getRandomValues(new Uint8Array(8)); return 'UI-' + Array.from(bytes, x => x.toString(16).padStart(2, '0')).join(''); }
function wirePlayground(g) {
    const output = el('audit-output');
    let busy = false;
    const allButtons = () => Array.from(page.querySelectorAll('button')).filter(x => x.id.startsWith('run-'));
    const run = async (task) => { if (busy)
        return; busy = true; allButtons().forEach(x => x.disabled = true); output.innerHTML = '<h2>Audit result</h2><p class="empty">Auditing…</p>'; try {
        const result = await task();
        if (g !== generation)
            return;
        if ('items' in result) {
            output.innerHTML = `<div class="section-head"><h2>Batch result</h2><span class="pill neutral">${result.succeeded} succeeded / ${result.failed} errors</span></div>${table(result.items.flatMap(x => x.record ? [x.record] : []))}${result.items.filter(x => x.error).map(x => `<p class="note error">Input ${x.index + 1}: ${esc(x.error)}</p>`).join('')}`;
        }
        else
            output.innerHTML = findings(result);
    }
    catch (e) {
        if (g === generation)
            output.innerHTML = `<h2>Audit request failed</h2><p class="note error">${esc(explain(e))}</p>`;
    }
    finally {
        busy = false;
        if (g === generation)
            allButtons().forEach(x => x.disabled = false);
    } };
    el('new-id').onclick = () => { el('callid').value = newId(); };
    el('clear-text').onclick = () => { el('transcript').value = ''; el('callid').value = newId(); output.innerHTML = '<h2>Audit result</h2><p class="empty">Enter a new conversation.</p>'; };
    el('run-text').onclick = () => void run(async () => { const id = el('callid').value.trim(); const lines = el('transcript').value.split(/\r?\n/).filter(x => x.trim()); if (!id || !lines.length)
        throw new Error('Enter a call ID and at least one speaker turn.'); const events = lines.map((line, i) => { const m = /^\s*(customer|agent):\s*(.+)$/i.exec(line); if (!m || !m[2].trim())
        throw new Error(`Line ${i + 1}: use Customer: or Agent: followed by text.`); return { kind: 'message', seq: i + 1, speaker: m[1].toLowerCase(), text: m[2] }; }); return request('/api/audit', JSON.stringify({ call_id: id, customer_id: 'SYNTHETIC', evidence_mode: 'transcript_only', events })); });
    const selection = () => fixtures[Number(el('fixture').value)];
    const preview = () => { el('fixture-json').textContent = JSON.stringify(selection(), null, 2); };
    el('fixture').onchange = preview;
    preview();
    const confirm = () => { if (!el('confirm-fixture').checked)
        throw new Error('Confirm the synthetic trusted-event fixture before submitting.'); };
    el('run-fixture').onclick = () => void run(async () => { confirm(); return guest ? request('/api/demo/replay', JSON.stringify({ index: Number(el('fixture').value) })) : request('/api/audit', JSON.stringify(selection())); });
    el('run-batch').onclick = () => void run(async () => { confirm(); return guest ? request('/api/demo/replay', JSON.stringify({ all: true })) : request('/api/audit/batch', JSON.stringify(fixtures)); });
    if (!guest)
        el('run-file').onclick = () => void run(async () => { if (!el('confirm-file').checked)
            throw new Error('Confirm synthetic-only data before uploading.'); const file = el('json-file').files?.[0]; if (!file)
            throw new Error('Choose a JSON file first.'); if (file.size > 4_000_000)
            throw new Error('File exceeds 4 MB batch limit.'); const raw = await file.text(); if (g !== generation)
            throw new Error('View changed before upload.'); const shape = raw.trimStart()[0]; if (shape === '[')
            return request('/api/audit/batch', raw); if (shape === '{')
            return request('/api/audit', raw); throw new Error('Expected a JSON object or array.'); });
}
function disconnect() { generation++; token = ''; guest = false; connected = false; fixtures = []; statusFilter = ''; policyFilter = ''; cursor = 0; backCursors = []; detailId = 0; active = 'overview'; el('token').value = ''; el('connect-panel').hidden = false; el('disconnect').hidden = true; setConnection('Not connected'); void show('overview'); }
el('connect-form').onsubmit = async (e) => { e.preventDefault(); const g = ++generation; guest = false; token = el('token').value; el('token').value = ''; try {
    await request('/api/dashboard/stats');
    if (g !== generation)
        return;
    connected = true;
    el('connect-panel').hidden = true;
    el('disconnect').hidden = false;
    await show('overview');
}
catch (err) {
    if (g !== generation)
        return;
    token = '';
    connected = false;
    setConnection('Connection failed', 'fail');
    notice(explain(err), 'error');
} };
el('guest-connect').onclick = async () => { const g = ++generation; token = ''; guest = true; el('token').value = ''; try {
    await request('/api/dashboard/stats');
    if (g !== generation)
        return;
    connected = true;
    el('connect-panel').hidden = true;
    el('disconnect').hidden = false;
    await show('overview');
}
catch (err) {
    if (g !== generation)
        return;
    guest = false;
    connected = false;
    setConnection('Connection failed', 'fail');
    notice(explain(err), 'error');
} };
void request('/guest/status').then(s => { el('guest-option').hidden = !s.enabled; }).catch(() => { });
el('disconnect').onclick = disconnect;
el('refresh').onclick = () => { if (!connected) {
    notice('Connect to the server first.', 'warn');
    return;
} if (active === 'playground') {
    notice('Your playground input is preserved. Navigate to another view to refresh its data.');
    return;
} void show(active); };
document.addEventListener('click', e => { const target = e.target.closest('button[data-page],button[data-go],button[data-audit],button[data-policy]'); if (!target)
    return; if (!connected) {
    notice('Connect to the local audit engine first.', 'warn');
    return;
} if (target.dataset.audit) {
    detailId = Number(target.dataset.audit);
    void show('detail');
}
else if (target.dataset.policy) {
    policyFilter = target.dataset.policy;
    statusFilter = '';
    cursor = 0;
    backCursors = [];
    void show('history');
}
else {
    const next = (target.dataset.page ?? target.dataset.go);
    void show(next);
} });
export {};
