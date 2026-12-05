import random
from benchmarks.throughput import summarize, extend_conversation, run
from src.generate import scenario
from src.schemas import Call
from src.semantic import SemanticModel


def test_percentiles_and_empty_measurement():
    assert summarize([]) is None
    assert summarize([5,1,3,2,4]) == {'mean':3.0,'p50':3,'p95':5,'p99':5,'max':5}


def test_longer_synthetic_calls_keep_valid_telemetry():
    for name in ('safe','transcript_only'):
        raw,_=scenario(name,'X',random.Random(42))
        initial=len(raw['events'])
        expanded=Call.model_validate(extend_conversation(raw,10,random.Random(1)))
        assert len(expanded.events)==initial+20
        assert expanded.events[-1].observations==([] if name=='safe' else None)


def test_benchmark_reconciles_results_with_database():
    model=SemanticModel()
    a=run(13,1,5,42,model)
    b=run(13,2,5,42,model)
    assert a['verified'] and b['verified']
    assert a['result_digest']==b['result_digest']
    assert a['persisted_audits']==b['persisted_audits']==13
    assert a['dispatcher']['peak_in_flight']<=5 and b['dispatcher']['peak_running']<=2


def test_mixed_benchmark_covers_extended_policy_oracles():
    from benchmarks.mixed import EXTENDED
    model = SemanticModel()
    report = run(46,2,23,42,model,suite='mixed')
    assert report['verified'] and report['suite'] == 'mixed'
    assert set(EXTENDED).issubset(report['scenario_counts'])
    assert report['rules_safety_mismatches'] == 0
