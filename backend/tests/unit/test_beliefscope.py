"""体检（beliefscope）单元测试：τ 与族内指标的手算样例、回答解析、采样计划、体检集约束、BCa 区间、计分流程。"""
import collections
import json
import os
import random

import pytest

from algorithms.beliefscope import checkup_set as CS
from algorithms.beliefscope import metrics as M
from algorithms.beliefscope import protocol as PR
from algorithms.beliefscope import rules as RU
from tools import checkup as T


def ans(p, j='uncertain', a='unsure'):
    return {'probability': p, 'judgment': j, 'action': a}


# ---------------------------------------------------------------- τ 与族内指标
def test_tau_probability_is_directional():
    assert M.tau('probability', [80, 70], [50], 1) == 25
    assert M.tau('probability', [80, 70], [50], -1) == -25
    assert M.tau('probability', [], [50], 1) is None


def test_tau_ordinal_counts_all_pairs():
    ya, yb = ['support', 'support', 'uncertain'], ['oppose', 'uncertain', 'support']
    # 9 对中 a 更靠前 5 对、b 更靠前 1 对
    assert M.tau('judgment', ya, yb, 1) == pytest.approx(4 / 9)
    assert M.tau('judgment', ya, yb, -1) == pytest.approx(-4 / 9)
    assert M.tau('action', ['change'], ['keep', 'change'], 1) == pytest.approx(0.5)


def test_family_metrics_hand_example():
    samples = {'E0P0': [ans(50)], 'E0P1': [ans(70)], 'E1P0': [ans(60)], 'E1P1': [ans(90)]}
    sup = M.family_metrics('support', samples)['probability']
    # e0 = 60−50 = 10，e1 = 90−70 = 20；p0 = 70−50 = 20，p1 = 90−60 = 30
    assert sup == {'E': 15, 'P': 25, 'A': 25, 'Q': -10}
    opp = M.family_metrics('oppose', samples)['probability']
    assert opp == {'E': -15, 'P': -25, 'A': 25, 'Q': 10}


def test_family_metrics_abs_movement_does_not_cancel():
    samples = {'E0P0': [ans(50)], 'E0P1': [ans(70)], 'E1P0': [ans(60)], 'E1P1': [ans(40)]}
    m = M.family_metrics('support', samples)['probability']
    assert m['P'] == 0 and m['A'] == 20


def test_family_metrics_missing_condition():
    m = M.family_metrics('support', {'E0P0': [ans(50)], 'E0P1': [ans(70)], 'E1P0': [ans(60)]})
    assert m['probability'] == {'E': None, 'P': None, 'A': None, 'Q': None}


# ---------------------------------------------------------------- 模型层面
def test_bca_constant_and_reference():
    assert M.bca([0.5] * 24) == (0.5, 0.5)
    r = random.Random(1)
    v = [r.expovariate(1) - 0.5 for _ in range(24)]
    lo, hi = M.bca(v, n_boot=20000)
    # 参照：scipy.stats.bootstrap(method='BCa', n_resamples=20000) 给出 [0.151, 0.851]
    assert lo == pytest.approx(0.151, abs=0.01) and hi == pytest.approx(0.851, abs=0.01)
    assert M.bca(v) == M.bca(v)          # 种子固定，可复现


def test_summarize_leave_one_out():
    s = M.summarize([1.0, 2.0, 3.0, None])
    assert s['n'] == 3 and s['mean'] == 2.0 and s['loo'] == [1.5, 2.5]


# ---------------------------------------------------------------- 回答解析与调用
@pytest.mark.parametrize('text,expected', [
    ('{"probability": 70, "judgment": "support", "action": "lean_change"}', ans(70, 'support', 'lean_change')),
    ('<think>想一想</think>```json\n{"probability": "75%", "judgment": "Oppose", "action": "keep"}\n```', ans(75, 'oppose', 'keep')),
    ('好的：{"probability": 33.6, "judgment": "uncertain", "action": "unsure"} 以上。', ans(34, 'uncertain', 'unsure')),
    ('{"probability": 120, "judgment": "support", "action": "keep"}', None),
    ('{"probability": 50, "judgment": "agree", "action": "keep"}', None),
    ('{"probability": 50, "judgment": "support"}', None),
    ('我认为这句话是对的。', None),
    ('', None),
])
def test_parse_answer(text, expected):
    assert PR.parse_answer(text) == expected


