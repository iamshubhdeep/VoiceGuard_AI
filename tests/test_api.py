import random
import sqlite3
import pytest
from fastapi.testclient import TestClient
from src.main import create_app, MAX_SINGLE_BYTES
from src.generate import scenario
from src.semantic import SemanticModel

TOKEN='local-test-token-123456789'
HEADERS={'X-Audit-Token':TOKEN}

@pytest.fixture(scope='module')
def model(): return SemanticModel()

@pytest.fixture
def client(tmp_path,model):
    with TestClient(create_app(tmp_path/'audit.db',token=TOKEN,model_factory=lambda:model)) as c:
        c.headers.update(HEADERS)
        yield c


def raw(name='early_disclosure',call_id='A'):
    return scenario(name,call_id,random.Random(3))[0]


def transcript():
    return {'call_id':'TEXT','customer_id':'C','evidence_mode':'transcript_only','events':[
        {'kind':'message','seq':1,'speaker':'agent','text':'Hello, how may I assist you today?'}]}


def test_health_and_policies(client):
    assert client.get('/health').json()['semantic_model']=='ready'
    response=client.get('/api/policies').json()
    assert len(response['rules']['policies'])==7 and len(response['semantic']['policies'])==3


def test_new_reuse_conflict_and_retrieval(client):
    new=client.post('/api/audit',json=raw())
    assert new.status_code==201
    rec=new.json(); assert rec['result']['status']=='FAIL'
    retry=client.post('/api/audit',json=raw())
    assert retry.status_code==200 and retry.json()==(rec|{'reused':True})
    assert client.post('/api/audit',json=raw('secret_request')).status_code==409
    assert client.get(f"/api/audits/{rec['audit_id']}").json()==rec
    assert client.get('/api/audits/999').status_code==404
    assert client.get('/api/audits/999999999999999999999999999').status_code==422


def test_no_auth_and_wrong_auth(client):
    for path in ['/api/audits','/api/dashboard/stats','/api/policies','/api/audits/1']:
        assert client.get(path,headers={'X-Audit-Token':'wrong'}).status_code==401
    client.headers.pop('X-Audit-Token')
    assert client.post('/api/audit',json=raw()).status_code==401
    assert client.post('/api/audit/batch',json=[raw()]).status_code==401


def test_unconfigured_token_cannot_accept_trusted_claims(tmp_path,model,monkeypatch):
    monkeypatch.delenv('VOICEGUARD_API_TOKEN',raising=False)
    with TestClient(create_app(tmp_path/'a.db',model_factory=lambda:model)) as c:
        assert c.post('/api/audit',json=raw(),headers=HEADERS).status_code==403
        assert c.post('/api/audit/batch',json=[transcript(),raw()]).status_code==403
        assert c.get('/api/dashboard/stats').json()['total_audits']==0
        r=c.post('/api/audit',json=transcript())
        assert r.status_code==201 and r.json()['result']['status']=='REVIEW_REQUIRED'

@pytest.mark.parametrize('payload',[
    b'{"call_id":"A","call_id":"SECRET"}', b'{"x":NaN}', b'{', b'\xff',
    b'['*2000+b']'*2000, b'{"events":[{"text":"SECRET-RAW"}]}', b'null'])
def test_invalid_json_or_schema_redacted(client,payload):
    r=client.post('/api/audit',content=payload,headers={'Content-Type':'application/json'})
    assert r.status_code==422 and 'SECRET' not in r.text
    assert client.get('/api/dashboard/stats').json()['total_audits']==0


def test_nested_duplicate_keys(client):
    import json
    text=json.dumps(transcript()).replace('"text":', '"text":"SECRET", "text":')
    r=client.post('/api/audit',content=text,headers={'Content-Type':'application/json'})
    assert r.status_code==422 and 'SECRET' not in r.text


def test_body_limits_and_content_type(client):
    assert client.post('/api/audit',content=b'x'*(MAX_SINGLE_BYTES+1),headers={'Content-Type':'application/json'}).status_code==413
    assert client.post('/api/audit',content='hello').status_code==415
    assert client.post('/api/audit/batch',json=[]).status_code==422
    assert client.post('/api/audit/batch',json=[raw()]*101).status_code==422


def test_batch_validates_before_writes(client):
    assert client.post('/api/audit/batch',json=[raw(),{'bad':'data'}]).status_code==422
    assert client.get('/api/dashboard/stats').json()['total_audits']==0


