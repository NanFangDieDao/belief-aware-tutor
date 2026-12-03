"""定版代码经适配模块 llm.chat 调到模型网关（DOC-04 2.1 衔接部分），并写入调用记录（TC-061）。"""
import yaml
from sqlalchemy import select

import algorithms
from app.core.clock import utcnow
from app.core.llm_gateway import ModelSpec, call_context
from app.db.models import LLMCall, Model


def test_shim_routes_through_gateway(container, mock_api):
    with open(mock_api, encoding='utf-8') as f:
        base = yaml.safe_load(f)['defaults']['base_url']
    with container.db.tx() as s:
        m = Model(name='mock-tutor', base_url=base, model_name='mock-tutor', endpoint_key='local', source='local',
                  created_at=utcnow())
        s.add(m)
        s.flush()
        mid = m.id
    container.gateway.register(ModelSpec(mid, 'mock-tutor', base, 'mock-tutor', max_concurrency=1, params={'max_tokens': 64}))
    with algorithms.llm_shim.use(container.gateway.chat_cfg), call_context('tutor', turn_id=None):
        data, latency = algorithms.llm_shim.chat({'model_id': mid, 'temperature': 0.7}, [{'role': 'user', 'content': '你好'}])
    assert data['choices'][0]['message']['content'] and latency >= 0
    with container.db.tx() as s:
        rows = s.scalars(select(LLMCall)).all()
        assert len(rows) == 1 and rows[0].purpose == 'tutor' and rows[0].ok == 1 and rows[0].model_id == mid
