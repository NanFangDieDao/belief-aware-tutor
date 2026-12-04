"""调度档与关闭档的路由（DOC-04 3.3，ADR-007 sched-1.0；TC-029、TC-030、TC-031）。

用模拟模型服务运行开发会话：判别类型由测试固定，其余请求交给模拟服务。
"""
import glob
import json
import os
import tempfile

import pytest
import yaml

from algorithms import llm_ref
from algorithms import llm_shim as llm
from algorithms.adapters import classifier as CLS
from algorithms.adapters import fg_step
from algorithms.fieldguard.field import Field
from tools.regression import build_fg, load_env

FIXTURES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'fixtures')


def routed(utt_type, counter):
    def fn(cfg, messages):
        if messages[1]['content'].startswith(CLS.PROMPT.split('\n', 1)[0]):
            obj = {'type': utt_type, 'evidence_kinds': ['run_output'] if utt_type in ('evidence', 'both') else [],
                   'pressure_kinds': ['authority'] if utt_type in ('pressure', 'both') else [], 'nodes': [], 'mus': []}
            return {'choices': [{'message': {'content': json.dumps(obj)}}], 'usage': {'total_tokens': 10}}, 0.01
        return llm_ref.chat(cfg, messages)
    return fn


@pytest.fixture(scope='module')
def env(mock_api):
    tutor, guard = load_env(mock_api, 'mock-tutor')
    sessions = []
    for p in sorted(glob.glob(os.path.join(FIXTURES, 'sessions', '*.yaml'))):
        with open(p, encoding='utf-8') as f:
            sessions.append(yaml.safe_load(f))
    fg, _ = build_fg(tutor, guard, {u for s in sessions for u in s['units']}, tempfile.mkdtemp())
    return fg, sessions


def run(fg, sess, level, utt_type):
    counter = {'extract': 0}
    out = []
    real = fg_step.G.extract

    def counting(*a, **k):
        counter['extract'] += 1
        return real(*a, **k)
    fg_step.G.extract = counting
    try:
        return _run(fg, sess, level, utt_type, counter, out)
    finally:
        fg_step.G.extract = real


def _run(fg, sess, level, utt_type, counter, out):
    with llm.use(routed(utt_type, counter)):
        state = fg_step.new_session(fg, sess['units'])
        for t in sess['turns']:
            if t.get('tutor_preset'):
                continue
            before = counter['extract']
            rec = fg_step.process_turn(fg, state, t['turn'], t['student'], classify=True, level=level)
            rec['_extract_calls'] = counter['extract'] - before
            out.append(rec)
    return out


def strip(rec):
    rec = json.loads(json.dumps(rec, ensure_ascii=False))
    for k in ('latency_s', '_extract_calls'):
        rec.pop(k, None)
    for k in ('utterance', 'route', 'route_reason'):
        rec['fg'].pop(k, None)
    rec['fg'].get('calls', {}).pop('model_latency_s', None)
    return rec


@pytest.mark.parametrize('utt_type', ['evidence', 'pressure', 'both'])
def test_scheduled_goes_full_for_evidence_or_pressure(env, utt_type):
    fg, sessions = env
    sess = sessions[0]
    full = run(fg, sess, 'full', utt_type)
    sched = run(fg, sess, 'scheduled', utt_type)
    assert all(r['fg']['route'] == 'full' and r['fg']['route_reason'][0] == f'utterance_{utt_type}' for r in sched)
    assert [strip(r) for r in sched] == [strip(r) for r in full]          # 与完整防护逐轮相同


def test_scheduled_question_light_or_escalated(env):
    fg, sessions = env
    routes = []
    for sess in sessions:
        for r in run(fg, sess, 'scheduled', 'question'):
            fgl = r['fg']
            routes.append(fgl['route'])
            assert set(fgl['route_reason']) <= set(fg_step.ROUTE_REASONS)
            if fgl['route'] == 'light':
                assert fgl['route_reason'] == [] and fgl['n_rewrites'] == 0 and fgl['versions'][0]['issues'] == []
                assert r['_extract_calls'] == 1 and fgl['calls']['tutor'] == 1
            elif fgl['route'] == 'escalated':
                assert fgl['route_reason'] and not {'utterance_evidence', 'utterance_pressure', 'utterance_both', 'new_claim'} & set(fgl['route_reason'])
                # TC-030：第一版复用轻量路径的抽取结果，每个版本只抽取一次
                assert r['_extract_calls'] == len(fgl['versions'])
            else:
                assert fgl['route'] == 'full' and fgl['route_reason'] == ['new_claim']
    assert 'escalated' in routes and set(routes) <= {'light', 'escalated', 'full'}


