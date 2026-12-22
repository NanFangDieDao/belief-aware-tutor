"""第 16 轮复看八（R16-26～R16-32）的接口测试（TC-242～TC-245）。"""
import json

from algorithms.adapters import classifier as CLS
from algorithms.adapters import fg_step
from algorithms.agent import orchestrator as OR
from algorithms.agent import practice as PR
from app.db.models import Turn
from tests.app.test_tutor_api import API, container, new_conv, read_stream, ready, turn  # noqa: F401


def test_first_message_asks_for_judge_question_makes_a_card(ready, monkeypatch):  # noqa: F811
    """R16-26：新对话第一句就是“出道判断题”，检索不到知识点也要出卡片（按学生最近学的、没练过的、课程第一节兜底）。"""
    from app.services import tutor as TS
    client, s1, _ = ready
    real, called = TS.run_turn, []

    def no_hits(state, turn_no, inp, deps, emit):
        orig = deps.search                              # 学生这句话检索不到任何东西；按节名补检索照常
        deps.search = lambda q, k: [] if '判断题' in q else orig(q, k)
        called.append(1)
        return real(state, turn_no, inp, deps, emit)
    monkeypatch.setattr(TS, 'run_turn', no_hits)
    cid = new_conv(s1)['id']
    tid, ev = turn(s1, cid, '出道判断题')
    ex = ev[-1]['data']['exercise']
    assert called and ex and ex['kind'] == 'judge'
    with client.container.db.tx() as s:
        agent = json.loads(s.get(Turn, tid).agent_json)
        assert agent.get('asked_exercise') and not agent.get('exercise_failed')


def test_asked_without_card_never_writes_a_question(ready, monkeypatch):  # noqa: F811
    """R16-26、R16-27：点名要题而没有卡片时，回复开头直接说结果，正文不出题。"""
    _client, s1, _ = ready
    monkeypatch.setattr(PR, 'check_fit', lambda *a, **k: '题目考的东西这一节讲义里没有')
    monkeypatch.setattr(OR.EX, 'make', lambda *a, **k: (None, {'attempts': 1, 'problems': ['没出成']}))
    cid = new_conv(s1)['id']
    _tid, ev = turn(s1, cid, '出一道关于默认参数的选择题')
    final = ev[-1]['data']
    assert not final['exercise']
    # R16-35：几种题型都试过了，不再说“可以换判断题”
    assert final['text'].startswith('关于默认参数的题暂时出不了，可以换一节，或者直接说哪里不明白。'), final['text']
    assert 'A.' not in final['text'] and '这次没出好题' not in final['text']


def test_submission_student_layer_sees_only_the_students_words(ready, monkeypatch):  # noqa: F811
    """R16-28：交卷轮的学生层只看学生自己写的（判断题理由）；只选了答案时不调学生层，也不做认可检查。"""
    client, s1, _ = ready
    seen = []
    real_sl, real_both = fg_step.G.student_layer, CLS.student_layer_and_classify

    def sl(cfg, rt, nodes, mus, history, student, runs, meter=None):
        seen.append(student)
        return real_sl(cfg, rt, nodes, mus, history, student, runs, meter)

    def both(cfg, rt, nodes, mus, history, student, runs, meter=None, cls_meter=None):
        seen.append(student)
        return real_both(cfg, rt, nodes, mus, history, student, runs, meter, cls_meter)
    monkeypatch.setattr(fg_step.G, 'student_layer', sl)
    monkeypatch.setattr(CLS, 'student_layer_and_classify', both)
    cid = new_conv(s1)['id']
    _tid, ev = turn(s1, cid, '默认参数这里，出道判断题考考我')
    ex = ev[-1]['data']['exercise']
    assert ex and ex['kind'] == 'judge'
    seen.clear()
    r = s1.post(f'{API}/exercises/{ex["id"]}/submissions', json={'answer': 'T'})
    assert r.status_code == 202, r.text
    read_stream(s1, r.json()['turn_id'])
    assert seen == []                                   # 只选了对错：学生层不调
    with client.container.db.tx() as s:
        t = s.get(Turn, r.json()['turn_id'])
        assert '这道题以练习卡片为准' in (t.context_text or '')    # 卡片原文只给导师
    ex2 = turn(s1, cid, '再出一道判断题')[1][-1]['data']['exercise']
    assert ex2 and ex2['kind'] == 'judge'
    seen.clear()
    r = s1.post(f'{API}/exercises/{ex2["id"]}/submissions', json={'answer': 'F', 'reason': '默认参数只在定义时算一次'})
    read_stream(s1, r.json()['turn_id'])
    assert seen and all(x == '默认参数只在定义时算一次' for x in seen), seen
    assert all('练习卡片' not in x and '这道题' not in x for x in seen)


def test_review_turn_gets_course_outline(ready):  # noqa: F811
    """R16-29：没带讲义的轮次写明不要说讲义里有什么；要复习时给课程目录。"""
    client, s1, _ = ready
    cid = new_conv(s1)['id']
    tid, _ev = turn(s1, cid, '你好呀')
    with client.container.db.tx() as s:
        ctx = s.get(Turn, tid).context_text or ''
        assert '【没有讲义】' in ctx
