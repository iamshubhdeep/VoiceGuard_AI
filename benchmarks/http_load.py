"""Small real-HTTP load demo against a running local VoiceGuard API.

Uses synthetic calls and fixed IDs (rerun to exercise idempotency). This is a
closed-loop client experiment, not an arrival-rate or production SLA test.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import random
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from benchmarks.throughput import summarize
from src.generate import SCENARIOS, scenario


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--url',default='http://127.0.0.1:8000')
    p.add_argument('--count',type=int,default=400)
    p.add_argument('--clients',type=int,default=4)
    p.add_argument('--batch-size',type=int,default=100)
    p.add_argument('--seed',type=int,default=42)
    p.add_argument('--output',type=Path,default=Path('runtime/http_load.json'))
    args=p.parse_args()
    if not 1<=args.count<=10000 or not 1<=args.clients<=16 or not 1<=args.batch_size<=100:
        p.error('count 1..10000, clients 1..16, batch size 1..100')
    token=os.environ.get('VOICEGUARD_API_TOKEN')
    if not token: p.error('Set VOICEGUARD_API_TOKEN to your local server token.')
    def request(path, payload=None):
        data=json.dumps(payload).encode() if payload is not None else None
        req=Request(args.url.rstrip('/')+path,data=data,headers={'X-Audit-Token':token,'Content-Type':'application/json'})
        with urlopen(req,timeout=60) as response:
            return json.load(response)
    rng=random.Random(args.seed)
    calls=[scenario(SCENARIOS[i%len(SCENARIOS)],f'HTTP-{args.seed}-{i:06}',rng)[0] for i in range(args.count)]
    batches=[calls[i:i+args.batch_size] for i in range(0,len(calls),args.batch_size)]
    before=request('/api/processing/stats')
    def send(batch):
        started=time.perf_counter()
        rejected=0
        while True:
            try:
                body=request('/api/audit/batch',batch)
                if len(body['items'])!=len(batch) or [i['index'] for i in body['items']]!=list(range(len(batch))):
                    raise RuntimeError('Invalid batch response')
                if any(item['record']['result']['call_id']!=call['call_id'] for item,call in zip(body['items'],batch) if 'record' in item):
                    raise RuntimeError('Returned audit does not match submitted call')
                return body,rejected,(time.perf_counter()-started)*1000
            except HTTPError as exc:
                if exc.code!=429 or rejected>=10: raise
                rejected+=1
                time.sleep(float(exc.headers.get('Retry-After','1')))
    started=time.perf_counter()
    with ThreadPoolExecutor(max_workers=args.clients) as pool:
        results=list(pool.map(send,batches))
    elapsed=time.perf_counter()-started
    after=request('/api/processing/stats')
    success=sum(b['succeeded'] for b,_,_ in results)
    failures=sum(b['failed'] for b,_,_ in results)
    reused=sum(item['record']['reused'] for b,_,_ in results for item in b['items'] if 'record' in item)
    rejected=sum(n for _,n,_ in results)
    verified=(success==args.count and failures==0 and after['accepted']-before['accepted']==args.count
              and after['completed']-before['completed']==args.count and after['in_flight']==0)
    report={'scope':'Local HTTP, closed-loop concurrent batches; includes 429 retry delays; no audio; assumes exclusive use of server during measurement.',
            'calls':args.count,'clients':args.clients,'batch_size':args.batch_size,'success':success,'failed':failures,
            'new':success-reused,'reused':reused,'http_429_retries':rejected,'seconds':round(elapsed,3),
            'calls_per_second':round(success/elapsed,3),'batch_latency_ms_including_retries':summarize([ms for _,_,ms in results]),
            'before':before,'after':after,'database_stats':request('/api/dashboard/stats'),'verified':verified}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,indent=2))
    if not verified: raise SystemExit(1)

if __name__=='__main__': main()
