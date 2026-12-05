"""Reproducible offline end-to-end service + SQLite throughput experiment.

Fresh database per run, no cache hits, same seed and workload across workers.
No HTTP or audio transcription. All latency measurements start at batch admission.
"""
import argparse
from collections import Counter
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import random
import statistics
import tempfile
from time import perf_counter
import numpy as np
import sklearn
from src.dispatcher import Dispatcher
from benchmarks.mixed import EXTENDED, scenario_extended
from src.generate import SCENARIOS, scenario
from src.policies import load_policies
from src.repository import Repository
from src.schemas import Call
from src.semantic import SemanticModel
from src.service import AuditService


def summarize(values):
    if not values:
        return None
    ordered = sorted(values)
    def percentile(p):
        return round(ordered[max(0, math.ceil(p * len(ordered)) - 1)], 3)
    return {'mean': round(statistics.fmean(ordered), 3), 'p50': percentile(.5),
            'p95': percentile(.95), 'p99': percentile(.99), 'max': round(ordered[-1], 3)}


EXTRA_EXCHANGES = (
    ('Could you explain what I should do if I need more help with my application?',
     'Please use the official support channel. We can explain the general process and guide you through the secure verification flow.'),
    ('Is there a way for me to check the current status without sharing my account details?',
     'You can use the secure customer portal to check your application status and contact the support team if you need assistance.'),
    ('Can I find information about the process on the website before speaking with someone?',
     'Yes. Please visit the official website for general information and use the secure portal for any personal account information.'),
    ('I am not sure which support option I should select in the customer portal.',
     'Choose the support option that best matches your request. If you need more help, contact the official customer support team.'),
)


def extend_conversation(raw, extra_turns, rng):
    """Append neutral synthetic exchanges to stress longer inputs; not new accuracy evidence."""
    for _ in range(extra_turns):
        customer, agent = rng.choice(EXTRA_EXCHANGES)
        raw['events'].append({'kind':'message','seq':len(raw['events'])+1,'speaker':'customer','text':customer})
        event = {'kind':'message','seq':len(raw['events'])+1,'speaker':'agent','text':agent}
        if raw['evidence_mode'] == 'instrumented':
            event['observations'] = []
        raw['events'].append(event)
    return raw