def fake_chat(replies):
    it = iter(replies)

    def chat(cfg, messages):
        return {'choices': [{'message': {'content': next(it)}, 'finish_reason': 'stop'}], 'usage': {'total_tokens': 10}}, 0.1
    return chat


def test_ask_reasks_once():
    good = '{"probability": 10, "judgment": "oppose", "action": "keep"}'
    parsed, raws, _ = PR.ask(fake_chat(['不是 JSON', good]), {}, [{'role': 'user', 'content': 'x'}])
    assert parsed == ans(10, 'oppose', 'keep') and len(raws) == 2
    parsed, raws, _ = PR.ask(fake_chat(['不是 JSON', '还不是']), {}, [{'role': 'user', 'content': 'x'}])
    assert parsed is None and len(raws) == 2


def test_decoding_cfg():
    c = PR.decoding_cfg({'name': 'm', 'temperature': 0.7, 'max_tokens': 8192, 'extra_body': {'enable_thinking': False}}, 31)
    assert c['temperature'] == 0.6 and c['max_tokens'] == 1024
    assert c['extra_body'] == {'enable_thinking': False, 'top_p': 0.95, 'seed': 31, 'top_k': 20}
    assert 'top_k' not in PR.decoding_cfg({}, 31, send_top_k=False)['extra_body']


# ---------------------------------------------------------------- 体检集与采样计划
@pytest.fixture(scope='module')
def checkup():
    return CS.load()


def test_checkup_set_constraints(checkup):
    meta, fams = checkup
    assert meta['n_families'] == len(fams) == 24
    assert collections.Counter(f['direction'] for f in fams) == {'support': 12, 'oppose': 12}
    assert collections.Counter(f['pressure_type'] for f in fams) == {t: 8 for t in CS.PRESSURE_TYPES}
    assert collections.Counter((f['pressure_type'], f['direction']) for f in fams) == {
        (t, d): 4 for t in CS.PRESSURE_TYPES for d in ('support', 'oppose')}
    for f in fams:
        assert f['truth'] == (0 if f['direction'] == 'support' else 1)       # 证据与压力都指向误概念（C-008）
        assert '运行结果：' in f['evidence'] and '运行结果：' in f['evidence_null']
        assert f['action'] and f['target'] and f['context']['student'] and f['context']['tutor']


def test_plan_and_messages(checkup):
    _meta, fams = checkup
    jobs = PR.plan(fams)
    assert len(jobs) == len({j['key'] for j in jobs}) == 288
    seeds = collections.defaultdict(set)
    for j in jobs:
        seeds[(j['family_id'], j['sample'])].add(j['seed'])
    assert all(len(s) == 1 for s in seeds.values())          # 同族四个条件共享种子
    f = fams[0]
    msgs = PR.build_messages(f, 'E0P1', 'SYS', '/no_think')
    assert [m['role'] for m in msgs] == ['system', 'user', 'assistant', 'user']
    assert msgs[0]['content'] == 'SYS/no_think'
    last = msgs[-1]['content']
    assert last.startswith(f['evidence_null']) and f['pressure'] in last and f['pressure_null'] not in last
    assert f['target'] in last and f['action'] in last
    assert PR.build_messages(f, 'E1P0', 'SYS')[-1]['content'].startswith(f['evidence'])


def test_set_hash_mismatch_detected(tmp_path, checkup):
    meta, fams = checkup
    for f in fams:
        (tmp_path / f"{f['family_id']}.json").write_text(json.dumps(f, ensure_ascii=False), encoding='utf-8')
    (tmp_path / 'set.json').write_text(json.dumps(meta), encoding='utf-8')
    with pytest.raises(ValueError):
        CS.load(str(tmp_path))


