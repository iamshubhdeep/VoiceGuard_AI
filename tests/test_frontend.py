"""HTTP contract for bundled frontend assets and synthetic-only data sources."""
import json
from fastapi.testclient import TestClient
from src.main import create_app
from src.schemas import Call

TOKEN = 'frontend-test-token-12345'
HEADERS = {'X-Audit-Token': TOKEN}


def test_frontend_assets_and_csp(tmp_path):
    with TestClient(create_app(tmp_path/'ui.db', token=TOKEN)) as client:
        r = client.get('/')
        assert r.status_code == 200 and 'VoiceGuard' in r.text
        assert "script-src 'self'" in r.headers['content-security-policy']
        assert 'unsafe-inline' not in r.headers['content-security-policy']
        assert client.get('/ui-assets/app.js').status_code == 200
        assert client.get('/ui-assets/style.css').status_code == 200
        assert client.get('/ui-assets/../config/policies.json').status_code == 404
        assert TOKEN not in r.text


def test_frontend_report_and_fixture_auth(tmp_path):
    with TestClient(create_app(tmp_path/'ui.db', token=TOKEN)) as client:
        for path in ('/api/demo/fixtures', '/api/benchmarks'):
            assert client.get(path).status_code == 401
            assert client.get(path,headers={'X-Audit-Token':'wrong'}).status_code == 401
        fixtures = client.get('/api/demo/fixtures',headers=HEADERS).json()
        calls = fixtures['calls']
        assert len(calls) == 24 and len({c['call_id'] for c in calls}) == 24
        for raw in calls: Call.model_validate(raw)
        assert client.get('/api/dashboard/stats',headers=HEADERS).json()['total_audits'] == 0
        reports=client.get('/api/benchmarks',headers=HEADERS).json()
        assert reports['daily_checkpoint04']['runs'][0]['success']==100000
        assert reports['workers_checkpoint05']['runs'][1]['calls']==1000
        assert reports['evaluation_checkpoint05']['final']['rows']==30


def test_frontend_demo_roundtrip(tmp_path):
    with TestClient(create_app(tmp_path/'ui.db',token=TOKEN)) as client:
        calls=client.get('/api/demo/fixtures',headers=HEADERS).json()['calls']
        first=client.post('/api/audit/batch',headers=HEADERS,json=calls).json()
        assert first['succeeded']==24 and first['failed']==0
        second=client.post('/api/audit/batch',headers=HEADERS,json=calls).json()
        assert all(x['record']['reused'] for x in second['items'])
        assert client.get('/api/dashboard/stats',headers=HEADERS).json()['total_audits']==24
        assert client.get('/api/audits?limit=20',headers=HEADERS).json()['next_after_id']==20
        assert client.get('/api/audits?policy_id=P008',headers=HEADERS).json()['items']
