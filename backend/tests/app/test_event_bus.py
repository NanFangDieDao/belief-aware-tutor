"""事件总线（DOC-04 2.4；TC-010 的补发部分）。"""
import asyncio
import threading

from app.core.event_bus import EventBus


def test_replay_history_then_live_and_resume_after():
    async def main():
        bus = EventBus(asyncio.get_running_loop(), base=0)
        bus.publish('turn:1', 'stage', {'stage': 'run_code'})
        bus.publish('turn:1', 'stage', {'stage': 'checking'})
        got = []

        async def sub(after):
            return [(e.seq, e.type) async for e in bus.subscribe('turn:1', after)]
        t1 = asyncio.create_task(sub(0))
        t2 = asyncio.create_task(sub(2))
        await asyncio.sleep(0.01)
        th = threading.Thread(target=lambda: bus.publish('turn:1', 'final', {'text': 'x'}, close=True))
        th.start()
        th.join()
        got = await asyncio.wait_for(asyncio.gather(t1, t2), 2)
        late = await asyncio.wait_for(sub(1), 2)
        return got, late
    (all_, tail), late = asyncio.run(main())
    assert all_ == [(1, 'stage'), (2, 'stage'), (3, 'final')]
    assert tail == [(3, 'final')]
    assert late == [(2, 'stage'), (3, 'final')]


def test_closed_topic_ignores_further_events():
    async def main():
        bus = EventBus(asyncio.get_running_loop())
        bus.publish('checkup:1', 'done', {}, close=True)
        bus.publish('checkup:1', 'progress', {})
        return [e.type for e in bus.history('checkup:1')]
    assert asyncio.run(main()) == ['done']


def test_seq_after_restart_is_larger_than_before():
    """U11-01：服务重启后新进程的序号大于旧进程发出的，浏览器带旧的 Last-Event-ID 重连也能收到新事件。"""
    import time
    old = EventBus()
    old.publish('lecture:1', 'progress', {'done': 7})
    last = old.history('lecture:1')[-1].seq
    time.sleep(0.002)
    new = EventBus()
    new.publish('lecture:1', 'progress', {'done': 8})

    async def first():
        it = new.subscribe('lecture:1', last).__aiter__()
        return await asyncio.wait_for(it.__anext__(), 1)
    ev = asyncio.run(first())
    assert ev.seq > last and ev.data == {'done': 8} and new.base > old.base
