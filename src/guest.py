"""Opt-in public demo. Fixed synthetic ledger; custom text is evaluated without storage."""
from collections import deque
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from time import monotonic, perf_counter

from fastapi import APIRouter, Depends, HTTPException, Request, Query, Path as ApiPath
from typing import Annotated, Literal
from src.dispatcher import Dispatcher
from src.hybrid import audit_hybrid
from src.repository import Repository
from src.schemas import Call
from src.service import AuditService

ROOT = Path(__file__).resolve().parent.parent


class WindowLimit:
    """Process-wide sliding window, independent of spoofable proxy headers."""
    def __init__(self, limit, seconds=60):
        self.limit, self.seconds = limit, seconds
        self.times, self.lock = deque(), Lock()

    def take(self):
        with self.lock:
            now = monotonic()
            while self.times and now - self.times[0] >= self.seconds:
                self.times.popleft()
            if len(self.times) >= self.limit:
                raise HTTPException(429, 'GUEST_RATE_LIMIT', headers={'Retry-After': str(max(1, int(self.seconds - (now-self.times[0])) + 1))})
            self.times.append(now)


class EphemeralService:
    def __init__(self, service):
        self.service = service

    def audit(self, call):
        started = perf_counter()
        result = audit_hybrid(call, self.service.policies, self.service.model)
        return {'audit_id': 0, 'revision': self.service.revision,
                'created_at': datetime.now(timezone.utc).isoformat(),
                'processing_ms': (perf_counter()-started)*1000, 'reused': False,
                'ephemeral': True, 'result': result.model_dump(mode='json')}


class GuestWorkspace:
    def __init__(self, service, repository, dispatcher):
        self.repository, self.dispatcher = repository, dispatcher
        self.service = service
        self.read_limit = WindowLimit(180)
        self.audit_limit = WindowLimit(30)
        self.calls = [json.loads(line) for name in ('sample_calls.jsonl', 'checkpoint05_calls.jsonl')
                      for line in (ROOT/'data'/name).read_text(encoding='utf-8').splitlines() if line.strip()]
        demo = AuditService(repository, service.policies, service.model)
        self.records = [demo.audit(Call.model_validate(raw)) for raw in self.calls]

    def replay(self, index):
        return {**self.records[index], 'reused': True}


@contextmanager
def guest_workspace(service):
    # A new, isolated, fixed-size ledger each process start. No private or custom calls enter it.
    with TemporaryDirectory(prefix='voiceguard-guest-') as folder:
        with Dispatcher(EphemeralService(service), workers=1, capacity=4) as dispatcher:
            yield GuestWorkspace(service, Repository(Path(folder)/'fixtures.sqlite3'), dispatcher)


def guest_router(read_json, validate_call, reports):
    router = APIRouter(prefix='/guest')

    @router.get('/status')
    def status(request: Request):
        return {'enabled': request.app.state.guest is not None}

    def workspace(request: Request):
        guest = request.app.state.guest
        if guest is None:
            raise HTTPException(404, 'GUEST_DISABLED')
        guest.read_limit.take()
        return guest

    Guest = Annotated[GuestWorkspace, Depends(workspace)]

    @router.get('/api/dashboard/stats')
    def stats(g: Guest):
        return g.repository.stats()

    @router.get('/api/processing/stats')
    def processing(g: Guest):
        return g.dispatcher.snapshot()

    @router.get('/api/audits')
    def history(g: Guest, limit: Annotated[int, Query(ge=1, le=100)]=50,
                after_id: Annotated[int, Query(ge=0, le=2**63-1)]=0,
                status: Literal['PASS','FAIL','REVIEW_REQUIRED'] | None=None,
                policy_id: Literal['P001','P002','P003','P004','P005','P006','P007','P008','P009','P010'] | None=None):
        return g.repository.list(limit=limit, after_id=after_id, status=status, policy_id=policy_id)

    @router.get('/api/audits/{audit_id}')
    def detail(g: Guest, audit_id: Annotated[int, ApiPath(ge=1, le=2**63-1)]):
        record = g.repository.get(audit_id)
        if record is None:
            raise HTTPException(404, 'AUDIT_NOT_FOUND')
        return record

    @router.get('/api/demo/fixtures')
    def fixtures(g: Guest):
        return {'scope': 'Bundled synthetic examples only', 'calls': g.calls}

    @router.get('/api/policies')
    def policies(g: Guest):
        svc = g.service
        return {'rules': svc.policies.model_dump(mode='json'),
                'semantic': svc.model.config.model_dump(mode='json') if svc.model is not None else None,
                'revision': svc.revision}

    @router.get('/api/benchmarks')
    def benchmarks(g: Guest):
        return reports()

    @router.post('/api/audit')
    async def audit(request: Request, g: Guest):
        g.audit_limit.take()
        raw = await read_json(request, 16_384)
        call = validate_call(raw)
        if call.evidence_mode != 'transcript_only' or call.customer_id != 'SYNTHETIC':
            raise HTTPException(403, 'GUEST_TRANSCRIPTS_ONLY')
        if len(call.events) > 20 or any(len(e.text) > 500 for e in call.events):
            raise HTTPException(413, 'GUEST_INPUT_LIMIT')
        return await g.dispatcher.single_async(call)

    @router.post('/api/demo/replay')
    async def replay(request: Request, g: Guest):
        g.audit_limit.take()
        raw = await read_json(request, 256)
        if raw == {'all': True} and type(raw.get('all')) is bool:
            return {'items': [{'index': i, 'record': g.replay(i)} for i in range(len(g.records))],
                    'succeeded': len(g.records), 'failed': 0}
        if isinstance(raw, dict) and set(raw) == {'index'} and type(raw['index']) is int and 0 <= raw['index'] < len(g.records):
            return g.replay(raw['index'])
        raise HTTPException(422, 'INVALID_FIXTURE_SELECTION')

    return router
