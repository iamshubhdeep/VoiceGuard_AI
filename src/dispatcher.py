"""Bounded shared thread pool; admission is atomic per request.

Capacity counts calls (running + queued), not batches or futures. Within a batch,
all occurrences of a call ID run in input order. Independent IDs may finish in
any order, but the response preserves input order. Cross-request conflicts are
resolved by the existing transactional repository.
"""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from threading import Lock
from time import perf_counter
import sqlite3
from src.repository import CallConflict


class Overloaded(Exception):
    """No capacity for this entire request; no call in it has been scheduled."""


@dataclass(frozen=True)
class Outcome:
    index: int
    elapsed_ms: float
    queue_ms: float
    record: dict | None = None
    exception: Exception | None = None

    def item(self):
        if self.exception is None:
            return {'index': self.index, 'record': self.record}
        code = ('CALL_ID_CONTENT_CONFLICT' if isinstance(self.exception, CallConflict)
                else 'AUDIT_STORAGE_UNAVAILABLE' if isinstance(self.exception, sqlite3.Error)
                else 'AUDIT_INTERNAL_ERROR')
        return {'index': self.index, 'error': code}


class Dispatcher:
    def __init__(self, service, workers=2, capacity=200):
        if not 1 <= workers <= 32 or not workers <= capacity <= 10000:
            raise ValueError('workers must be 1..32 and capacity must be workers..10000')
        self.service, self.workers, self.capacity = service, workers, capacity
        self._lock = Lock()
        self._executor = ThreadPoolExecutor(max_workers=workers, thread_name_prefix='audit')
        self._closed = False
        self._active = self._running = self._peak_active = self._peak_running = 0
        self._accepted = self._completed = self._failed = self._reused = self._rejected = 0

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.close()

    def close(self):
        # The lock serializes shutdown and batch submission; accepted work drains.
        with self._lock:
            self._closed = True
        self._executor.shutdown(wait=True)

    def snapshot(self):
        with self._lock:
            return {'workers': self.workers, 'capacity': self.capacity,
                    'in_flight': self._active, 'running': self._running,
                    'queued': self._active - self._running,
                    'peak_in_flight': self._peak_active, 'peak_running': self._peak_running,
                    'accepted': self._accepted, 'completed': self._completed,
                    'failed': self._failed, 'reused': self._reused,
                    'rejected_requests': self._rejected, 'closed': self._closed}

    def _group(self, items, admitted):
        outcomes = []
        for index, call in items:
            started = perf_counter()
            with self._lock:
                self._running += 1
                self._peak_running = max(self._peak_running, self._running)
            record = error = None
            try:
                record = self.service.audit(call)
            except Exception as exc:
                error = exc
            finally:
                with self._lock:
                    self._running -= 1
                    self._active -= 1
                    self._completed += 1
                    self._failed += error is not None
                    self._reused += record is not None and record['reused']
            outcomes.append(Outcome(index, (perf_counter()-admitted)*1000,
                                    (started-admitted)*1000, record, error))
        return outcomes

    def submit(self, calls):
        """Reserve and schedule atomically. No retries on overload."""
        calls = list(calls)
        if not calls:
            return []
        groups = {}
        for index, call in enumerate(calls):
            groups.setdefault(call.call_id, []).append((index, call))
        with self._lock:
            if self._closed or len(calls) > self.capacity - self._active:
                self._rejected += 1
                raise Overloaded()
            admitted = perf_counter()
            self._active += len(calls)
            self._accepted += len(calls)
            self._peak_active = max(self._peak_active, self._active)
            futures = [self._executor.submit(self._group, items, admitted) for items in groups.values()]
        return futures

    @staticmethod
    def _ordered(groups):
        return sorted((outcome for group in groups for outcome in group), key=lambda x: x.index)

    def run(self, calls):
        """Blocking coordinator for CLI benchmarks and tests, never a worker."""
        return self._ordered(future.result() for future in self.submit(calls))

    async def run_async(self, calls):
        # Admit on the event loop before waiting, rather than queueing coordinators
        # behind Starlette's threadpool. Shield accepted work against cancellation:
        # otherwise cancelling queued futures would strand their reserved slots.
        futures = self.submit(calls)
        if not futures:
            return []
        groups = await asyncio.shield(asyncio.gather(*(asyncio.wrap_future(f) for f in futures)))
        return self._ordered(groups)

    def single(self, call):
        outcome = self.run([call])[0]
        if outcome.exception is not None:
            raise outcome.exception
        return outcome.record

    async def single_async(self, call):
        outcome = (await self.run_async([call]))[0]
        if outcome.exception is not None:
            raise outcome.exception
        return outcome.record

    @staticmethod
    def batch_response(outcomes):
        return {'items': [o.item() for o in outcomes],
                'succeeded': sum(o.exception is None for o in outcomes),
                'failed': sum(o.exception is not None for o in outcomes)}

    def batch(self, calls):
        return self.batch_response(self.run(calls))

    async def batch_async(self, calls):
        return self.batch_response(await self.run_async(calls))
