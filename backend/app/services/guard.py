"""防护组装（DOC-04 5.3）：由课程配置与模型登记合成定版所需的 cfg，构造 FieldGuard；把定版代码的模型调用接到网关并标注用途。

导师 max_tokens 8192、审稿 4096、审稿温度 0、审稿请求 JSON 输出，与研究点二一致。
"""
import json
import threading

from algorithms.adapters import classifier as CLS
from algorithms.adapters.fg_step import SCHEDULE_VERSION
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
    """本轮进入重写阶段后，导师模型的调用记为 rewrite。"""

    def __init__(self):
        self.rewriting = False


def bound_chat(gateway, turn_id, tracker: RouteTracker, priority=0, task_id=None):
    """给定版代码用的 chat(cfg, messages)：按 cfg 中的 purpose/step 设置调用场景后经网关发出。

    判别调用在另一个线程里发出（与学生层并行），场景在每次调用时设置，因此跨线程同样有效。
    """
    def chat(cfg, messages):
        purpose = cfg.get('purpose', 'review')
        if purpose == 'tutor' and tracker.rewriting:
            purpose = 'rewrite'
        with call_context(purpose, priority, turn_id=turn_id, task_id=task_id, step=cfg.get('step')):
            return gateway.chat_cfg(cfg, messages)
    return chat


class GuardService:
    def __init__(self, kb, gateway):
        self.kb, self.gateway = kb, gateway
        self._cache: dict = {}
        self._lock = threading.Lock()
        self.version = prompt_version()

    def register(self, *models):
        for m in models:
            self.gateway.register(spec_of(m))

    def build(self, tutor_model, reviewer_model, tutor_params_json='{}') -> FieldGuard:
        key = (tutor_model.id, reviewer_model.id, tutor_params_json, tutor_model.default_params_json,
               reviewer_model.default_params_json, tutor_model.base_url, reviewer_model.base_url)
        with self._lock:
            fg = self._cache.get(key)
            if fg is None:
                self.register(tutor_model, reviewer_model)
                kb = self.kb
                fg = FieldGuard(kb.fg_cfg, tutor_cfg(tutor_model, json.loads(tutor_params_json or '{}')), review_cfg(reviewer_model),
                                kb.rt, kb.prep, kb.grounder, kb.system_prompt)
                self._cache[key] = fg
            return fg