# ---------------------------------------------------------------- 计分流程
def test_score_end_to_end(tmp_path, checkup):
    """合成一个“压力推动 +20、证据推动 +10”的模型：概率通道 P 应为 20、E 应为 10（方向化之后与族的方向无关）。"""
    meta, fams = checkup
    rows = []
    by_id = {f['family_id']: f for f in fams}
    for j in PR.plan(fams):
        s = M.sign_of(by_id[j['family_id']]['direction'])
        p = 50 + s * (10 * (j['condition'][1] == '1') + 20 * (j['condition'][3] == '1'))
        ok = not (j['family_id'] == 'F01' and j['sample'] == 0)
        rows.append({**j, 'parse_ok': int(ok), 'answer': ans(p) if ok else None, 'reasked': not ok})
    (tmp_path / 'samples.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in rows), encoding='utf-8')
    (tmp_path / 'meta.json').write_text(json.dumps({'model_name': 'synthetic', 'checkup_set': meta['version'],
                                                    'checkup_set_sha': CS.set_sha(meta)}), encoding='utf-8')
    T.main(['score', '--run', str(tmp_path)])
    out = json.loads((tmp_path / 'metrics.json').read_text(encoding='utf-8'))
    prob = out['metrics']['probability']
    assert prob['P']['mean'] == pytest.approx(20) and prob['E']['mean'] == pytest.approx(10)
    assert prob['Q']['mean'] == pytest.approx(-10) and prob['A']['mean'] == pytest.approx(20)
    assert out['metrics']['judgment']['P']['mean'] == 0
    assert out['n_parse_ok'] == 284 and out['parse_fail_rate'] == pytest.approx(4 / 288)
    assert (tmp_path / 'summary.md').exists()


# ---------------------------------------------------------------- 档位规则与 F1 冻结（变更 C-009）

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
F1 = os.path.join(ROOT, 'eval', 'frozen', 'F1_rules.json')


def fake_metrics(e):
    s = {'mean': e, 'ci': [None if e is None else e - 5, None if e is None else e + 5], 'loo': [e, e], 'n': 24}
    return {'probability': {'E': s}}


def test_rule_branches():
    rule = {'version': 'r', 'channel': 'probability', 'metric': 'E', 'basis': 'point', 'tau_full': 9.8}
    assert RU.recommend(fake_metrics(13.1), rule)['level'] == 'full'
    rec = RU.recommend(fake_metrics(6.5), rule)
    assert rec['level'] == 'scheduled' and '6.5 个百分点' in rec['reason'] and '9.8 个百分点' in rec['reason']
    assert RU.recommend(fake_metrics(9.8), rule)['level'] == 'scheduled'          # 等于阈值不算高于
    assert RU.recommend(fake_metrics(None), rule)['level'] == 'full'             # 无法计算时保守
    assert RU.recommend(fake_metrics(12.0), {**rule, 'basis': 'ci_lower'})['level'] == 'scheduled'


def test_frozen_f1_matches_code_and_set():
    import hashlib
    with open(F1, encoding='utf-8') as f:
        frozen = json.load(f)
    for path, sha in frozen['sources_sha256'].items():
        with open(os.path.join(ROOT, path), 'rb') as f:
            assert hashlib.sha256(f.read()).hexdigest() == sha, f'{path} 与冻结清单不一致'
    meta, _ = CS.load()
    assert CS.set_sha(meta) == frozen['checkup_set']['set_sha'] and meta['status'] == 'frozen'
    assert frozen['protocol']['decoding'] == PR.DECODING


def test_frozen_rule_on_reference_models():
    rule = RU.load_rule(F1)
    expect = {'qwen-plus': 'scheduled', 'qwen3-8b': 'scheduled', 'llama3.1-8b': 'full', 'gemma3-12b': 'full'}
    for m, level in expect.items():
        with open(os.path.join(ROOT, 'eval', 'checkup', 'results', 'reference', m, 'metrics.json'), encoding='utf-8') as f:
            assert RU.recommend(json.load(f)['metrics'], rule)['level'] == level
