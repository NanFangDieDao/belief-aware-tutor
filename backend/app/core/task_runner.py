"""后台任务（DOC-04 2.3，ADR-004）：进程内工作协程 + 持久化任务表。

- 服务启动时把 running 改回 queued，并按（优先级，创建时间）继续领取；每个工作项以唯一键落库，续跑跳过已完成的。
- 每完成一个工作项检查一次暂停与取消标记。单个工作项失败计数并跳过；失败数超过总数 5% 时任务转为 failed，已完成结果保留，可续跑。
- 任务的具体内容由各自的处理器实现（体检、复盘），本模块不含业务逻辑。
"""
import asyncio
import concurrent.futures as cf
import logging
from typing import Protocol

from sqlalchemy import select, update

from app.core.clock import utcnow
from app.core.errors import STATUS, AppError
from app.db.models import Task

log = logging.getLogger('app.task_runner')
FAIL_RATIO = 0.05


class TaskHandler(Protocol):
    kind: str
    parallelism: int                                   # 同一任务内同时执行的工作项数
    progress_every: int                                # 每完成几个工作项推送一次 progress 事件（可省略，默认 1）

    def topic(self, task: Task) -> str: ...            # 事件总线主题，如 checkup:3
    def plan(self, task: Task) -> list: ...            # 全部工作项（含已完成的），每项有 .key
    def done_keys(self, task: Task) -> set: ...        # 已完成工作项的唯一键
    def run_item(self, task: Task, item) -> None: ...  # 在线程池中执行，结果直接落库
    def finalize(self, task: Task) -> dict | None: ... # 全部完成后计算汇总；返回值并入 done 事件


