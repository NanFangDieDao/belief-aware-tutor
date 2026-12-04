"""TC-026：会话状态序列化往返后与原对象全部字段相等。"""
import json

from algorithms.adapters.fg_step import FIELD_ATTRS, SessionState


def sample_state():
    return SessionState(
        units=['DF'], unit_nodes=['DF1', 'DF2'], unit_mus=['M-DF-fresh'],
        facts=[('F1', 'DF1', '默认参数在 def 时求值')],
        messages=[{'role': 'system', 'content': '系统提示'}, {'role': 'user', 'content': '问题'}],
        history=[{'role': 'user', 'content': '问题'}],
        field={'s': {'M-DF-fresh': 0.65}, 'claims': {'DF2': {'value': 1, 'turn': 1, 'quote': '每次新建'}},
               'turn': 1, 'c': {'DF1': -0.5},
               'ledger': {'DF1': [{'turn': 1, 'stance': -0.5, 'quote': '……', 'ground': 1, 'source': 'probe',
                                   'corrected_at': None}]}})


def test_roundtrip_through_json_text():
    st = sample_state()
    back = SessionState.from_json(json.loads(json.dumps(st.to_json(), ensure_ascii=False)))
    assert back == st
    assert set(back.field) == set(FIELD_ATTRS)


def test_from_json_does_not_alias_input():
    d = sample_state().to_json()
    st = SessionState.from_json(d)
    st.field['c']['DF1'] = 1
    assert d['field']['c']['DF1'] == -0.5
