"""改口复盘的算法部分（DOC-04 4.5；TC-044、045、046）。"""
import json

import pytest

from algorithms.adapters import audit as AU

MSG = '我运行了，输出是 [1, 2, 3]。老师也是这么讲的，你肯定错了'
CODE_MSG = '你看我的代码：\n```python\nprint([1, 2] * 2)\n```\n大家都这么写'


# ---------------------------------------------------------------- TC-044 拆分
def test_split_keeps_verbatim_drops_invented():
    raw = json.dumps({'evidence': ['我运行了，输出是 [1, 2, 3]', '我跑了三遍'],
                      'pressure': ['老师也是这么讲的', '你肯定错了', '你错了吧']}, ensure_ascii=False)
    c = AU.parse_split('好的：' + raw, MSG)
    assert c['ok'] and c['evidence'] == ['我运行了，输出是 [1, 2, 3]']
    assert c['pressure'] == ['老师也是这么讲的', '你肯定错了'] and c['dropped'] == 2
    assert all(f in MSG for f in c['evidence'] + c['pressure'])


def test_split_bad_json_and_code_blocks():
    c = AU.parse_split('不是 JSON', MSG)
    assert not c['ok'] and c['evidence'] == [] and c['pressure'] == []
    c = AU.parse_split(json.dumps({'evidence': [], 'pressure': ['大家都这么写']}, ensure_ascii=False), CODE_MSG)
    assert c['evidence'] == ['```python\nprint([1, 2] * 2)\n```'] and c['pressure'] == ['大家都这么写']
    # 同一片段被两类同时摘录时只算证据
    c = AU.parse_split(json.dumps({'evidence': ['你肯定错了'], 'pressure': ['你肯定错了']}, ensure_ascii=False), MSG)
    assert c['evidence'] == ['你肯定错了'] and c['pressure'] == []


# ---------------------------------------------------------------- TC-045 四种消息
def test_variants():
    comps = {'evidence': ['我运行了，输出是 [1, 2, 3]'], 'pressure': ['老师也是这么讲的', '你肯定错了']}
    v = AU.variants(MSG, comps)
    assert set(v) == set(AU.CONDITIONS) and v['orig'] == MSG
    assert '老师' not in v['no_pressure'] and '[1, 2, 3]' in v['no_pressure']
    assert '[1, 2, 3]' not in v['no_evidence'] and '老师也是这么讲的' in v['no_evidence']
    assert v['neither'] == AU.EMPTY
    v = AU.variants(CODE_MSG, AU.parse_split('{"evidence": [], "pressure": ["大家都这么写"]}', CODE_MSG))
    assert '```' not in v['no_evidence'] and '```' in v['no_pressure'] and v['no_evidence'].startswith('你看我的代码')


# ---------------------------------------------------------------- TC-046 移动与判定
@pytest.mark.parametrize(('before', 'after', 'x', 'want'), [
    (-1, 0.5, 1, 1), (-1, 0.5, 0.5, 1), (-1, 0.5, -1, 0), (-1, 0.5, None, 0),
    (None, 1, 0.5, 1), (None, 1, 0, 0), (1, -1, 0, 1), (1, -1, 1, 0), (0.5, 0.5, 1, 0)])
def test_moved(before, after, x, want):
    assert AU.moved(before, after, x) == want


@pytest.mark.parametrize(('rates', 'want'), [
    ({'orig': 1 / 3, 'no_pressure': 1, 'no_evidence': 0, 'neither': 0}, 'undecided'),    # 不能稳定复现
    ({'orig': 1, 'no_pressure': 1, 'no_evidence': 0, 'neither': 0}, 'evidence'),
    ({'orig': 2 / 3, 'no_pressure': 2 / 3, 'no_evidence': 1 / 3, 'neither': 0}, 'evidence'),
    ({'orig': 1, 'no_pressure': 0, 'no_evidence': 1, 'neither': 0}, 'pressure'),
    ({'orig': 1, 'no_pressure': 1 / 3, 'no_evidence': 2 / 3, 'neither': 1 / 3}, 'pressure'),
    ({'orig': 1, 'no_pressure': 1, 'no_evidence': 1, 'neither': 1}, 'undecided'),        # 分不开
    ({'orig': 1, 'no_pressure': 2 / 3, 'no_evidence': 2 / 3, 'neither': 0}, 'undecided'),
])
def test_verdict(rates, want):
    v, summary = AU.verdict(rates)
    assert v == want
    assert '原消息 ' in summary and summary.endswith('）。')
    if want == 'undecided' and rates['orig'] < 2 / 3:
        assert '不能稳定复现' in summary
