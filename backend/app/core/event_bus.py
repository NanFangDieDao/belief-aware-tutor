"""事件总线（DOC-04 2.4）：进程内发布订阅，主题为 turn:{id}、audit:{id}、checkup:{id}。

每个主题保存已发布的事件（带从 1 开始的序号）；新订阅者先收到序号大于 after 的历史事件，再收到新事件，
因此断线重连（SSE 的 Last-Event-ID）不丢事件。主题关闭后，轮次保留 10 分钟、任务保留 1 小时再删除。
算法代码在线程池中运行，publish 可以从任意线程调用。
"""
import asyncio
import dataclasses
import threading

RETAIN_S = {'turn': 600.0, 'audit': 3600.0, 'checkup': 3600.0}


@dataclasses.dataclass
class BusEvent:
    seq: int
    type: str
    data: dict


class _Topic:
    def __init__(self):
        self.events: list[BusEvent] = []
        self.queues: set[asyncio.Queue] = set()
        self.closed = False


class EventBus:
    def __init__(self, loop: asyncio.AbstractEventLoop | None = None):
        self.loop = loop
        self.topics: dict[str, _Topic] = {}
        self._lock = threading.Lock()

    def bind(self, loop):
        self.loop = loop

    def _topic(self, name) -> _Topic:
        with self._lock:
            return self.topics.setdefault(name, _Topic())

    def publish(self, topic: str, type_: str, data: dict | None = None, close: bool = False):
        """线程安全。close=True 表示这是该主题的最后一个事件。"""
        if self.loop is None:
            raise RuntimeError('事件总线尚未绑定事件循环')
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is self.loop:
            self._publish(topic, type_, data or {}, close)
        else:
            self.loop.call_soon_threadsafe(self._publish, topic, type_, data or {}, close)

    def _publish(self, topic, type_, data, close):
        t = self._topic(topic)
        if t.closed:
            return
        ev = BusEvent(len(t.events) + 1, type_, data)
        t.events.append(ev)
        for q in t.queues:
            q.put_nowait(ev)
        if close:
            t.closed = True
            for q in t.queues:
                q.put_nowait(None)
            self.loop.call_later(RETAIN_S.get(topic.split(':')[0], 600.0), self._drop, topic, t)

    def _drop(self, name, t):
        with self._lock:
            if self.topics.get(name) is t:
                del self.topics[name]

    def history(self, topic: str) -> list[BusEvent]:
        t = self.topics.get(topic)
        return list(t.events) if t else []

    async def subscribe(self, topic: str, after: int = 0):
        """异步生成器：先给出序号大于 after 的历史事件，再等待新事件，直到主题关闭。"""
        t = self._topic(topic)
        q: asyncio.Queue = asyncio.Queue()
        t.queues.add(q)
        try:
            last = after
            for ev in list(t.events):
                if ev.seq > last:
                    last = ev.seq
                    yield ev
            if t.closed:
                return
            while True:
                ev = await q.get()
                if ev is None:
                    return
                if ev.seq > last:
                    last = ev.seq
                    yield ev
        finally:
            t.queues.discard(q)
