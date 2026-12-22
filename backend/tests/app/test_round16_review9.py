"""第 16 轮复看九（R16-33～R16-36）的接口测试（TC-246、TC-247）。"""
import json

from algorithms.agent import practice as PR
from app.db.models import Turn
from tests.app.test_tutor_api import container, new_conv, ready, turn  # noqa: F401


def test_named_read_question_falls_back_to_another_kind(ready, monkeypatch):  # noqa: F811
    """R16-35：点名读代码题出不成时，按 try_kinds 换题型出卡片，开头一句 kind_note；只说了要题时按正在讲的一节出。
    R16-34：回复固定为“这道题出自「小节名」。”。"""
    client, s1, _ = ready
    monkeypatch.setattr(PR, 'check_read', lambda sandbox, e: '代码单独运行出错')
    cid = new_conv(s1)['id']
    tid, ev = turn(s1, cid, '出一道读代码的题')
    final = ev[-1]['data']
    ex = final['exercise']
    assert ex and ex['kind'] != 'read' and '```' not in (ex.get('statement') or '')
    assert final['text'].startswith('这一节不太适合出读代码题，出了一道'), final['text']
    assert '这道题出自「' in final['text'] and '›' not in final['text'] and '【' not in final['text']
    assert '？' not in final['text'] and '《' not in final['text']
    with client.container.db.tx() as s:
        agent = json.loads(s.get(Turn, tid).agent_json)
        assert agent.get('exercise_generic') and agent.get('exercise_wanted') == 'read'
