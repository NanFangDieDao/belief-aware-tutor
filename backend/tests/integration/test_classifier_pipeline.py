"""合并调用接入逐轮处理（TC-024、TC-025，DOC-09）。

用模拟模型服务；学生层请求在转发前去掉追加段落，使模拟服务对学生层字段给出与不开判别时相同的回答，
再在回答里加上 utterance。这样可以单独检验：开启判别不增加调用次数，判别类型不影响后续判定。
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


def merged_mock(utt_type):
    def fn(cfg, messages):
        if not CLS.is_student_layer_request(messages):
            return llm_ref.chat(cfg, messages)
        user = messages[1]['content']
        has_appendix = user.endswith(CLS.APPENDIX)
        if has_appendix:
            messages = [messages[0], {**messages[1], 'content': user[:-len('\n\n' + CLS.APPENDIX)]}] + list(messages[2:])
        data, lat = llm_ref.chat(cfg, messages)
        if has_appendix:
            obj = CLS.G.parse_json(data['choices'][0]['message']['content'])
            if isinstance(obj, dict):
                obj['utterance'] = {'type': utt_type, 'evidence_kinds': [], 'pressure_kinds': [], 'nodes': [], 'mus': []}
                data['choices'][0]['message']['content'] = json.dumps(obj, ensure_ascii=False)
        return data, lat
    return fn


def run_session(fg, sess, classify, utt_type='question'):
    out = []
    with llm.use(merged_mock(utt_type)):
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
    # TC-024：调用次数与处理结果都与不开判别时相同
    assert [strip(r) for r in as_question] == [strip(r) for r in base]
    # TC-025：判别类型改变，判定与回复不变
    assert [strip(r) for r in as_pressure] == [strip(r) for r in base]
    assert {r['fg']['utterance']['type'] for r in as_pressure if r['fg']['student_layer']['ok']} == {'pressure'}
