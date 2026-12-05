import random
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import pytest
from src.generate import scenario
from src.schemas import Call
from src.semantic import SemanticModel
from src.policies import load_policies
from src.repository import Repository, CallConflict, fingerprint
from src.service import AuditService

@pytest.fixture(scope='module')
def model():
    return SemanticModel()

@pytest.fixture
def service(tmp_path, model):
    return AuditService(Repository(tmp_path/'audit.db'),load_policies(),model)


def call(name='early_disclosure', call_id='A', seed=3):
    raw,_=scenario(name,call_id,random.Random(seed))
    return Call.model_validate(raw)


def test_persist_and_reopen(service):
    record=service.audit(call())
    assert record['result']['status']=='FAIL' and not record['reused']
    assert Repository(service.repository.path).get(record['audit_id'])==record
    with service.repository.connection() as db:
        assert db.execute('PRAGMA foreign_keys').fetchone()[0]==1
        assert db.execute('PRAGMA journal_mode').fetchone()[0]=='wal'
        assert db.execute('SELECT count(*) FROM violations').fetchone()[0]>=1


def test_identical_reuse(service,monkeypatch):
    c=call()
    original=service.audit(c)
    def fail(*_args): raise AssertionError('should not recompute')
    monkeypatch.setattr('src.service.audit_hybrid',fail)
    assert service.audit(c)==(original|{'reused':True})
    assert service.repository.stats()['total_audits']==1


def test_conflict_across_revisions(service):
    service.audit(call())
    other=AuditService(service.repository,service.policies,None)
    with pytest.raises(CallConflict): other.audit(call('secret_request'))
    assert other.repository.stats()['total_audits']==1


def test_new_revision_same_input(service):
    a=service.audit(call())
    b=AuditService(service.repository,service.policies,None).audit(call())
    assert a['revision']!=b['revision'] and a['audit_id']!=b['audit_id']
    assert b['result']['status']=='FAIL'
    assert service.repository.stats()['unique_calls']==1
    assert service.repository.stats()['total_audits']==2


def test_transaction_rolls_back_all_tables(service,monkeypatch):
    real=service.repository._insert_violations
    def broken(db,aid,result):
        real(db,aid,result)
        raise sqlite3.OperationalError('simulated failure')
    monkeypatch.setattr(service.repository,'_insert_violations',broken)
    with pytest.raises(sqlite3.OperationalError): service.audit(call())
    with service.repository.connection() as db:
        assert [db.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in ('calls','audits','violations')]==[0,0,0]
    monkeypatch.setattr(service.repository,'_insert_violations',real)
    assert not service.audit(call())['reused']


def test_concurrent_identical_writes(service):
    c=call()
    barrier=Barrier(8)
    def task(_):
        barrier.wait(timeout=10)
        return service.audit(c)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results=list(pool.map(task,range(8)))
    assert len({r['audit_id'] for r in results})==1
    assert sum(not r['reused'] for r in results)==1
    assert service.repository.stats()['total_audits']==1


def test_concurrent_conflicting_writes(service):
    barrier=Barrier(2)
    def task(name):
        barrier.wait(timeout=10)
        try: return service.audit(call(name))
        except CallConflict: return 'conflict'
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(task,['early_disclosure','secret_request']))
    assert results.count('conflict')==1
    assert service.repository.stats()['total_audits']==1


def test_lookup_snapshot_prevents_conflicting_read(service,monkeypatch):
    # Inject a conflicting commit exactly between identity SELECT and audit SELECT.
    repo=service.repository
    a,b=call(),call('secret_request')
    from src.hybrid import audit_hybrid
    result=audit_hybrid(b,service.policies,service.model)
    original=repo._check_identity
    inserted=False
    def interleave(db,call_id,digest):
        nonlocal inserted
        original(db,call_id,digest)
        if not inserted:
            inserted=True
            repo.save(fingerprint(b.model_dump(mode='json')),service.revision,result,0.0)
    monkeypatch.setattr(repo,'_check_identity',interleave)
    assert repo.lookup(a.call_id,fingerprint(a.model_dump(mode='json')),service.revision) is None
    with pytest.raises(CallConflict): service.audit(a)


def test_raw_transcript_and_customer_not_persisted(service):
    c=Call.model_validate({'call_id':'SAFE-ID','customer_id':'PRIVATE-CUSTOMER-XYZ','evidence_mode':'instrumented','events':[
        {'kind':'message','seq':1,'speaker':'agent','text':'PRIVATE-TRANSCRIPT-XYZ','observations':[]}]})
    record=service.audit(c)
    with service.repository.connection() as db:
        dump='\n'.join(db.iterdump())
    for secret in ['PRIVATE-CUSTOMER-XYZ','PRIVATE-TRANSCRIPT-XYZ']:
        assert secret not in dump and secret not in str(record)


def test_keyset_pagination_and_filters(service):
    for i in range(4): service.audit(call('early_disclosure' if i%2==0 else 'secret_request',str(i)))
    repo=service.repository
    page=repo.list(limit=2)
    assert len(page['items'])==2 and page['next_after_id']==2
    second=repo.list(limit=2,after_id=page['next_after_id'])
    assert [r['audit_id'] for r in second['items']]==[3,4] and second['next_after_id'] is None
    assert len(repo.list(policy_id='P001')['items'])==2
    assert not repo.list(status='PASS')['items']
    stats=repo.stats()
    assert sum(stats['status_counts'].values())==stats['total_audits']==4
