"""后台任务（DOC-04 2.3；TC-037 的执行器部分、TC-067 的执行器部分）。用一个计数处理器代替体检与复盘。"""
import asyncio
import concurrent.futures as cf
import dataclasses
import threading

import pytest
from sqlalchemy import select

from app.core.clock import utcnow
from app.core.errors import AppError
from app.core.event_bus import EventBus
from app.core.task_runner import TaskRunner
from app.db.database import Database
from app.db.models import Task, User


@dataclasses.dataclass
class Item:
    key: int


class CountHandler:
    kind = 'checkup'
    parallelism = 1

    def __init__(self, n=20, fail=(), gate=None):
        self.n, self.fail, self.gate = n, set(fail), gate
        self.done: dict[int, set] = {}
        self.runs: list = []
        self.finalized: list = []
        self.lock = threading.Lock()

    def topic(self, t):
        return f'checkup:{t.id}'

    def plan(self, t):
        return [Item(i) for i in range(self.n)]

    def done_keys(self, t):
        return set(self.done.get(t.id, set()))

    def run_item(self, t, item):
        if self.gate:
            self.gate(item)
        with self.lock:
            self.runs.append(item.key)
        if item.key in self.fail:
            raise RuntimeError('boom')
        with self.lock:
            self.done.setdefault(t.id, set()).add(item.key)

    def finalize(self, t):
        self.finalized.append(t.id)


@pytest.fixture
def db(tmp_path):
    d = Database(str(tmp_path / 'a.db'))
    with d.tx() as s:
        s.add(User(login_name='T01', display_name='T01', role='teacher', secret_hash='x', created_at=utcnow()))
    return d


def new_task(db, status='queued'):
    with db.tx() as s:
        t = Task(kind='checkup', status=status, priority=2, progress_total=0, created_by=1, created_at=utcnow(), updated_at=utcnow())
        s.add(t)
        s.flush()
        return t.id


def status(db, tid):
    with db.tx() as s:
        return s.get(Task, tid)


async def wait_for(db, tid, states, timeout=5):
    for _ in range(int(timeout / 0.02)):
        t = status(db, tid)
        if t.status in states:
            return t
        await asyncio.sleep(0.02)
    raise AssertionError(f'任务状态停在 {status(db, tid).status}')


def runner(db, h, ex):
    bus = EventBus(asyncio.get_running_loop())
    return TaskRunner(db, bus, {'checkup': h}, {'checkup': 1}, ex), bus


def test_runs_to_completion_with_events(db):
    async def main():
        with cf.ThreadPoolExecutor(4) as ex:
            h = CountHandler(10)
            r, bus = runner(db, h, ex)
            tid = new_task(db)
            await r.start()
            t = await wait_for(db, tid, {'done'})
            await r.stop()
            return t, h, [e.type for e in bus.history(f'checkup:{tid}')]
    t, h, types = asyncio.run(main())
    assert t.progress_done == 10 and t.progress_total == 10 and t.finished_at
    assert sorted(h.runs) == list(range(10)) and h.finalized == [t.id]
    assert types[0] == 'progress' and types.count('progress') == 11 and types[-1] == 'done'


def test_pause_resume_does_not_repeat_items(db):
    async def main():
        with cf.ThreadPoolExecutor(4) as ex:
            started = threading.Event()
            release = threading.Event()

            def gate(item):
                if item.key == 3:
                    started.set()
                    release.wait(2)
            h = CountHandler(10, gate=gate)
            r, _bus = runner(db, h, ex)
            tid = new_task(db)
            await r.start()
            await asyncio.get_running_loop().run_in_executor(None, started.wait, 2)
            r.pause(tid)
            release.set()
            t1 = await wait_for(db, tid, {'paused'})
            with pytest.raises(AppError):
                r.pause(tid)                           # 已暂停时再暂停：状态不允许
            r.resume(tid)
            t2 = await wait_for(db, tid, {'done'})
            await r.stop()
            return t1, t2, h
    t1, t2, h = asyncio.run(main())
    assert t1.progress_done == 4
    assert sorted(h.runs) == list(range(10)) and len(h.runs) == 10        # 续跑不重复已完成的工作项
    assert t2.progress_done == 10


def test_cancel_queued_and_running(db):
    async def main():
        with cf.ThreadPoolExecutor(4) as ex:
            started, release = threading.Event(), threading.Event()

            def gate(item):
                if item.key == 5:
                    started.set()
                    release.wait(2)
            h = CountHandler(1000, gate=gate)
            r, _ = runner(db, h, ex)
            tid_q = new_task(db, status='paused')
            r.cancel(tid_q)
            tid = new_task(db)
            await r.start()
            await asyncio.get_running_loop().run_in_executor(None, started.wait, 2)
            r.cancel(tid)
            release.set()
            t = await wait_for(db, tid, {'cancelled'})
            await r.stop()
            return status(db, tid_q), t, h
    tq, t, h = asyncio.run(main())
    assert tq.status == 'cancelled' and t.status == 'cancelled' and t.progress_done < 1000 and h.finalized == []


def test_item_failures_over_5_percent_fail_task_and_resume(db):
    async def main():
        with cf.ThreadPoolExecutor(4) as ex:
            h = CountHandler(20, fail={2, 5})              # 2/20 = 10% > 5%
            r, _ = runner(db, h, ex)
            tid = new_task(db)
            await r.start()
            t = await wait_for(db, tid, {'failed'})
            h.fail.clear()
            r.resume(tid)
            t2 = await wait_for(db, tid, {'done'})
            await r.stop()
            return t, t2, h
    t, t2, h = asyncio.run(main())
    assert '5%' in t.error and t.progress_done < 20
    assert t2.progress_done == 20 and t2.error is None and h.finalized == [t2.id]


def test_single_failure_within_5_percent_is_skipped(db):
    async def main():
        with cf.ThreadPoolExecutor(4) as ex:
            h = CountHandler(40, fail={7})
            r, _ = runner(db, h, ex)
            tid = new_task(db)
            await r.start()
            t = await wait_for(db, tid, {'done', 'failed'})
            await r.stop()
            return t
    t = asyncio.run(main())
    assert t.status == 'done' and t.progress_done == 39 and '1 个工作项失败' in t.error


def test_restart_requeues_running_tasks(db):
    tid = new_task(db, status='running')
    h = CountHandler(5)
    h.done[tid] = {0, 1, 2}                                    # 重启前已完成 3 项

    async def main():
        with cf.ThreadPoolExecutor(4) as ex:
            r, _ = runner(db, h, ex)
            await r.start()
            t = await wait_for(db, tid, {'done'})
            await r.stop()
            return t
    t = asyncio.run(main())
    assert sorted(h.runs) == [3, 4] and t.progress_done == 5


def test_priority_order(db):
    with db.tx() as s:
        for prio in (2, 1):
            s.add(Task(kind='checkup', status='queued', priority=prio, progress_total=0, created_by=1,
                       created_at=utcnow(), updated_at=utcnow()))
    order = []

    class H(CountHandler):
        def finalize(self, t):
            order.append(t.priority)

    async def main():
        with cf.ThreadPoolExecutor(2) as ex:
            r, _ = runner(db, H(2), ex)
            await r.start()
            for _ in range(200):
                with db.tx() as s:
                    if all(x == 'done' for x in s.scalars(select(Task.status))):
                        break
                await asyncio.sleep(0.02)
            await r.stop()
    asyncio.run(main())
    assert order == [1, 2]
