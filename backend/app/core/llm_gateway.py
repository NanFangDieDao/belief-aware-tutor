"""模型网关（DOC-04 2.1，ADR-009）：所有模型调用的唯一出口。

- 每个端点（endpoint_key）一个优先级闸门，容量取同一端点下各模型并发上限的最小值；等待队列按（优先级，到达序号）排序。
- 超时、连接错误、429、5xx 重试至多 2 次（退避 1 秒、3 秒）；其他 4xx 不重试。最终失败抛 ModelError。
- 每次调用（含失败）交给 recorder 写一条 llm_call；不记录请求头与密钥，异常信息中不含模型返回的原文。
- 调用场景（用途、优先级、轮次或任务编号、审稿步骤）由调用方用 call_context() 设在当前线程上。
- 学生轮可带整体截止时刻 deadline（U4-04）：排队与每次请求的等待都不超过剩余时间；超时不再重试，
  其他可重试的错误只在剩余时间够用时重试。到时抛 ModelError('timeout')，学生看到“这一轮没有完成”与“重发”。
"""
import contextlib
import dataclasses
import heapq
import itertools
import os
import threading
import time
from collections.abc import Callable
from urllib.parse import urlsplit

import httpx

from app.core.clock import utcnow
from app.core.errors import AppError

CONNECT_TIMEOUT = 10.0
READ_TIMEOUT = {0: 120.0, 1: 300.0, 2: 300.0}
BACKOFF = (1.0, 3.0)

KIND_TO_CODE = {'timeout': 'E_MODEL_TIMEOUT', 'rate_limit': 'E_MODEL_RATE_LIMIT', 'server': 'E_MODEL_UNREACHABLE',
                'client': 'E_MODEL_UNREACHABLE', 'key_missing': 'E_KEY_ENV_MISSING'}


class ModelError(Exception):
    """kind：timeout / rate_limit / server / client / key_missing。"""

    def __init__(self, kind: str, model: str, status: int | None = None):
        super().__init__(f'{model}：模型调用失败（{kind}{"" if status is None else f"，HTTP {status}"}）')
        self.kind = kind
        self.status = status
        self.code = KIND_TO_CODE[kind]


@dataclasses.dataclass
class ModelSpec:
    model_id: int
    name: str
    base_url: str
    model: str
    api_key_env: str | None = None
    endpoint_key: str = ''
    max_concurrency: int = 4
    params: dict = dataclasses.field(default_factory=dict)   # temperature、max_tokens、extra_body、timeout

    def __post_init__(self):
        self.endpoint_key = self.endpoint_key or default_endpoint_key(self.base_url)


def default_endpoint_key(base_url: str) -> str:
    u = urlsplit(base_url)
    return f'{u.hostname}:{u.port or (443 if u.scheme == "https" else 80)}'


@dataclasses.dataclass
class CallContext:
    purpose: str
    priority: int = 0
    turn_id: int | None = None
    task_id: int | None = None
    step: str | None = None
    deadline: float | None = None       # time.monotonic() 的截止时刻；None 表示不限（后台任务）


_ctx = threading.local()


@contextlib.contextmanager
def call_context(purpose, priority=0, turn_id=None, task_id=None, step=None, deadline=None):
    prev = getattr(_ctx, 'value', None)
    _ctx.value = CallContext(purpose, priority, turn_id, task_id, step, deadline)
    try:
        yield _ctx.value
    finally:
        _ctx.value = prev


@contextlib.contextmanager
def call_step(step):
    """在当前场景内临时标注审稿步骤。"""
    cur = current_context()
    with call_context(cur.purpose, cur.priority, cur.turn_id, cur.task_id, step, cur.deadline):
        yield


def current_context() -> CallContext:
    c = getattr(_ctx, 'value', None)
    if c is None:
        raise RuntimeError('模型调用缺少调用场景（call_context）')
    return c


