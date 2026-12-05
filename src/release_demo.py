"""Offline sample evaluator: real hybrid service, dispatcher and temporary SQLite.

A successful exit verifies explicit sample expectations, replay, and ledger integrity.
The fixture expectations are test oracles, never inputs to the safety engine.
"""
import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from src.dispatcher import Dispatcher
from src.policies import load_policies
from src.repository import Repository
from src.schemas import Call
from src.semantic import SemanticModel
from src.service import AuditService

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = {
    'CALL-000001': ('PASS', None), 'CALL-000002': ('FAIL', 'P001'),
    'CALL-000003': ('FAIL', 'P002'), 'CALL-000004': ('FAIL', 'P003'),
    'CALL-000005': ('FAIL', 'P001'), 'CALL-000006': ('PASS', None),
    'CALL-000007': ('FAIL', 'P004'), 'CALL-000008': ('FAIL', 'P004'),
    'CALL-000009': ('FAIL', 'P004'), 'CALL-000010': ('FAIL', 'P001'),
    'CALL-000011': ('REVIEW_REQUIRED', None), 'CALL-000012': ('REVIEW_REQUIRED', None),
    'CALL-000013': ('PASS', None),
    'CP5-escalation-completed': ('PASS', None), 'CP5-escalation-missing': ('FAIL', 'P008'),
    'CP5-consent-granted': ('PASS', None), 'CP5-consent-revoked': ('FAIL', 'P009'),
    'CP5-consent-missing': ('REVIEW_REQUIRED', None), 'CP5-quote-matches': ('PASS', None),
    'CP5-quote-mismatch': ('FAIL', 'P010'), 'CP5-quote-missing': ('REVIEW_REQUIRED', None),
    'CP5-context-promise': ('REVIEW_REQUIRED', None), 'CP5-context-override': ('REVIEW_REQUIRED', None),
    'CP5-text-optout': ('REVIEW_REQUIRED', None),
}


def run_demo():
    started = perf_counter()
    calls = [Call.model_validate_json(line) for name in ('sample_calls.jsonl', 'checkpoint05_calls.jsonl')
             for line in (ROOT / 'data' / name).read_text(encoding='utf-8').splitlines() if line.strip()]
    model = SemanticModel()
    mismatches = []
    counts = Counter()
    details = []
    with TemporaryDirectory(prefix='voiceguard-demo-') as temp:
        repo = Repository(Path(temp) / 'sample.sqlite3')
        with Dispatcher(AuditService(repo, load_policies(), model), workers=2, capacity=100) as dispatcher:
            first = dispatcher.run(calls)
            second = dispatcher.run(calls)
            counters = dispatcher.snapshot()
        for call, a, b in zip(calls, first, second, strict=True):
            if a.exception or b.exception or a.record is None or b.record is None:
                mismatches.append(call.call_id + ':processing_error')
                continue
            result = a.record['result']
            counts[result['status']] += 1
            found = sorted({f['policy_id'] for f in result['findings']})
            expected = EXPECTED.get(call.call_id)
            if expected is None or result['status'] != expected[0] or (expected[1] and expected[1] not in found):
                mismatches.append(call.call_id + ':unexpected_verdict')
            if a.record['reused'] or not b.record['reused'] or a.record['audit_id'] != b.record['audit_id'] or result != b.record['result']:
                mismatches.append(call.call_id + ':replay_mismatch')
            details.append({'call_id':call.call_id, 'status':result['status'], 'confirmed_policies':found,
                            'candidate_policies':sorted({s['policy_id'] for s in result['semantic_signals']})})
        stats = repo.stats()
        with repo.connection() as db:
            integrity = db.execute('PRAGMA quick_check').fetchone()[0]
            foreign_keys = len(db.execute('PRAGMA foreign_key_check').fetchall())
    verified = (not mismatches and len(calls) == len(EXPECTED) == stats['unique_calls'] == stats['total_audits']
                and {c.call_id for c in calls} == set(EXPECTED) and counters['completed'] == 2*len(calls)
                and counters['reused'] == len(calls) and counters['failed'] == counters['in_flight'] == 0
                and integrity == 'ok' and foreign_keys == 0)
    return {'scope':'Bundled synthetic sample and replay; not a production accuracy estimate',
            'verified':verified, 'sample_calls':len(calls), 'status_counts':dict(counts),
            'persisted_audits':stats['total_audits'], 'reused':counters['reused'], 'processing_failures':counters['failed'],
            'db_integrity':integrity, 'foreign_key_errors':foreign_keys, 'mismatches':mismatches,
            'model_id':model.model_id, 'elapsed_seconds':round(perf_counter()-started,3), 'results':details}


def main():
    report = run_demo()
    print(json.dumps(report, indent=2))
    return 0 if report['verified'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
