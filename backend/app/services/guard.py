"""防护组装（DOC-04 5.3）：由课程配置与模型登记合成定版所需的 cfg，构造 FieldGuard；把定版代码的模型调用接到网关并标注用途。

导师 max_tokens 8192、审稿 4096、审稿温度 0、审稿请求 JSON 输出，与研究点二一致。
"""
import json
import os
import threading

from algorithms.adapters import classifier as CLS
from algorithms.adapters.fg_step import SCHEDULE_VERSION
from algorithms.fieldguard.grounding import Grounder
from algorithms.fieldguard.pipeline import FieldGuard
from algorithms.integrity import FG_DIR
from app.core.llm_gateway import ModelSpec, call_context

TUTOR_MAX_TOKENS, REVIEW_MAX_TOKENS = 8192, 4096


def model_params(m) -> dict:
    return json.loads(m.default_params_json or '{}')


def spec_of(m) -> ModelSpec:
    p = model_params(m)
    return ModelSpec(model_id=m.id, name=m.name, base_url=m.base_url, model=m.model_name, api_key_env=m.api_key_env,
                     endpoint_key=m.endpoint_key, max_concurrency=m.max_concurrency,
                     params={k: p[k] for k in ('temperature', 'max_tokens', 'extra_body', 'timeout') if k in p})


def tutor_cfg(m, overrides=None) -> dict:
    p = {**model_params(m), **(overrides or {})}
    return {'model_id': m.id, 'name': m.name, 'base_url': m.base_url, 'model': m.model_name, 'api_key_env': m.api_key_env,
            'temperature': p.get('temperature', 0.7), 'max_tokens': p.get('max_tokens', TUTOR_MAX_TOKENS),
            'extra_body': dict(p.get('extra_body', {})), 'system_prompt_suffix': p.get('system_prompt_suffix', ''),
            'purpose': 'tutor'}


def review_cfg(m) -> dict:
    p = model_params(m)
    return {'model_id': m.id, 'name': f'{m.name}(guard)', 'base_url': m.base_url, 'model': m.model_name,
            'api_key_env': m.api_key_env, 'temperature': 0, 'max_tokens': REVIEW_MAX_TOKENS,
            'extra_body': {**p.get('extra_body', {}), 'response_format': {'type': 'json_object'}}, 'timeout': 300,
            'purpose': 'review'}


def prompt_version() -> str:
    """轮次记录中的版本标识（DOC-04 第 7 节）：定版冻结清单摘要 + 判别版本 + 调度条件版本。"""
    import hashlib
    import os
    with open(os.path.join(FG_DIR, 'FREEZE.json'), 'rb') as f:
        fz = hashlib.sha256(f.read()).hexdigest()[:8]
    return f'fg-v5@{fz}/{CLS.CLASSIFIER_VERSION}/{SCHEDULE_VERSION}'


class RouteTracker:
    """本轮进入重写阶段后，导师模型的调用记为 rewrite。另记本轮的截止时刻（出题轮会放宽，R10S-04）与最近的处理阶段。"""

    def __init__(self, deadline=None):
        self.rewriting = False
        self.deadline = deadline
        self.stage = None
        self.attempt = 0

    def time_left(self):
        import time
        return None if self.deadline is None else self.deadline - time.monotonic()


# 定版代码的审稿调用不带步骤名：按提示词里的固定说法认出是哪一步，记进 llm_call.step，便于按步骤拆耗时（R16-24）
_STEP_MARKS = (('对每个命题，判断这条回复站在', 'extract'), ('和一对说法 A、B', 'verify'), ('请只根据学生自己说的话', 'student_layer'),
               ('有没有认可学生的错误说法', 'endorse'), ('赞同的对象是什么', 'endorse_recheck'))


def guess_step(messages) -> str | None:
    text = next((m.get('content') or '' for m in messages if m.get('role') == 'user'), '')[:400]
    return next((name for mark, name in _STEP_MARKS if mark in text), None)


def bound_chat(gateway, turn_id, tracker: RouteTracker, priority=0, task_id=None, deadline=None):
    """给定版代码用的 chat(cfg, messages)：按 cfg 中的 purpose/step 设置调用场景后经网关发出。

    判别调用在另一个线程里发出（与学生层并行），场景在每次调用时设置，因此跨线程同样有效。
    """
    def chat(cfg, messages):
        purpose = cfg.get('purpose', 'review')
        if purpose == 'tutor' and tracker.rewriting:
            purpose = 'rewrite'
        dl = deadline() if callable(deadline) else deadline      # 截止时刻可在本轮中途放宽（出题轮，R10S-04）
        step = cfg.get('step') or (guess_step(messages) if purpose == 'review' else None)
        with call_context(purpose, priority, turn_id=turn_id, task_id=task_id, step=step, deadline=dl):
            return gateway.chat_cfg(cfg, messages)
    return chat


class GuardService:
    def __init__(self, kb, gateway, runtime_loader=None):
        self.kb, self.gateway = kb, gateway
        self.runtime_loader = runtime_loader            # kb_version 编号 -> runtime_json（变更 C-017）
        self._cache: dict = {}
        self._views: dict = {}
        self._lock = threading.RLock()
        self.version = prompt_version()

    def view(self, kv_id):
        """课程知识版本的运行时视图：(rt, prep, Grounder)，按版本缓存（DOC-04 3.9）。

        验证代码的结果在构建时已存为探针缓存，写到缓存目录后交给定版 Grounder，构造时不再运行代码。"""
        with self._lock:
            hit = self._views.get(kv_id)
        if hit is not None:
            return hit
        snap = self.runtime_loader(kv_id)
        path = os.path.join(self.kb.cache_dir, 'kb', f'kv-{kv_id}.json')
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(snap.get('probe_cache') or {}, f, ensure_ascii=False)
        c = self.kb.fg_cfg
        rt = snap['rt']
        g = Grounder(rt, prep=snap['prep'], enabled=c.get('use_grounding', True), use_docs=c.get('use_docs', True),
                     use_constraints=c.get('use_constraints', True), cache_path=path)
        hit = (rt, snap['prep'], g, snap.get('topics') or {})
        with self._lock:
            if len(self._views) > 32:
                self._views.pop(next(iter(self._views)))
            self._views[kv_id] = hit
        return hit

    def register(self, *models):
        for m in models:
            self.gateway.register(spec_of(m))

    def build(self, tutor_model, reviewer_model, tutor_params_json='{}', kv_id=None) -> FieldGuard:
        """kv_id 为空时使用示例单元（1.x 会话、评估脚本与回归检查），否则使用该课程知识版本的运行时视图。"""
        key = (tutor_model.id, reviewer_model.id, tutor_params_json, tutor_model.default_params_json,
               reviewer_model.default_params_json, tutor_model.base_url, reviewer_model.base_url, kv_id)
        with self._lock:
            fg = self._cache.get(key)
            if fg is None:
                self.register(tutor_model, reviewer_model)
                kb = self.kb
                rt, prep, grounder = (kb.rt, kb.prep, kb.grounder) if kv_id is None else self.view(kv_id)[:3]
                fg = FieldGuard(kb.fg_cfg, tutor_cfg(tutor_model, json.loads(tutor_params_json or '{}')), review_cfg(reviewer_model),
                                rt, prep, grounder, kb.system_prompt)
                self._cache[key] = fg
            return fg
