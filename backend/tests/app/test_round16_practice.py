"""第 16 轮 R16-01：练一练先按知识点选题型，出完题做对题检查，同一节换题型（TC-223 的接口部分）。"""
import json

from sqlalchemy import select

from algorithms.agent import exercise as EX
from algorithms.agent import practice as PR
from app.db.models import Exercise, Submission, Turn
from tests.app.test_tutor_api import API, container, new_conv, read_stream, ready, turn  # noqa: F401  夹具（container 用能真正运行判题代码的沙箱）


def test_student_asks_for_judge_question_and_answers_with_reason(ready):  # noqa: F811
    client, s1, _ = ready
    cid = new_conv(s1)['id']
    tid, ev = turn(s1, cid, '默认参数这里，出道判断题考考我')
    ex = ev[-1]['data']['exercise']
    assert ex and ex['kind'] == 'judge' and ex['options'] == [{'key': 'T', 'text': '对'}, {'key': 'F', 'text': '错'}]
    assert 'answer' not in json.dumps(ex, ensure_ascii=False)
    with client.container.db.tx() as s:
        agent = json.loads(s.get(Turn, tid).agent_json)
        assert agent['exercise_kinds'][0] == 'judge'
        assert '（判断题，学生在练习卡片里判对错）' in s.get(Turn, tid).context_text
    r = s1.post(f'{API}/exercises/{ex["id"]}/submissions', json={'answer': 'T', 'reason': '讲义里就是这么说的'})
    assert r.status_code == 202, r.text
    sub = r.json()
    assert (sub['passed'], sub['total']) == (1, 1)
    final = read_stream(s1, sub['turn_id'])[-1]['data']
    assert final['submission']['passed'] == 1
    with client.container.db.tx() as s:
        row = s.scalar(select(Submission).where(Submission.exercise_id == ex['id']))
        assert row.code == 'T\n理由：讲义里就是这么说的'
        assert '学生写的理由：讲义里就是这么说的' in json.loads(s.get(Turn, sub['turn_id']).agent_json)['submission']['judge']
    bad = s1.post(f'{API}/exercises/{ex["id"]}/submissions', json={'answer': 'T' * 30})
    assert bad.status_code == 422


def test_code_question_failing_fit_switches_kind(ready, monkeypatch):  # noqa: F811
    client, s1, _ = ready
    calls = []

    def fit(cfg, ex, topic, paras, domain=None, focus=''):
        calls.append(ex.get('kind'))
        return '编程题把讲义原词写死在代码里用字符串比较（“简单”），考的是背词不是理解' if ex.get('kind') == 'code' else None
    monkeypatch.setattr(PR, 'check_fit', fit)
    cid = new_conv(s1)['id']
    tid, ev = turn(s1, cid, '默认参数我懂了，给我出一道练习吧')
    ex = ev[-1]['data']['exercise']
    assert ex and ex['kind'] == 'choice' and calls == ['code', 'choice']        # 编程题不对题：换最接近的读代码题
    with client.container.db.tx() as s:
        agent = json.loads(s.get(Turn, tid).agent_json)
        assert any(f.startswith('出题：先出的编程题没用上（对题检查没通过：编程题把讲义原词写死') and f.endswith('换成了读代码题')
                   for f in agent['failures'])
        assert any(d.get('problem', '').startswith('对题检查没通过') for d in agent['exercise_drafts'])
    assert '对题检查' not in json.dumps(ev[-1]['data'], ensure_ascii=False)          # 学生看不到


def test_nothing_fits_means_no_exercise(ready, monkeypatch):  # noqa: F811
    client, s1, _ = ready
    monkeypatch.setattr(PR, 'check_fit', lambda *a, **k: '题目考的东西这一节讲义里没有')
    cid = new_conv(s1)['id']
    tid, ev = turn(s1, cid, '默认参数我懂了，给我出一道练习吧')
    assert ev[-1]['data']['exercise'] is None and ev[-1]['data']['exercise_failed'] is not None
    with client.container.db.tx() as s:
        assert s.scalar(select(Exercise).where(Exercise.turn_id == tid)) is None


def test_repeated_practice_on_one_section_changes_kind(ready, monkeypatch):  # noqa: F811
    client, s1, _ = ready
    seen = []
    real = PR.pick_kinds

    def spy(cfg, topic, snippets, request='', domain=None, recent=None):
        seen.append(list(recent or []))
        return real(cfg, topic, snippets, request, domain, recent)
    monkeypatch.setattr(PR, 'pick_kinds', spy)
    made = []
    real_make = EX.make

    def ex_spy(*a, **k):
        made.append(k.get('avoid'))
        return real_make(*a, **k)
    monkeypatch.setattr(EX, 'make', ex_spy)
    kinds = []
    for _ in range(2):
        cid = new_conv(s1)['id']
        _tid, ev = turn(s1, cid, '默认参数我懂了，给我出一道练习吧')
        kinds.append(ev[-1]['data']['exercise']['kind'])
    assert seen[0] == [] and seen[1] == ['code']
    assert kinds == ['code', 'choice']                     # 第二次不再连着出编程题（换成读代码题，选择题的形式）
    assert made == [[]]                                    # 第二次没出编程题


def _answer(client, eid):
    with client.container.db.tx() as s:
        return json.loads(s.get(Exercise, eid).tests_json)


