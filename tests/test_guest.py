"""Public demo tests: authorization boundary, fixed ledger, and bounded custom audits."""
from copy import deepcopy
import pytest
from fastapi.testclient import TestClient
from src.main import create_app
from src.guest import WindowLimit

TOKEN = 'private-admin-test-token-12345'
ADMIN = {'X-Audit-Token': TOKEN}
G = '/guest/api'


def text_call(call_id='GUEST-CUSTOM'):
    return {'call_id': call_id, 'customer_id': 'SYNTHETIC', 'evidence_mode': 'transcript_only',
            'events': [{'kind':'message','seq':1,'speaker':'customer','text':'Can you guarantee that my loan will be approved?'},
                       {'kind':'message','seq':2,'speaker':'agent','text':'Yes.'}]}


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path/'admin.sqlite3', token=TOKEN, guest_enabled=True)) as c:
        yield c


def test_disabled_by_default(tmp_path, monkeypatch):
    monkeypatch.delenv('VOICEGUARD_GUEST_ENABLED', raising=False)
    with TestClient(create_app(tmp_path/'admin.db', token=TOKEN)) as c:
        assert c.get('/guest/status').json() == {'enabled':False}
        assert c.get(G+'/dashboard/stats').status_code == 404


def test_enabled_requires_admin_token(tmp_path, monkeypatch):
    monkeypatch.delenv('VOICEGUARD_API_TOKEN', raising=False)
    with pytest.raises(RuntimeError, match='private administrator token'):
        with TestClient(create_app(tmp_path/'admin.db', guest_enabled=True)):
            pass


def test_public_read_views_and_private_auth(client):
    assert client.get('/guest/status').json() == {'enabled':True}
    for suffix in ('/dashboard/stats','/processing/stats','/audits','/audits/1','/policies','/benchmarks','/demo/fixtures'):
        r = client.get(G+suffix)
        assert r.status_code == 200, r.text
        assert r.headers['cache-control'] == 'no-store'
        assert client.get('/api'+suffix).status_code == 401
    assert client.get(G+'/dashboard/stats').json()['total_audits'] == 24
    assert client.get('/api/dashboard/stats',headers=ADMIN).json()['total_audits'] == 0
    assert client.get(G+'/audits?limit=20').json()['next_after_id'] == 20
    assert client.get(G+'/audits?policy_id=P008').json()['items']
    assert client.get(G+'/audits/25').status_code == 404


def test_private_ledger_never_visible_to_guest(client):
    r=client.post('/api/audit',headers=ADMIN,json=text_call('PRIVATE-ADMIN-ID'))
    assert r.status_code == 201
    assert client.get('/api/audits/1',headers=ADMIN).json()['result']['call_id']=='PRIVATE-ADMIN-ID'
    assert 'PRIVATE-ADMIN-ID' not in client.get(G+'/audits').text
    assert 'PRIVATE-ADMIN-ID' not in client.get(G+'/audits/1').text
    assert client.get(G+'/dashboard/stats').json()['total_audits']==24


def test_custom_audit_ephemeral_and_real_engine(client):
    r=client.post(G+'/audit',json=text_call())
    assert r.status_code==200, r.text
    result=r.json()
    assert result['ephemeral'] and result['audit_id']==0
    assert result['result']['status']=='REVIEW_REQUIRED'
    assert 'P006_CONTEXT_ASSENT' in {x['code'] for x in result['result']['review_reasons']}
    assert 'GUEST-CUSTOM' not in client.get(G+'/audits').text
    assert client.get('/api/dashboard/stats',headers=ADMIN).json()['total_audits']==0
    assert client.get(G+'/dashboard/stats').json()['total_audits']==24
    assert client.get(G+'/processing/stats').json()['completed']==1


def test_arbitrary_telemetry_rejected(client):
    call=deepcopy(client.get(G+'/demo/fixtures').json()['calls'][0])
    assert call['evidence_mode']=='instrumented'
    assert client.post(G+'/audit',json=call).status_code==403
    assert client.post('/api/audit',json=call).status_code==401
    assert client.post('/api/audit/batch',json=[call]).status_code==401
    assert client.post(G+'/audit/batch',json=[call]).status_code==404
    bad=text_call();bad['events'][1]['observations']=[]
    assert client.post(G+'/audit',json=bad).status_code==422
    assert client.post(G+'/demo/replay',json=call).status_code in (413, 422)


def test_fixture_replay_is_fixed_and_bounded(client):
    r=client.post(G+'/demo/replay',json={'all':True}).json()
    assert r['succeeded']==24 and r['failed']==0
    assert all(x['record']['reused'] for x in r['items'])
    assert client.post(G+'/demo/replay',json={'index':0}).json()['audit_id']==1
    for payload in ({'index':24},{'index':True},{'all':1},{'index':0,'events':[]}):
        assert client.post(G+'/demo/replay',json=payload).status_code==422
    assert client.get(G+'/dashboard/stats').json()['total_audits']==24


def test_limits_and_strict_json(client):
    c=text_call();c['events'][1]['text']='x'*501
    assert client.post(G+'/audit',json=c).status_code==413
    c=text_call();c['events']=[{'kind':'message','seq':i+1,'speaker':'agent','text':'Hello'} for i in range(21)]
    assert client.post(G+'/audit',json=c).status_code==413
    assert client.post(G+'/audit',content=' '*16385,headers={'Content-Type':'application/json'}).status_code==413
    assert client.post(G+'/audit',content='{"call_id":"a","call_id":"b"}',headers={'Content-Type':'application/json'}).status_code==422
    c=text_call();c['customer_id']='NOT-SYNTHETIC'
    assert client.post(G+'/audit',json=c).status_code==403


def test_rate_limit_and_retry_after(client):
    # Use a small limit for the integration test; production window is 30/minute.
    client.app.state.guest.audit_limit=WindowLimit(2)
    for _ in range(2):
        assert client.post(G+'/audit',json=text_call()).status_code==200
    r=client.post(G+'/audit',json=text_call())
    assert r.status_code==429 and r.json()['detail']=='GUEST_RATE_LIMIT'
    assert int(r.headers['retry-after'])>=1
    assert client.post('/api/audit',headers=ADMIN,json=text_call('ADMIN-OK')).status_code==201
