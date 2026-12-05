"""Deterministic saturation, ordering, failure and cancellation regressions."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Event, Lock
from types import SimpleNamespace
import sqlite3
import pytest
from src.dispatcher import Dispatcher, Overloaded
from src.repository import CallConflict


def call(id, content='a'):
    return SimpleNamespace(call_id=id, content=content)


class FakeService:
    def __init__(self):
        self.lock = Lock()
        self.saved = {}

    def audit(self, c):
        with self.lock:
            old = self.saved.get(c.call_id)
            if old is not None and old != c.content:
                raise CallConflict('private value')
            self.saved[c.call_id] = c.content
        return {'reused': old is not None, 'call_id': c.call_id}


def test_same_id_order_preserves_first_input_and_result_order():
    with Dispatcher(FakeService(), workers=4, capacity=10) as pool:
        r = pool.batch([call('A'),call('B'),call('A'),call('A','conflict'),call('C')])
        assert [item['index'] for item in r['items']] == list(range(5))
        assert not r['items'][0]['record']['reused']
        assert r['items'][2]['record']['reused']
        assert r['items'][3]['error'] == 'CALL_ID_CONTENT_CONFLICT'
        assert (r['succeeded'],r['failed']) == (4,1)
        s = pool.snapshot()
        assert s['accepted'] == s['completed'] == 5
        assert s['failed'] == s['reused'] == 1
        assert s['in_flight'] == s['running'] == s['queued'] == 0


def test_overload_is_atomic_across_requests():
    entered, release = Event(), Event()
    class Slow(FakeService):
        def audit(self,c):
            entered.set()
            assert release.wait(5)
            return super().audit(c)
    service = Slow()
    with Dispatcher(service,1,2) as pool, ThreadPoolExecutor(1) as coordinator:
        future = coordinator.submit(pool.batch,[call('A'),call('B')])
        try:
            assert entered.wait(5)
            s=pool.snapshot()
            assert (s['in_flight'],s['running'],s['queued']) == (2,1,1)
            with pytest.raises(Overloaded): pool.run([call('X')])
            assert pool.snapshot()['accepted'] == 2
        finally: release.set()
        assert future.result(5)['succeeded'] == 2
        assert set(service.saved) == {'A','B'}
        assert pool.snapshot()['rejected_requests'] == 1
        assert pool.single(call('X'))['call_id'] == 'X'


def test_failure_isolation_and_slots_released():
    class Fault(FakeService):
        def audit(self,c):
            if c.content == 'db': raise sqlite3.OperationalError('PRIVATE')
            if c.content == 'bad': raise RuntimeError('PRIVATE')
            return super().audit(c)
    with Dispatcher(Fault(),2,4) as pool:
        result=pool.batch([call('1','db'),call('2','bad'),call('1'),call('3')])
        assert [x.get('error') for x in result['items']] == ['AUDIT_STORAGE_UNAVAILABLE','AUDIT_INTERNAL_ERROR',None,None]
        assert 'PRIVATE' not in str(result)
        assert pool.snapshot()['failed']==2 and pool.snapshot()['in_flight']==0
        assert pool.single(call('4'))['call_id']=='4'


def test_independent_calls_run_concurrently():
    entered, release = Event(), Event()
    lock=Lock(); started=[]
    class Slow(FakeService):
        def audit(self,c):
            with lock:
                started.append(c.call_id)
                if len(started)==2: entered.set()
            assert release.wait(5)
            return super().audit(c)
    with Dispatcher(Slow(),2,3) as pool, ThreadPoolExecutor(1) as coordinator:
        f=coordinator.submit(pool.batch,[call('A'),call('B'),call('C')])
        try:
            assert entered.wait(5)
            assert pool.snapshot()['running']==2
        finally: release.set()
        assert f.result(5)['succeeded']==3
        assert pool.snapshot()['peak_running']==2


def test_async_cancel_does_not_cancel_accepted_work():
    entered,release=Event(),Event()
    class Slow(FakeService):
        def audit(self,c):
            entered.set()
            assert release.wait(5)
            return super().audit(c)
    service=Slow()
    async def exercise(pool):
        task=asyncio.create_task(pool.run_async([call('A'),call('B')]))
        try:
            assert await asyncio.to_thread(entered.wait,5)
            task.cancel()
            with pytest.raises(asyncio.CancelledError): await task
            with pytest.raises(Overloaded): await pool.single_async(call('X'))
        finally: release.set()
        await asyncio.to_thread(pool.close)
        # Allow wrap_future callbacks to run before the loop exits.
        await asyncio.sleep(0)
        assert pool.snapshot()['completed']==2 and pool.snapshot()['in_flight']==0
    with Dispatcher(service,1,2) as pool:
        asyncio.run(exercise(pool))
    assert set(service.saved)=={'A','B'}


def test_shutdown_rejects_new_work():
    with Dispatcher(FakeService(),1,1) as pool:
        pool.single(call('A'))
    with pytest.raises(Overloaded): pool.single(call('B'))
    assert pool.snapshot()['closed']


@pytest.mark.parametrize('workers,capacity',[(0,1),(33,100),(2,1),(1,10001)])
def test_config_bounds(workers,capacity):
    with pytest.raises(ValueError): Dispatcher(FakeService(),workers,capacity)
