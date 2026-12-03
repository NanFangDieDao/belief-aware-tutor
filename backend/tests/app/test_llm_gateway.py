"""模型网关（DOC-04 2.1；TC-061、TC-055 部分、TC-047 的闸门部分）。"""
import json
import threading
import time

import httpx
import pytest

from app.core.llm_gateway import LLMGateway, ModelError, ModelSpec, PriorityGate, call_context, default_endpoint_key

OK = {'choices': [{'message': {'content': 'OK'}, 'finish_reason': 'stop'}], 'usage': {'prompt_tokens': 7, 'completion_tokens': 2}}


def gw(handler, rows=None, environ=None):
    rows = [] if rows is None else rows
    sleeps = []
    g = LLMGateway(recorder=lambda r: rows.append(r) or len(rows), transport=httpx.MockTransport(handler),
                   sleep=sleeps.append, environ=environ if environ is not None else {'KEY_ENV': 'sk-secret-123'})
    g.sleeps = sleeps
    return g, rows


def spec(**kw):
    return ModelSpec(**{'model_id': 1, 'name': 'm', 'base_url': 'http://x:9/v1', 'model': 'mm', 'api_key_env': 'KEY_ENV',
                        'params': {'temperature': 0.0, 'max_tokens': 100, 'extra_body': {'enable_thinking': False}}, **kw})


def test_success_records_call_and_sends_params():
    seen = {}

    def handler(req):
        seen['body'] = json.loads(req.content)
        seen['auth'] = req.headers['authorization']
        seen['url'] = str(req.url)
        return httpx.Response(200, json=OK)
    g, rows = gw(handler)
    with call_context('review', priority=0, turn_id=5, step='extract'):
        data, lat = g.chat(spec(), [{'role': 'user', 'content': 'hi'}])
    assert data['choices'][0]['message']['content'] == 'OK' and lat >= 0
    assert seen['url'] == 'http://x:9/v1/chat/completions' and seen['auth'] == 'Bearer sk-secret-123'
    assert seen['body'] == {'model': 'mm', 'messages': [{'role': 'user', 'content': 'hi'}], 'temperature': 0.0,
                            'max_tokens': 100, 'enable_thinking': False}
    r = rows[0]
    assert (r['purpose'], r['step'], r['turn_id'], r['ok'], r['retries'], r['prompt_tokens'], r['completion_tokens']) == \
        ('review', 'extract', 5, 1, 0, 7, 2)
    assert 'sk-secret' not in json.dumps(rows)


def test_retry_then_fail_kinds():
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(503, text='upstream down sk-secret-123')
    g, rows = gw(handler)
    with call_context('tutor'), pytest.raises(ModelError) as ei:
        g.chat(spec(), [])
    assert len(calls) == 3 and g.sleeps == [1.0, 3.0]
    assert ei.value.kind == 'server' and ei.value.code == 'E_MODEL_UNREACHABLE'
    assert 'sk-secret' not in str(ei.value) and 'upstream' not in str(ei.value)
    assert rows[0]['ok'] == 0 and rows[0]['error_kind'] == 'server' and rows[0]['retries'] == 2


def test_rate_limit_recovers_and_4xx_not_retried():
    n = [0]

    def handler(req):
        n[0] += 1
        return httpx.Response(429) if n[0] == 1 else httpx.Response(200, json=OK)
    g, rows = gw(handler)
    with call_context('tutor'):
        g.chat(spec(), [])
    assert rows[0]['ok'] == 1 and rows[0]['retries'] == 1

    g2, rows2 = gw(lambda req: httpx.Response(400, json={'error': 'bad'}))
    with call_context('tutor'), pytest.raises(ModelError) as ei:
        g2.chat(spec(), [])
    assert ei.value.kind == 'client' and g2.sleeps == [] and rows2[0]['error_kind'] == 'client'


def test_timeout_kind():
    def handler(req):
        raise httpx.ReadTimeout('slow', request=req)
    g, rows = gw(handler)
    with call_context('checkup', priority=2, task_id=3), pytest.raises(ModelError) as ei:
        g.chat(spec(), [])
    assert ei.value.code == 'E_MODEL_TIMEOUT' and rows[0]['task_id'] == 3 and rows[0]['priority'] == 2


def test_missing_key_env():
    g, rows = gw(lambda req: httpx.Response(200, json=OK), environ={})
    with call_context('ping'), pytest.raises(ModelError) as ei:
        g.chat(spec(), [])
    assert ei.value.code == 'E_KEY_ENV_MISSING' and rows[0]['error_kind'] == 'client'


def test_local_model_without_key_and_cfg_override():
    seen = {}

    def handler(req):
        seen['auth'] = req.headers['authorization']
        seen['body'] = json.loads(req.content)
        return httpx.Response(200, json=OK)
    g, _ = gw(handler)
    g.register(spec(api_key_env=None))
    with call_context('tutor'):
        g.chat_cfg({'model_id': 1, 'temperature': 0.6, 'extra_body': {'seed': 3}}, [])
    assert seen['auth'] == 'Bearer ollama'
    assert seen['body']['temperature'] == 0.6 and seen['body']['enable_thinking'] is False and seen['body']['seed'] == 3


def test_requires_context():
    g, _ = gw(lambda req: httpx.Response(200, json=OK))
    with pytest.raises(RuntimeError):
        g.chat(spec(), [])


def test_endpoint_capacity_is_min_of_models():
    g, _ = gw(lambda req: httpx.Response(200, json=OK))
    g.register(spec(model_id=1, max_concurrency=16))
    g.register(spec(model_id=2, max_concurrency=4))
    assert g.gate(default_endpoint_key('http://x:9/v1')).capacity == 4
    assert default_endpoint_key('https://dashscope.aliyuncs.com/compatible-mode/v1') == 'dashscope.aliyuncs.com:443'


def test_priority_gate_orders_waiters():
    gate = PriorityGate(1)
    gate.acquire(0)
    order = []

    def waiter(prio, name):
        gate.acquire(prio)
        order.append(name)
        gate.release()
    ts = []
    for prio, name in [(2, 'checkup-a'), (1, 'audit'), (2, 'checkup-b'), (0, 'online')]:
        t = threading.Thread(target=waiter, args=(prio, name))
        t.start()
        ts.append(t)
        time.sleep(0.05)
    gate.release()
    for t in ts:
        t.join(2)
    assert order == ['online', 'audit', 'checkup-a', 'checkup-b']
