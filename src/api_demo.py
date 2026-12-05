"""Exercise a running local server with synthetic data; no third-party HTTP client."""
import argparse
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url',default='http://127.0.0.1:8000')
    args=parser.parse_args()
    token=os.environ.get('VOICEGUARD_API_TOKEN')
    if not token:
        parser.error('Set VOICEGUARD_API_TOKEN to the same local token as the server.')
    def request(path, payload=None):
        headers={'X-Audit-Token':token,'Content-Type':'application/json'}
        data=json.dumps(payload).encode() if payload is not None else None
        with urlopen(Request(args.url.rstrip('/')+path,data=data,headers=headers),timeout=60) as response:
            return response.status,json.load(response)
    root=Path(__file__).resolve().parents[1]
    calls=[json.loads(line) for line in (root/'data/sample_calls.jsonl').read_text(encoding='utf-8').splitlines() if line]
    health=request('/health')[1]
    status,batch=request('/api/audit/batch',calls)
    if batch['failed']:
        raise SystemExit(f"Batch failed for {batch['failed']} items")
    retry_status,retry=request('/api/audit',calls[0])
    assert retry_status==200 and retry['reused']
    retrieved=request(f"/api/audits/{retry['audit_id']}")[1]
    assert retrieved['result']==retry['result'] and retrieved['audit_id']==retry['audit_id']
    stats=request('/api/dashboard/stats')[1]
    print(json.dumps({'health':health,'batch_http_status':status,'batch_succeeded':batch['succeeded'],
                      'batch_failed':batch['failed'],'batch_new':sum(not item['record']['reused'] for item in batch['items']),
                      'retry_http_status':retry_status,'retry_reused':retry['reused'],'retrieval_verified':True,
                      'database_stats':stats},indent=2))

if __name__=='__main__':
    main()
