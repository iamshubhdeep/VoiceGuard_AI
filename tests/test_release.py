from src.release_demo import run_demo
from fastapi.testclient import TestClient
from src.main import create_app


def test_release_demo_full_replay():
    result = run_demo()
    assert result['verified']
    assert result['sample_calls'] == result['persisted_audits'] == result['reused'] == 24
    assert result['status_counts'] == {'PASS':6, 'FAIL':11, 'REVIEW_REQUIRED':7}
    assert result['processing_failures'] == result['foreign_key_errors'] == 0


def test_api_sensitive_responses_not_cacheable(tmp_path):
    with TestClient(create_app(tmp_path/'db', token='release-test-token-1234')) as client:
        for headers in ({}, {'X-Audit-Token':'release-test-token-1234'}):
            r=client.get('/api/dashboard/stats', headers=headers)
            assert r.headers['cache-control'] == 'no-store'
            assert r.headers['x-content-type-options'] == 'nosniff'
        assert client.get('/openapi.json').json()['info']['version'] == '0.7.0'
