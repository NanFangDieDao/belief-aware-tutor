"""事件总线（DOC-04 2.4）：进程内发布订阅，主题为 turn:{id}、audit:{id}、checkup:{id}。

每个主题保存已发布的事件（带递增的序号）；新订阅者先收到序号大于 after 的历史事件，再收到新事件，
因此断线重连（SSE 的 Last-Event-ID）不丢事件。序号从 base + 1 起，base 取进程启动时的毫秒时间：服务重启后
新进程的序号一定大于浏览器手里的旧序号，重连后能接着收到（第 11 轮 U11-01）。直接由数据库状态给出的结束事件用 base。主题关闭后，轮次保留 10 分钟、任务保留 1 小时再删除。
算法代码在线程池中运行，publish 可以从任意线程调用。
"""
import asyncio
import dataclasses
import threading
import time

RETAIN_S = {'turn': 600.0, 'audit': 3600.0, 'checkup': 3600.0}


@dataclasses.dataclass
class BusEvent:
    seq: int
    type: str
    data: dict


class _Topic:
    def __init__(self):
        self.events: list[BusEvent] = []
        self.subs: set[tuple[asyncio.Queue, asyncio.AbstractEventLoop]] = set()
        self.closed = False


def _deliver(q, loop, item):
    """把事件放进订阅者的队列：在订阅者自己的事件循环上执行，跨线程、跨循环都安全。"""
    try:
        running = asyncio.get_running_loop()
    except RuntimeError:
        running = None
    if running is loop:
        q.put_nowait(item)
    elif not loop.is_closed():
        loop.call_soon_threadsafe(q.put_nowait, item)


class EventBus:
    def __init__(self, loop: asyncio.AbstractEventLoop | None = None, base: int | None = None):
        self.loop = loop
        self.topics: dict[str, _Topic] = {}
        self.gone: set[str] = set()       # 已删除对话的主题：不再接受事件（R8-12）
        self._lock = threading.Lock()
        self.base = int(time.time() * 1000) if base is None else base   # 序号起点（U11-01）：重启后大于旧进程发出的序号

    def bind(self, loop):
        self.loop = loop

    def publish(self, topic: str, type_: str, data: dict | None = None, close: bool = False):
        """线程安全，可从任意线程调用。close=True 表示这是该主题的最后一个事件。"""
        with self._lock:
            if topic in self.gone:
                return
            t = self.topics.setdefault(topic, _Topic())
            if t.closed:
                return
            ev = BusEvent(self.base + len(t.events) + 1, type_, data or {})
            t.events.append(ev)
            t.closed = close
            subs = list(t.subs)
        for q, loop in subs:
            _deliver(q, loop, ev)
            if close:
                _deliver(q, loop, None)
        if close and self.loop is not None and not self.loop.is_closed():
            delay = RETAIN_S.get(topic.split(':')[0], 600.0)
            self.loop.call_soon_threadsafe(self.loop.call_later, delay, self._drop, topic, t)

    def reopen(self, topic: str):
        """续跑的任务重新打开已关闭的主题：保留历史与序号，换一个新对象使先前排定的删除失效。"""
        with self._lock:
            t = self.topics.get(topic)
            if t is not None and t.closed:
                new = _Topic()
                new.events = list(t.events)
                self.topics[topic] = new

    def forget(self, topics):
        """删除对话时立即丢弃这些主题及其历史，之后发往它们的事件一律忽略（R8-12）。正在订阅的连接随之结束。"""
        ended = []
        with self._lock:
            for name in topics:
                self.gone.add(name)
                t = self.topics.pop(name, None)
                if t is not None and not t.closed:
                    t.closed = True
                    ended += list(t.subs)
        for q, loop in ended:
            _deliver(q, loop, None)

    def _drop(self, name, t):
        with self._lock:
            if self.topics.get(name) is t:
                del self.topics[name]

    def history(self, topic: str) -> list[BusEvent]:
        with self._lock:
            t = self.topics.get(topic)
            return list(t.events) if t else []

    async def subscribe(self, topic: str, after: int = 0):
        """异步生成器：先给出序号大于 after 的历史事件，再等待新事件，直到主题关闭。"""
        q: asyncio.Queue = asyncio.Queue()
        sub = (q, asyncio.get_running_loop())
        with self._lock:
            t = self.topics.setdefault(topic, _Topic())
            t.subs.add(sub)
            past, closed = list(t.events), t.closed
        try:
            last = after
            for ev in past:
                if ev.seq > last:
                    last = ev.seq
                    yield ev
            if closed:
                return
            while True:
                ev = await q.get()
                if ev is None:
                    return
                if ev.seq > last:
                    last = ev.seq
                    yield ev
        finally:
            with self._lock:
                t.subs.discard(sub)