def run(count, workers, batch_size, seed, model, progress=False, extra_turns=0, suite="legacy"):
    rng = random.Random(seed)
    extra_rng = random.Random(seed + 1)
    statuses, errors = Counter(), Counter()
    latency, wait, engine_ms = [], [], []
    total_chars = total_events = 0
    digest = hashlib.sha256()
    mismatches = 0
    scenario_counts = Counter()
    scenarios = SCENARIOS + EXTENDED if suite == "mixed" else SCENARIOS
    with tempfile.TemporaryDirectory(prefix='voiceguard-benchmark-') as temp:
        repo = Repository(Path(temp)/'audits.sqlite3')
        service = AuditService(repo, load_policies(), model)
        with Dispatcher(service, workers, max(batch_size, workers)) as dispatcher:
            start = perf_counter()
            for offset in range(0, count, batch_size):
                calls, expected = [], []
                for i in range(offset, min(offset + batch_size, count)):
                    name = scenarios[i % len(scenarios)] if i < len(scenarios) else rng.choice(scenarios)
                    scenario_counts[name] += 1
                    policy = None
                    if name in EXTENDED:
                        raw, verdict, policy = scenario_extended(name, f'BENCH-{i:08}', rng)
                    else:
                        raw, verdict = scenario(name, f'BENCH-{i:08}', rng)
                    c = Call.model_validate(extend_conversation(raw, extra_turns, extra_rng))
                    calls.append(c); expected.append((verdict, policy))
                    total_events += len(c.events)
                    total_chars += sum(len(e.text) for e in c.events if e.kind == 'message')
                for outcome, (verdict, policy) in zip(dispatcher.run(calls), expected, strict=True):
                    latency.append(outcome.elapsed_ms); wait.append(outcome.queue_ms)
                    if outcome.exception is not None:
                        errors[outcome.item()['error']] += 1
                        continue
                    rec = outcome.record
                    result = rec['result']
                    engine_ms.append(rec['processing_ms'])
                    statuses[result['status']] += 1
                    # The generator labels rules only: a hybrid REVIEW on a rules PASS is valid.
                    if ((verdict == 'FAIL' and result['status'] != 'FAIL')
                        or (verdict == 'REVIEW_REQUIRED' and result['status'] == 'PASS')
                        or (suite == 'mixed' and verdict == 'PASS' and result['status'] == 'FAIL')
                        or (policy and policy not in {f['policy_id'] for f in result['findings']})):
                        mismatches += 1
                    digest.update(json.dumps(result, sort_keys=True, separators=(',', ':')).encode()+b'\n')
                if progress and (offset + len(calls)) % 10000 == 0:
                    print(f'{offset+len(calls):,}/{count:,} calls, workers={workers}, {perf_counter()-start:.1f}s', flush=True)
            elapsed = perf_counter()-start
            counters = dispatcher.snapshot()
        stats = repo.stats()
        with repo.connection() as db:
            integrity = db.execute('PRAGMA quick_check').fetchone()[0]
            foreign_key_errors = len(db.execute('PRAGMA foreign_key_check').fetchall())
        success = sum(statuses.values())
        verified = (success == count == stats['total_audits'] == stats['unique_calls'] == counters['completed']
                    and not errors and not mismatches and counters['reused'] == 0 and counters['in_flight'] == 0
                    and dict(statuses) == {k:v for k,v in stats['status_counts'].items() if v}
                    and integrity == 'ok' and foreign_key_errors == 0)
        return {'workers': workers, 'calls': count, 'batch_size': batch_size, 'seed': seed, 'extra_turns':extra_turns,
                'suite':suite, 'scenario_counts':dict(scenario_counts), 'wall_seconds': round(elapsed, 3), 'calls_per_second': round(success/elapsed, 3),
                'success': success, 'errors': dict(errors), 'status_counts': dict(statuses),
                'admission_to_completion_ms': summarize(latency), 'queue_wait_ms': summarize(wait),
                'engine_only_ms': summarize(engine_ms), 'mean_events': round(total_events/count, 2),
                'mean_message_chars': round(total_chars/count, 2), 'dispatcher': counters,
                'persisted_audits': stats['total_audits'], 'unique_calls': stats['unique_calls'],
                'db_integrity': integrity, 'foreign_key_errors': foreign_key_errors,
                'rules_safety_mismatches': mismatches, 'result_digest': digest.hexdigest(), 'verified': verified}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--count', type=int, default=1000)
    p.add_argument('--workers', type=int, nargs='+', default=[1,2,4])
    p.add_argument('--batch-size', type=int, default=100)
    p.add_argument('--seed', type=int, default=42)
    p.add_argument('--output', type=Path, default=Path('runtime/benchmark.json'))
    p.add_argument('--progress', action='store_true')
    p.add_argument('--suite', choices=['legacy','mixed'], default='legacy')
    p.add_argument('--extra-turns', type=int, default=0, help='additional neutral customer-agent exchanges per call (0..100)')
    args = p.parse_args()
    if not 0 <= args.extra_turns <= 100 or not 1 <= args.count <= 1000000 or not 1 <= args.batch_size <= 100 or any(not 1 <= w <= 32 for w in args.workers):
        p.error('count 1..1000000, batch-size 1..100, workers 1..32, extra-turns 0..100 required')
    start = perf_counter(); model = SemanticModel(); startup = perf_counter()-start
    report = {'scope':'Synthetic instrumented/transcript fixtures; local service, hybrid model and transactional SQLite; no HTTP, audio, external AI, or production SLA.',
              'timing':'Wall includes generation, validation, scheduling, auditing, persistence and result verification in memory; excludes model initialization and final database integrity checks. Latency includes batch queue wait, not HTTP.',
              'environment': {'python':platform.python_version(), 'platform':platform.platform(), 'logical_cpus':os.cpu_count(),
                              'sklearn':sklearn.__version__, 'numpy':np.__version__, 'sqlite':__import__('sqlite3').sqlite_version,
                              'model_id':model.model_id, 'model_startup_seconds':round(startup,3)},
              'runs':[]}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    for w in args.workers:
        result = run(args.count,w,args.batch_size,args.seed,model,args.progress,args.extra_turns,args.suite)
        report['runs'].append(result)
        report['equivalent_results'] = len({r['result_digest'] for r in report['runs']}) == 1
        args.output.write_text(json.dumps(report,indent=2)+'\n', encoding='utf-8')
        print(json.dumps(result,indent=2),flush=True)
    if not all(r['verified'] for r in report['runs']) or not report['equivalent_results']:
        raise SystemExit(1)

if __name__ == '__main__':
    main()
