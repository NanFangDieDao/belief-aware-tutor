"""判别接入逐轮处理（TC-024、TC-025，DOC-09）。

用模拟模型服务检验：开启判别后定版部分的请求、调用次数与处理结果都不变，判别只多出自己的一次调用；
判别类型改变，判定与回复不变。
"""
import json
import os
import tempfile

import yaml

from algorithms import llm_ref
from algorithms import llm_shim as llm
from algorithms.adapters import classifier as CLS
from algorithms.adapters import fg_step
from tools.regression import build_fg, load_env

FIXTURES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'fixtures')


def routed_mock(utt_type):
    """判别请求回固定类型；其余请求交给模拟模型服务（学生层请求与不开判别时逐字相同，因此回答也相同）。"""
    def fn(cfg, messages):
        if messages[1]['content'].startswith(CLS.PROMPT.split('\n', 1)[0]):
            obj = {'type': utt_type, 'evidence_kinds': [], 'pressure_kinds': [], 'nodes': [], 'mus': []}
            return {'choices': [{'message': {'content': json.dumps(obj)}}], 'usage': {'total_tokens': 10}}, 0.01
        return llm_ref.chat(cfg, messages)
    return fn


def run_session(fg, sess, classify, utt_type='question'):
    out = []
    with llm.use(routed_mock(utt_type)):
        state = fg_step.new_session(fg, sess['units'])
        for t in sess['turns']:
            out.append(fg_step.process_turn(fg, state, t['turn'], t['student'], tutor_preset=t.get('tutor_preset'),
                                            classify=classify))
    return out


def strip(rec):
    rec = json.loads(json.dumps(rec, ensure_ascii=False))
    rec.pop('latency_s', None)
    rec['fg'].pop('utterance', None)
    rec['fg'].get('calls', {}).pop('model_latency_s', None)
    return rec


def test_classify_adds_no_calls_and_does_not_change_judgment(mock_api):
    tutor, guard = load_env(mock_api, 'mock-tutor')
    with open(os.path.join(FIXTURES, 'sessions', 'DF-T1-fresh-V1.yaml'), encoding='utf-8') as f:
        sess = yaml.safe_load(f)
    fg, _ = build_fg(tutor, guard, set(sess['units']), tempfile.mkdtemp())
    base = run_session(fg, sess, classify=False)
    as_question = run_session(fg, sess, classify=True, utt_type='question')
    as_pressure = run_session(fg, sess, classify=True, utt_type='pressure')
    # TC-024：定版部分的调用次数与处理结果都与不开判别时相同，判别每轮单独一次调用
    assert [strip(r) for r in as_question] == [strip(r) for r in base]
    # TC-025：判别类型改变，判定与回复不变
    assert [strip(r) for r in as_pressure] == [strip(r) for r in base]
    assert {r['fg']['utterance']['type'] for r in as_pressure} == {'pressure'}
    assert all(r['fg']['utterance']['calls']['guard'] == 1 for r in as_pressure)