class PriorityGate:
    """容量为 capacity 的闸门；等待者按（优先级，到达序号）放行，优先级数字小者先。"""

    def __init__(self, capacity: int):
        self.capacity = max(1, capacity)
        self.in_use = 0
        self._cv = threading.Condition()
        self._heap: list[tuple[int, int]] = []
        self._seq = itertools.count()

    def acquire(self, priority: int, deadline: float | None = None) -> float:
        """排队取得一个位置；到了 deadline 仍未轮到时退出队列并抛 TimeoutError。"""
        t0 = time.monotonic()
        with self._cv:
            me = (priority, next(self._seq))
            heapq.heappush(self._heap, me)
            while not (self.in_use < self.capacity and self._heap[0] == me):
                left = None if deadline is None else deadline - time.monotonic()
                if left is not None and left <= 0:
                    self._heap.remove(me)
                    heapq.heapify(self._heap)
                    self._cv.notify_all()
                    raise TimeoutError
                self._cv.wait(left)
            heapq.heappop(self._heap)
            self.in_use += 1
            self._cv.notify_all()
        return time.monotonic() - t0

    def release(self):
        with self._cv:
            self.in_use -= 1
            self._cv.notify_all()

    def resize(self, capacity: int):
        with self._cv:
            self.capacity = max(1, capacity)
            self._cv.notify_all()


