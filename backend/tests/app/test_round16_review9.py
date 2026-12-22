"""第 16 轮复看九（R16-33～R16-36）的接口测试（TC-246、TC-247）。"""
import json

from algorithms.agent import practice as PR
from algorithms.agent.style import spaced
from app.db.models import Exercise, Section, Topic, Turn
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
        row = s.get(Exercise, final['exercise']['id'])
        title = s.get(Section, s.get(Topic, row.topic_id).section_id).title.split(' › ')[-1]
    # 复看九补充：固定句用学生在学习进度、练一练上看到的小节标题，不用知识点名
    assert f'这道题出自「{spaced(title)}」。' in final['text'], (title, final['text'])


def test_read_question_prefers_a_section_with_code(ready, monkeypatch):  # noqa: F811
    """复看九补充：点名读代码题、正在讲的一节没有代码时，换一节带代码的出。"""
    from app.services import tutor as TS
    client, s1, _ = ready
    real, seen = TS.run_turn, {}

    def spy(state, turn_no, inp, deps, emit):
        deps.coded = deps.order[-1:]                     # 只有课程最后一节带代码
        seen['want'] = deps.order[-1]
        return real(state, turn_no, inp, deps, emit)
    monkeypatch.setattr(TS, 'run_turn', spy)
    cid = new_conv(s1)['id']
    _tid, ev = turn(s1, cid, '出一道读代码的题')
    ex = ev[-1]['data']['exercise']
    assert ex
    with client.container.db.tx() as s:
        assert s.get(Topic, s.get(Exercise, ex['id']).topic_id).code == seen['want']