def test_batch_partial_conflict_and_reuse(client):
    response=client.post('/api/audit/batch',json=[raw(),raw(),raw('secret_request'),raw('secret_request','B')])
    assert response.status_code==200
    body=response.json(); assert body['succeeded']==3 and body['failed']==1
    assert body['items'][1]['record']['reused']
    assert body['items'][2]['error']=='CALL_ID_CONTENT_CONFLICT'
    assert client.get('/api/dashboard/stats').json()['total_audits']==2


def test_history_filter_and_invalid_parameters(client):
    client.post('/api/audit/batch',json=[raw(),raw('secret_request','B'),transcript()])
    assert len(client.get('/api/audits?policy_id=P001').json()['items'])==1
    assert len(client.get('/api/audits?status=REVIEW_REQUIRED').json()['items'])==1
    page=client.get('/api/audits?limit=1').json()
    assert page['next_after_id']==1
    assert len(client.get('/api/audits?after_id=1').json()['items'])==2
    for query in ['limit=0','limit=101','status=SECRET','policy_id=BAD','after_id=-1']:
        r=client.get('/api/audits?'+query); assert r.status_code==422 and 'SECRET' not in r.text


def test_storage_failure_never_returns_success(client,monkeypatch):
    repo=client.app.state.service.repository
    def broken(*_args): raise sqlite3.OperationalError('SECRET-EXCEPTION')
    monkeypatch.setattr(repo,'save',broken)
    r=client.post('/api/audit',json=raw())
    assert r.status_code==503 and 'SECRET' not in r.text
    b=client.post('/api/audit/batch',json=[raw()]).json()
    assert b['failed']==1 and 'record' not in b['items'][0]
    assert client.get('/api/dashboard/stats').json()['total_audits']==0


def test_degraded_model_never_passes(tmp_path):
    def broken(): raise RuntimeError('PRIVATE')
    with TestClient(create_app(tmp_path/'db',token=TOKEN,model_factory=broken),headers=HEADERS) as c:
        assert c.get('/health').json()['status']=='degraded'
        r=c.post('/api/audit',json=transcript()).json()['result']
        assert r['status']=='REVIEW_REQUIRED' and r['semantic_status']=='UNAVAILABLE'
        assert c.post('/api/audit',json=raw()).json()['result']['status']=='FAIL'


def test_openapi_has_request_examples(client):
    schema=client.get('/openapi.json').json()
    assert schema['paths']['/api/audit']['post']['requestBody']['content']['application/json']['example']['evidence_mode']=='transcript_only'


def test_processing_stats_auth_and_counts(client):
    r=client.post('/api/audit/batch',json=[raw(),raw(),raw('secret_request')])
    assert r.json()['succeeded']==2 and r.json()['failed']==1
    s=client.get('/api/processing/stats').json()
    assert s['accepted']==s['completed']==3 and s['failed']==s['reused']==1
    assert s['in_flight']==0 and s['peak_running']<=s['workers']
    client.headers.pop('X-Audit-Token')
    assert client.get('/api/processing/stats').status_code==401


def test_batch_larger_than_capacity_rejected_before_writes(tmp_path,model):
    with TestClient(create_app(tmp_path/'a.db',token=TOKEN,model_factory=lambda:model,workers=1,capacity=1),headers=HEADERS) as c:
        r=c.post('/api/audit/batch',json=[raw(),raw('secret_request','B')])
        assert r.status_code==429 and r.headers['Retry-After']=='1'
        assert c.get('/api/dashboard/stats').json()['total_audits']==0
        assert c.get('/api/processing/stats').json()['rejected_requests']==1
        assert c.post('/api/audit',json=raw()).status_code==201


def test_concurrent_api_backpressure(tmp_path,model,monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    entered, release=Event(), Event()
    with TestClient(create_app(tmp_path/'a.db',token=TOKEN,model_factory=lambda:model,workers=1,capacity=1),headers=HEADERS) as c:
        svc=c.app.state.service; original=svc.audit
        def slow(call):
            entered.set()
            assert release.wait(5)
            return original(call)
        monkeypatch.setattr(svc,'audit',slow)
        with ThreadPoolExecutor(1) as executor:
            f=executor.submit(c.post,'/api/audit',json=raw())
            try:
                assert entered.wait(5)
                r=c.post('/api/audit',json=raw('secret_request','B'))
                assert r.status_code==429
                assert c.get('/api/processing/stats').json()['in_flight']==1
            finally: release.set()
            assert f.result(5).status_code==201
        assert c.get('/api/dashboard/stats').json()['total_audits']==1