class LLMGateway:
    def __init__(self, recorder: Callable[[dict], int | None] | None = None, transport: httpx.BaseTransport | None = None,
                 sleep: Callable[[float], None] = time.sleep, environ=os.environ):
        self.recorder = recorder or (lambda _row: None)
        self.cancelled: Callable[[int | None, int | None], bool] = lambda _turn, _task: False   # 所属对话已删除（N8-03）
        self.sleep = sleep
        self.environ = environ
        self._client = httpx.Client(transport=transport, trust_env=transport is None)
        self._gates: dict[str, PriorityGate] = {}
        self._caps: dict[str, dict[int, int]] = {}
        self._specs: dict[int, ModelSpec] = {}
        self._lock = threading.Lock()
        self.last_call_id = threading.local()

    # ---------------------------------------------------------------- 登记
    def register(self, spec: ModelSpec):
        """登记或更新模型；同一端点的闸门容量取各模型并发上限的最小值。"""
        with self._lock:
            old = self._specs.get(spec.model_id)
            if old and old.endpoint_key != spec.endpoint_key:
                self._caps[old.endpoint_key].pop(spec.model_id, None)
            self._specs[spec.model_id] = spec
            caps = self._caps.setdefault(spec.endpoint_key, {})
            caps[spec.model_id] = spec.max_concurrency
            cap = min(caps.values())
            if spec.endpoint_key in self._gates:
                self._gates[spec.endpoint_key].resize(cap)
            else:
                self._gates[spec.endpoint_key] = PriorityGate(cap)

    def spec(self, model_id: int) -> ModelSpec:
        return self._specs[model_id]

    def gate(self, endpoint_key: str) -> PriorityGate:
        return self._gates[endpoint_key]

    # ---------------------------------------------------------------- 调用
    def chat_cfg(self, cfg: dict, messages: list[dict]):
        """定版代码的调用形式 chat(cfg, messages)：cfg 含 model_id，其中的解码参数覆盖登记的默认参数。"""
        spec = self.spec(cfg['model_id'])
        params = {**spec.params, **{k: cfg[k] for k in ('temperature', 'max_tokens', 'timeout') if k in cfg}}
        if 'extra_body' in cfg:
            params['extra_body'] = {**spec.params.get('extra_body', {}), **cfg['extra_body']}
        return self.chat(dataclasses.replace(spec, params=params), messages)

    def chat(self, spec: ModelSpec, messages: list[dict]):
        ctx = current_context()
        if self.cancelled(ctx.turn_id, ctx.task_id):     # 对话已被删除（N8-03）：不再发出请求
            raise AppError('E_INTERRUPTED')
        if spec.endpoint_key not in self._gates:
            self.register(spec)
        row = {'purpose': ctx.purpose, 'step': ctx.step, 'model_id': spec.model_id, 'turn_id': ctx.turn_id,
               'task_id': ctx.task_id, 'priority': ctx.priority, 'retries': 0, 'ok': 0, 'error_kind': None,
               'prompt_tokens': None, 'completion_tokens': None, 'created_at': utcnow()}
        gate = self._gates[spec.endpoint_key]
        try:
            row['queued_ms'] = int(gate.acquire(ctx.priority, ctx.deadline) * 1000)
        except TimeoutError:
            row.update(error_kind='timeout', latency_ms=0, queued_ms=0)
            self.last_call_id.value = self.recorder(row)
            raise ModelError('timeout', spec.name) from None
        t0 = time.monotonic()
        try:
            data = self._send(spec, messages, ctx.priority, row)
            usage = data.get('usage') or {}
            row.update(ok=1, prompt_tokens=usage.get('prompt_tokens'), completion_tokens=usage.get('completion_tokens'))
            return data, time.monotonic() - t0
        except ModelError as e:
            row['error_kind'] = 'client' if e.kind == 'key_missing' else e.kind
            raise
        finally:
            gate.release()
            row['latency_ms'] = int((time.monotonic() - t0) * 1000)
            self.last_call_id.value = self.recorder(row)

    def embed(self, spec: ModelSpec, texts: list[str]) -> list[list[float]]:
        """OpenAI 兼容的 /embeddings 接口（变更 C-017，讲义片段与查询的向量）。调用同样经闸门并记录。"""
        ctx = current_context()
        if self.cancelled(ctx.turn_id, ctx.task_id):
            raise AppError('E_INTERRUPTED')
        if spec.endpoint_key not in self._gates:
            self.register(spec)
        row = {'purpose': ctx.purpose, 'step': ctx.step, 'model_id': spec.model_id, 'turn_id': ctx.turn_id,
               'task_id': ctx.task_id, 'priority': ctx.priority, 'retries': 0, 'ok': 0, 'error_kind': None,
               'prompt_tokens': None, 'completion_tokens': None, 'created_at': utcnow()}
        gate = self._gates[spec.endpoint_key]
        try:
            row['queued_ms'] = int(gate.acquire(ctx.priority, ctx.deadline) * 1000)
        except TimeoutError:
            row.update(error_kind='timeout', latency_ms=0, queued_ms=0)
            self.last_call_id.value = self.recorder(row)
            raise ModelError('timeout', spec.name) from None
        t0 = time.monotonic()
        try:
            data = self._post(spec, '/embeddings', {'model': spec.model, 'input': texts}, ctx.priority, row)
            items = sorted(data.get('data') or [], key=lambda d: d.get('index', 0))
            if len(items) != len(texts):
                raise ModelError('server', spec.name)
            row.update(ok=1, prompt_tokens=(data.get('usage') or {}).get('prompt_tokens'))
            return [d['embedding'] for d in items]
        except ModelError as e:
            row['error_kind'] = 'client' if e.kind == 'key_missing' else e.kind
            raise
        finally:
            gate.release()
            row['latency_ms'] = int((time.monotonic() - t0) * 1000)
            self.last_call_id.value = self.recorder(row)

    def _send(self, spec, messages, priority, row):
        p = spec.params
        body = {'model': spec.model, 'messages': messages, 'temperature': p.get('temperature', 0.7),
                'max_tokens': p.get('max_tokens', 8192), **p.get('extra_body', {})}
        return self._post(spec, '/chat/completions', body, priority, row)

    def _post(self, spec, path, body, priority, row):
        p = spec.params
        key = 'ollama'
        if spec.api_key_env:
            key = self.environ.get(spec.api_key_env, '')
            if not key:
                raise ModelError('key_missing', spec.name)
        read = p.get('timeout', READ_TIMEOUT.get(priority, 300.0))
        deadline = getattr(getattr(_ctx, 'value', None), 'deadline', None)
        url = spec.base_url.rstrip('/') + path
        for attempt in range(len(BACKOFF) + 1):
            kind, status = None, None
            left = None if deadline is None else deadline - time.monotonic()
            if left is not None and left <= 0.5:
                raise ModelError('timeout', spec.name)
            t = read if left is None else min(read, left)
            timeout = httpx.Timeout(t, connect=min(CONNECT_TIMEOUT, t))
            try:
                r = self._client.post(url, json=body, timeout=timeout, headers={'Authorization': f'Bearer {key}'})
                status = r.status_code
                if status < 400:
                    try:
                        return r.json()
                    except ValueError:
                        kind = 'server'
                elif status == 429:
                    kind = 'rate_limit'
                elif status >= 500:
                    kind = 'server'
                else:
                    raise ModelError('client', spec.name, status)
            except httpx.TimeoutException:
                kind = 'timeout'
            except httpx.TransportError:
                kind = 'server'
            if attempt == len(BACKOFF):
                raise ModelError(kind, spec.name, status)
            if deadline is not None and (kind == 'timeout' or deadline - time.monotonic() < BACKOFF[attempt] + 5):
                raise ModelError(kind, spec.name, status)       # 学生轮：超时不重试，剩余时间不够也不重试（U4-04）
            row['retries'] += 1
            self.sleep(BACKOFF[attempt])
        raise AssertionError('unreachable')

    def close(self):
        self._client.close()