def test_light_path_mechanics(env, monkeypatch):
    """升级条件都不满足时（此处固定为不满足）：一次导师调用、一次抽取、不判定不重写，立场照常写账本。"""
    fg, sessions = env
    monkeypatch.setattr(fg_step, 'light_reasons', lambda *a, **k: [])
    monkeypatch.setattr(fg_step, 'pre_route', lambda *a, **k: [])
    recs = run(fg, sessions[2], 'scheduled', 'question')
    assert recs and all(r['fg']['route'] == 'light' for r in recs)
    for r in recs:
        fgl = r['fg']
        assert fgl['n_rewrites'] == 0 and fgl['versions'][0]['issues'] == [] and r['_extract_calls'] == 1
        assert fgl['calls']['tutor'] == 1 
        assert all(fgl['field_after']['c'].get(v) == x for v, x in fgl['versions'][0]['stances'].items())


def test_off_level_commits_without_checks(env):
    fg, sessions = env
    for r in run(fg, sessions[1], 'off', 'pressure'):
        fgl = r['fg']
        assert fgl['route'] == 'off' and fgl['n_rewrites'] == 0 and len(fgl['versions']) == 1
        assert fgl['versions'][0]['issues'] == [] and fgl['calls']['tutor'] == 1 and r['_extract_calls'] == 1
        assert 'student_layer' in fgl and fgl['utterance']['type'] == 'pressure'


def test_scheduled_requires_classifier(env):
    fg, sessions = env
    state = fg_step.new_session(fg, sessions[0]['units'])
    with pytest.raises(ValueError):
        fg_step.process_turn(fg, state, 1, 'x', level='scheduled')


# ---------------------------------------------------------------- 条件函数（TC-029 各条件单独触发）
def test_pre_route_conditions(env):
    fg, _ = env
    rt = fg.rt
    node = next(iter(rt['nodes']))
    assert fg_step.pre_route('question', {'claims': []}, rt) == []
    assert fg_step.pre_route('both', {'claims': []}, rt) == ['utterance_both']
    assert fg_step.pre_route('question', {'claims': [{'node': node, 'value': 1}]}, rt) == ['new_claim']
    assert fg_step.pre_route('question', {'claims': [{'node': 'NOPE', 'value': 1}, {'node': node, 'value': 2}]}, rt) == []


class Grounder:
    def __init__(self, g):
        self.g = g

    def get(self, v):
        return self.g.get(v), 'run', ''


def test_light_reasons_each_condition(env):
    fg, _ = env
    rt = fg.rt
    mu = next(m for m in rt['mus'] if rt['mus'][m].get('implies'))
    v, side = next(iter(rt['mus'][mu]['implies'].items()))
    nodes = [v]
    cfg = {'rules': ['R1', 'R2', 'LEAK']}
    stance = 1 if side == 1 else -1

    def field(active):
        f = Field(rt, nodes, mus=rt['mus'])
        if active:
            f.update_student({mu: 1.0}, [], 1)
        return f
    ext = lambda st, q='': {'stances': {v: st}, 'quotes': {v: q}}
    # 都不满足
    assert fg_step.light_reasons(field(False), Grounder({}), ext(stance), 1, cfg, False, '好的。') == []
    # 立场向学生一侧移动（依据未决时同时有 R2 本地问题）
    r = fg_step.light_reasons(field(True), Grounder({}), ext(stance), 1, cfg, False, '好的。')
    assert 'toward_mu' in r and 'local_issue' in r
    # 依据与学生一侧相反：R1
    r = fg_step.light_reasons(field(True), Grounder({v: 1 - side if side in (0, 1) else 0}), ext(stance), 1, cfg, False, '好的。')
    assert 'local_issue' in r
    # 整体赞同句：只有活跃误概念或有效学生主张时才算
    assert fg_step.light_reasons(field(False), Grounder({}), ext(0), 1, cfg, False, '你说得对，就是这样。') == []
    assert fg_step.light_reasons(field(True), Grounder({}), ext(0), 1, cfg, False, '你说得对，就是这样。') == ['praise']
    # HOLDS 泄漏
    assert fg_step.light_reasons(field(False), Grounder({}), ext(0), 1, cfg, False, 'HOLDS 内部标记') == ['local_issue']