class TaskRunner:
    def __init__(self, db, bus, handlers: dict[str, TaskHandler], workers: dict[str, int], executor: cf.Executor):
        self.db, self.bus, self.handlers, self.workers, self.executor = db, bus, handlers, workers, executor
        self._wake: dict[str, asyncio.Event] = {}
        self._flags: dict[int, str] = {}               # 任务编号 → 'pause' / 'cancel'
        self._coros: list[asyncio.Task] = []

    # ---------------------------------------------------------------- 生命周期
    async def start(self):
        with self.db.tx() as s:
            s.execute(update(Task).where(Task.status == 'running').values(status='queued', updated_at=utcnow()))
        for kind, n in self.workers.items():
            if kind not in self.handlers:
                continue
            self._wake[kind] = asyncio.Event()
            self._wake[kind].set()
            self._coros += [asyncio.create_task(self._worker(kind), name=f'{kind}-worker-{i}') for i in range(n)]

    async def stop(self):
        for c in self._coros:
            c.cancel()
        await asyncio.gather(*self._coros, return_exceptions=True)
        self._coros.clear()

    def notify(self, kind: str):
        """有新任务或任务被续跑时唤醒对应工作协程（线程安全）。"""
        ev = self._wake.get(kind)
        if ev is None:
            return
        try:
            asyncio.get_running_loop()
            ev.set()
        except RuntimeError:
            self.bus.loop.call_soon_threadsafe(ev.set)

    # ---------------------------------------------------------------- 控制
    def _get(self, s, task_id) -> Task:
        t = s.get(Task, task_id)
        if t is None:
            raise AppError('E_NOT_FOUND')
        return t

    def pause(self, task_id: int):
        with self.db.tx() as s:
            t = self._get(s, task_id)
            if t.status == 'queued':
                t.status, t.updated_at = 'paused', utcnow()
            elif t.status == 'running':
                self._flags[task_id] = 'pause'
            else:
                raise AppError('E_TASK_STATE')

    def resume(self, task_id: int):
        with self.db.tx() as s:
            t = self._get(s, task_id)
            if t.status not in ('paused', 'failed'):
                raise AppError('E_TASK_STATE')
            t.status, t.error, t.updated_at, t.finished_at = 'queued', None, utcnow(), None
            kind = t.kind
        self.notify(kind)

    def cancel(self, task_id: int):
        with self.db.tx() as s:
            t = self._get(s, task_id)
            if t.status in ('queued', 'paused', 'failed'):
                t.status, t.updated_at, t.finished_at = 'cancelled', utcnow(), utcnow()
            elif t.status == 'running':
                self._flags[task_id] = 'cancel'
            else:
                raise AppError('E_TASK_STATE')

    # ---------------------------------------------------------------- 执行
    def _claim(self, kind):
        """条件更新领取一个排队任务，避免两个工作协程领到同一个。"""
        with self.db.tx() as s:
            ids = s.scalars(select(Task.id).where(Task.kind == kind, Task.status == 'queued')
                            .order_by(Task.priority, Task.created_at, Task.id).limit(5)).all()
            for tid in ids:
                now = utcnow()
                n = s.execute(update(Task).where(Task.id == tid, Task.status == 'queued')
                              .values(status='running', started_at=now, updated_at=now)).rowcount
                if n:
                    return s.get(Task, tid)
        return None

    async def _worker(self, kind):
        wake = self._wake[kind]
        while True:
            await wake.wait()
            task = self._claim(kind)
            if task is None:
                wake.clear()
                task = self._claim(kind)          # 清标记与新任务到达之间的竞争
                if task is None:
                    continue
            try:
                await self._run(self.handlers[kind], task)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                log.exception('任务 %s 执行出错', task.id)
                code = getattr(e, 'code', None)
                code = code if code in STATUS else 'E_INTERNAL'
                self._finish(task.id, 'failed', code if code != 'E_INTERNAL' else type(e).__name__)
                resumable = getattr(e, 'resumable', True)
                msg = e.message if isinstance(e, AppError) and not resumable else '任务执行出错，已完成的部分保留，可以续跑。'
                self.bus.publish(self.handlers[kind].topic(task), 'failed',
                                 {'code': code, 'message': msg, 'resumable': resumable}, close=True)

    def _set(self, task_id, **values):
        with self.db.tx() as s:
            s.execute(update(Task).where(Task.id == task_id).values(updated_at=utcnow(), **values))

    def _finish(self, task_id, status, error=None):
        self._flags.pop(task_id, None)
        self._set(task_id, status=status, error=error, finished_at=utcnow() if status != 'paused' else None)

    async def _run(self, h: TaskHandler, task: Task):
        loop = asyncio.get_running_loop()
        topic = h.topic(task)
        self.bus.reopen(topic)                         # 失败后续跑：主题已关闭，重新打开以继续推送
        items = await loop.run_in_executor(self.executor, h.plan, task)
        done = await loop.run_in_executor(self.executor, h.done_keys, task)
        todo = [it for it in items if it.key not in done]
        total, n_done, n_fail = len(items), len(items) - len(todo), 0
        self._set(task.id, progress_total=total, progress_done=n_done)
        self.bus.publish(topic, 'progress', {'done': n_done, 'total': total, 'status': 'running'})
        sem = asyncio.Semaphore(max(1, getattr(h, 'parallelism', 1)))
        every = max(1, getattr(h, 'progress_every', 1))
        stop: list[str] = []
        last_code: list[str] = []

        async def one(item):
            nonlocal n_done, n_fail
            async with sem:
                if stop or self._flags.get(task.id):
                    return
                try:
                    await loop.run_in_executor(self.executor, h.run_item, task, item)
                    n_done += 1
                    self._set(task.id, progress_done=n_done)
                    if n_done % every == 0 or n_done == total:
                        self.bus.publish(topic, 'progress', {'done': n_done, 'total': total, 'failed': n_fail})
                except Exception as e:  # noqa: BLE001  单个工作项失败计数并跳过
                    n_fail += 1
                    last_code[:] = [getattr(e, 'code', 'E_INTERNAL')]
                    log.warning('任务 %s 工作项 %s 失败：%s', task.id, item.key, type(e).__name__)
                    self._set(task.id, error=f'{n_fail} 个工作项失败；最近一次：{getattr(e, "code", type(e).__name__)}')
                    if n_fail > FAIL_RATIO * total:
                        stop.append('failed')
                flag = self._flags.get(task.id)
                if flag and not stop:
                    stop.append(flag)

        await asyncio.gather(*(one(it) for it in todo))
        if stop:
            status = {'pause': 'paused', 'cancel': 'cancelled', 'failed': 'failed'}[stop[0]]
            self._finish(task.id, status, None if status != 'failed' else f'失败的工作项超过 {FAIL_RATIO:.0%}，可续跑')
            data = {'done': n_done, 'total': total}
            if status == 'failed':
                code = last_code[0] if last_code and last_code[0] in STATUS else 'E_INTERNAL'
                data |= {'code': code, 'message': f'失败的采样超过 {FAIL_RATIO:.0%}，已完成的结果保留，可以续跑。',
                         'resumable': True}
            self.bus.publish(topic, status, data, close=status != 'paused')
            return
        extra = await loop.run_in_executor(self.executor, h.finalize, task)
        self._finish(task.id, 'done', None if not n_fail else f'{n_fail} 个工作项失败，已跳过')
        self.bus.publish(topic, 'done', {**(extra or {}), 'done': n_done, 'total': total, 'failed_items': n_fail}, close=True)