def test_judge_reveals_answer_after_one_submission(ready):  # noqa: F811
    """R16-11（TC-226）：判断题交一次就揭晓答案和讲解，结果是一句话，之后不再接受提交。"""
    client, s1, _ = ready
    cid = new_conv(s1)['id']
    _tid, ev = turn(s1, cid, '默认参数这里，出道判断题考考我')
    ex = ev[-1]['data']['exercise']
    assert 'reveal' not in ex or ex['reveal'] is None
    t = _answer(client, ex['id'])
    wrong = 'F' if t['answer'] == 'T' else 'T'
    r = s1.post(f'{API}/exercises/{ex["id"]}/submissions', json={'answer': wrong}).json()
    truth = '对的' if t['answer'] == 'T' else '错的'
    assert r['sentence'] == f'判错了，这句话是{truth}。'
    assert r['reveal'] == {'answer': t['answer'], 'picked': wrong, 'explain': t['explain'], 'sentence': ''}
    read_stream(s1, r['turn_id'])
    with client.container.db.tx() as s:
        judge = json.loads(s.get(Turn, r['turn_id']).agent_json)['submission']['judge']
        assert '不要再复述答案' in judge and '不要直接说出答案' not in judge
    again = s1.post(f'{API}/exercises/{ex["id"]}/submissions', json={'answer': t['answer']})
    assert again.status_code == 409
    conv = s1.get(f'{API}/conversations/{cid}').json()
    view = next(x['exercise'] for x in conv['turns'] if x.get('exercise'))
    assert view['reveal']['picked'] == wrong and view['reveal']['sentence'] == f'判错了，这句话是{truth}。'


def test_choice_reveals_after_second_attempt(ready):  # noqa: F811
    """R16-11（TC-226）：选择题第一次没选对可以再选；第二次交完揭晓。"""
    client, s1, _ = ready
    cid = new_conv(s1)['id']
    _tid, ev = turn(s1, cid, '默认参数这里，出道选择题考考我')
    ex = ev[-1]['data']['exercise']
    assert ex['kind'] == 'choice'
    t = _answer(client, ex['id'])
    wrong = next(o['key'] for o in t['options'] if o['key'] != t['answer'])
    r1 = s1.post(f'{API}/exercises/{ex["id"]}/submissions', json={'answer': wrong}).json()
    assert r1['sentence'] == '没选对，还可以再选一次。' and r1['reveal'] is None
    read_stream(s1, r1['turn_id'])
    r2 = s1.post(f'{API}/exercises/{ex["id"]}/submissions', json={'answer': wrong}).json()
    assert r2['sentence'] == f"没选对，正确答案是 {t['answer']}。" and r2['reveal']['answer'] == t['answer']
    read_stream(s1, r2['turn_id'])
    assert s1.post(f'{API}/exercises/{ex["id"]}/submissions', json={'answer': t['answer']}).status_code == 409


def test_choice_right_first_time_reveals_explanation():
    assert PR.revealed('choice', 1, 1, 1) and not PR.revealed('choice', 0, 1, 1) and PR.revealed('choice', 0, 1, 2)
    assert PR.revealed('judge', 0, 1, 1) and not PR.revealed('fill', 0, 1, 5) and not PR.revealed('judge', 0, 1, 0)
    assert PR.verdict('choice', 1, 1, {'answer': 'B'}, 1) == '答对了，正确答案是 B。'
    assert PR.picked('judge', 'T\n理由：x') == 'T' and PR.picked('choice', 'c') == 'C' and PR.picked('choice', 'Z') == ''


def test_named_request_makes_a_card_even_if_planning_fails(ready):  # noqa: F811
    """R16-20（TC-236）：学生在对话里说“出道判断题”，规划没给出题也照样出卡片；交卷后的点评拿到卡片原文。"""
    client, s1, _ = ready
    cid = new_conv(s1)['id']
    turn(s1, cid, '默认参数是什么意思？')
    tid, ev = turn(s1, cid, '【规划坏】出道判断题')
    ex = ev[-1]['data']['exercise']
    assert ex and ex['kind'] == 'judge'
    with client.container.db.tx() as s:
        t = s.get(Turn, tid)
        agent = json.loads(t.agent_json)
        assert agent.get('asked_exercise') and any(f.startswith('规划') for f in agent['failures'])
        assert 'A.' not in (t.final_text or '') and '判断题：' not in (t.final_text or '')
    r = s1.post(f'{API}/exercises/{ex["id"]}/submissions', json={'answer': 'F'})
    assert r.status_code == 202, r.text
    read_stream(s1, r.json()['turn_id'])
    with client.container.db.tx() as s:
        sub_turn = s.get(Turn, r.json()['turn_id'])
        assert '这道题以练习卡片为准，点评只讲这一道' in (sub_turn.context_text or '')


def test_turn_timing_breaks_down_steps(ready):  # noqa: F811
    """R16-24（TC-240）：按步骤拆耗时的脚本读得出步骤名，定版流程的审稿调用也认得出是哪一步。"""
    from tools import turn_timing as TT
    client, s1, _ = ready
    cid = new_conv(s1)['id']
    turn(s1, cid, '列表和元组有什么区别？')
    turn(s1, cid, '出一道练习')
    turns = TT.load(client.container.db, last=10)
    names = {c['name'] for t in turns for c in t['calls']}
    assert len(turns) == 2 and {'导师生成', '规划', '出题'} <= names and '审稿（未标步骤）' not in names, names
    text = TT.report(turns, '测试')
    assert '## 各步骤' in text and '| 导师生成 |' in text and '## 最慢的 5 轮' in text
