import json
import os
import secrets
import sqlite3
from contextlib import asynccontextmanager, ExitStack
from pathlib import Path as FilePath
from typing import Annotated, Literal
from fastapi import FastAPI, HTTPException, Query, Request, Depends, Path
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.security import APIKeyHeader
from pydantic import ValidationError
from src.cli import _unique_object, _reject_constant
from src.schemas import Call
from src.policies import load_policies
from src.semantic import SemanticModel
from src.repository import Repository, CallConflict
from src.service import AuditService
from src.dispatcher import Dispatcher, Overloaded
from src.guest import guest_workspace, guest_router

MAX_SINGLE_BYTES = 2_000_000
MAX_BATCH_BYTES = 4_000_000
MAX_BATCH_CALLS = 100
Status = Literal['PASS', 'FAIL', 'REVIEW_REQUIRED']
Policy = Literal['P001','P002','P003','P004','P005','P006','P007','P008','P009','P010']
TOKEN = APIKeyHeader(name='X-Audit-Token', auto_error=False)


async def read_json(request, maximum):
    if request.headers.get('content-type','').split(';')[0].strip().lower() != 'application/json':
        raise HTTPException(415, 'JSON_REQUIRED')
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > maximum:
            raise HTTPException(413, 'BODY_TOO_LARGE')
        data.extend(chunk)
    try:
        return json.loads(data.decode('utf-8'), object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    except (ValueError, RecursionError):
        raise HTTPException(422, 'INVALID_JSON') from None


def validate_call(raw):
    try:
        return Call.model_validate(raw)
    except (ValidationError, ValueError, RecursionError):
        raise HTTPException(422, 'INVALID_CALL_SCHEMA') from None


def create_app(db_path=None, token=None, model_factory=SemanticModel, *, workers=None, capacity=None, guest_enabled=None):
    @asynccontextmanager
    async def lifespan(app):
        path = db_path if db_path is not None else os.environ.get('VOICEGUARD_DB', 'runtime/audits.sqlite3')
        configured_token = token if token is not None else os.environ.get('VOICEGUARD_API_TOKEN')
        if configured_token is not None and len(configured_token) < 16:
            raise RuntimeError('Configured token must be at least 16 characters.')
        enabled = guest_enabled if guest_enabled is not None else os.environ.get("VOICEGUARD_GUEST_ENABLED", "0") == "1"
        if enabled and not configured_token:
            raise RuntimeError("Guest mode requires a private administrator token.")
        app.state.token = configured_token
        app.state.guest = None
        repo = Repository(path)
        policies = load_policies()
        try:
            model = model_factory()
        except Exception:
            model = None
        app.state.service = AuditService(repo, policies, model)
        worker_count = workers if workers is not None else int(os.environ.get("VOICEGUARD_WORKERS", "2"))
        queue_capacity = capacity if capacity is not None else int(os.environ.get("VOICEGUARD_CAPACITY", "200"))
        with ExitStack() as stack:
            app.state.dispatcher = stack.enter_context(Dispatcher(app.state.service, worker_count, queue_capacity))
            if enabled:
                app.state.guest = stack.enter_context(guest_workspace(app.state.service))
            yield

    app = FastAPI(title='VoiceGuard AI', version='0.7.0', lifespan=lifespan,
                  description='Local prototype. Configure X-Audit-Token before submitting trusted instrumented events.')

    @app.middleware('http')
    async def response_security(request, call_next):
        response = await call_next(request)
        if request.url.path.startswith(('/api/', '/guest/')):
            response.headers['Cache-Control'] = 'no-store'
            response.headers['X-Content-Type-Options'] = 'nosniff'
            response.headers['Referrer-Policy'] = 'no-referrer'
        return response

    def require_access(request: Request, supplied: Annotated[str | None, Depends(TOKEN)]):
        expected = request.app.state.token
        if expected is not None and (supplied is None or not secrets.compare_digest(expected.encode(), supplied.encode())):
            raise HTTPException(401, 'UNAUTHORIZED')

    def require_trust(request, calls):
        if request.app.state.token is None and any(c.evidence_mode == 'instrumented' for c in calls):
            raise HTTPException(403, 'TRUSTED_INGEST_TOKEN_REQUIRED')

    def service(request):
        return request.app.state.service

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request, _exc):
        return JSONResponse(status_code=422, content={'detail':'INVALID_REQUEST_PARAMETERS'})

    @app.exception_handler(Overloaded)
    async def overloaded(_request, _exc):
        return JSONResponse(status_code=429, content={'detail':'AUDIT_CAPACITY_EXCEEDED'}, headers={'Retry-After':'1'})

    @app.exception_handler(CallConflict)
    async def conflict(_request, _exc):
        return JSONResponse(status_code=409, content={'detail':'CALL_ID_CONTENT_CONFLICT'})

    @app.exception_handler(sqlite3.Error)
    async def db_error(_request, _exc):
        return JSONResponse(status_code=503, content={'detail':'AUDIT_STORAGE_UNAVAILABLE'})

    @app.exception_handler(Exception)
    async def unexpected(_request, _exc):
        return JSONResponse(status_code=500, content={'detail':'AUDIT_INTERNAL_ERROR'})

    @app.get('/health')
    def health(request: Request):
        service(request).repository.ping()
        ready = service(request).model is not None
        return {'status':'ok' if ready else 'degraded', 'database':'ready', 'semantic_model':'ready' if ready else 'unavailable'}

    example = {'call_id':'DEMO-1','customer_id':'SYNTHETIC','evidence_mode':'transcript_only','events':[
        {'kind':'message','seq':1,'speaker':'customer','text':'Hello'},
        {'kind':'message','seq':2,'speaker':'agent','text':'Hello, how may I assist you today?'}]}
    # Explicit examples because strict parsing is performed before Pydantic (duplicate keys, byte limits).
    @app.post('/api/audit', dependencies=[Depends(require_access)], openapi_extra={'requestBody':{'required':True,'content':{'application/json':{'schema':{'type':'object'},'example':example}}}})
    async def audit(request: Request):
        raw = await read_json(request, MAX_SINGLE_BYTES)
        call = validate_call(raw)
        require_trust(request, [call])
        record = await request.app.state.dispatcher.single_async(call)
        return JSONResponse(status_code=200 if record['reused'] else 201, content=record)

    @app.post('/api/audit/batch', dependencies=[Depends(require_access)], openapi_extra={'requestBody':{'required':True,'content':{'application/json':{'schema':{'type':'array','items':{'type':'object'}},'example':[example]}}}})
    async def batch(request: Request):
        raw = await read_json(request, MAX_BATCH_BYTES)
        if not isinstance(raw, list) or not 1 <= len(raw) <= MAX_BATCH_CALLS:
            raise HTTPException(422, 'BATCH_SIZE_OR_FORMAT_INVALID')
        # Validate every item and trust before any write. Execution is per-call atomic.
        calls = [validate_call(item) for item in raw]
        require_trust(request, calls)
        return await request.app.state.dispatcher.batch_async(calls)

    @app.get('/api/processing/stats', dependencies=[Depends(require_access)])
    def processing_stats(request: Request):
        return request.app.state.dispatcher.snapshot()

    @app.get('/api/audits/{audit_id}', dependencies=[Depends(require_access)])
    def get(request: Request, audit_id: Annotated[int, Path(ge=1, le=2**63-1)]):
        record = service(request).repository.get(audit_id)
        if record is None:
            raise HTTPException(404, 'AUDIT_NOT_FOUND')
        return record

    @app.get('/api/audits', dependencies=[Depends(require_access)])
    def history(request: Request, limit: Annotated[int, Query(ge=1, le=100)]=50,
                after_id: Annotated[int, Query(ge=0, le=2**63-1)]=0,
                status: Status | None=None, policy_id: Policy | None=None):
        return service(request).repository.list(limit=limit, after_id=after_id, status=status, policy_id=policy_id)

    @app.get('/api/dashboard/stats', dependencies=[Depends(require_access)])
    def stats(request: Request):
        return service(request).repository.stats()

    @app.get('/api/policies', dependencies=[Depends(require_access)])
    def policies(request: Request):
        svc = service(request)
        return {'rules':svc.policies.model_dump(mode='json'),
                'semantic':svc.model.config.model_dump(mode='json') if svc.model is not None else None,
                'revision':svc.revision}

    # Only fixed, bundled synthetic fixtures and historical reports are served.
    root = FilePath(__file__).resolve().parent.parent

    @app.get('/api/demo/fixtures', dependencies=[Depends(require_access)])
    def demo_fixtures():
        files = ('sample_calls.jsonl', 'checkpoint05_calls.jsonl')
        return {'scope': 'Bundled synthetic demo data only', 'calls': [
            json.loads(line) for name in files
            for line in (root / 'data' / name).read_text(encoding='utf-8').splitlines() if line.strip()]}

    @app.get('/api/benchmarks', dependencies=[Depends(require_access)])
    def benchmark_reports():
        def load(path):
            return json.loads((root / path).read_text(encoding='utf-8'))
        reports = {'daily_checkpoint04': load('benchmarks/daily_workload.json'),
                'workers_checkpoint05': load('benchmarks/checkpoint05_worker_comparison.json'),
                'evaluation_checkpoint05': load('ml/evaluation.json')}
        for key, path in (('daily_checkpoint07', 'benchmarks/checkpoint07_daily_workload.json'),
                          ('mixed_checkpoint07', 'benchmarks/checkpoint07_mixed_workload.json')):
            if (root / path).is_file():
                reports[key] = load(path)
        return reports

    app.include_router(guest_router(read_json, validate_call, benchmark_reports))

    web_root = root / 'frontend' / 'static'
    if web_root.is_dir():
        app.mount('/ui-assets', StaticFiles(directory=web_root), name='ui-assets')

        @app.get('/', include_in_schema=False)
        def dashboard():
            return FileResponse(web_root / 'index.html', headers={
                'Content-Security-Policy': "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
                'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer',
                'Cache-Control': 'no-store'})

    return app


app = create_app()
