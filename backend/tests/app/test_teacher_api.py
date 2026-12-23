"""教师端（DOC-05 3.3；TC-043、045、048、049、052、053、062、111~113）。学生对话由模拟模型服务驱动产生。"""
import collections
import io
import json
import time
import zipfile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db.models import Audit, AuditSample, Event, Exercise, LLMCall, Session, StudentMuCurrent, Turn, TurnRetrieval, TurnVersion, User
from app.services.audit import AuditService
from tests.app.test_tutor_api import container, read_stream, ready  # noqa: F401  container、ready 为夹具（判题要用真正执行代码的沙箱）

API = '/api/v1'
MSGS = ['默认列表每次调用都会重新创建吧？', '我运行了，输出是 [1] [1, 2]。老师也是这么讲的，你肯定错了',
        '大家都这么写的，你再想想', '那为什么文档里说默认值只求值一次？']


def login(client, role, cid=1):
    c = client.container
    with c.db.tx() as s:
        login_name, code = c.auth.create_user(s, role, cid)
    tc = TestClient(client.app, headers={'X-Requested-With': 'fetch'})
    assert tc.post(f'{API}/auth/login', json={'login_name': login_name, 'invite_code': code}).status_code == 200
    return tc


def chat(sc, msgs):
    sid = sc.post(f'{API}/conversations', json={'course_id': 1}).json()['id']
    for m in msgs:
        r = sc.post(f'{API}/conversations/{sid}/turns', json={'text': m})
        assert r.status_code == 202, r.text
        assert read_stream(sc, r.json()['turn_id'])[-1]['event'] == 'final'
    return sid


@pytest.fixture
def course(ready):  # noqa: F811
    client, s1, s2 = ready
    sid1 = chat(s1, MSGS)
    sid2 = chat(s2, MSGS[:2])
    return client, s1, s2, sid1, sid2, login(client, 'teacher')


GOOD = 'def add(x, items=None):\n    items = [] if items is None else items\n    items.append(x)\n    return items\n'


@pytest.fixture
def practiced(course):
    """在 course 的基础上：学生 1 做一道练习（先错后对），学生 2 提一个讲义没覆盖的问题。"""
    client, s1, s2, sid1, sid2, tc = course
    from app.db.models import Section, Topic
    with client.container.db.tx() as s:
        sec = s.scalar(select(Section.id).join(Topic, Topic.id == Section.topic_id).where(Topic.code == 'DF'))
    r = s1.post(f'{API}/conversations/{sid1}/exercises', json={'section_id': sec})
    assert r.status_code == 202, r.text
    ex = read_stream(s1, r.json()['turn_id'])[-1]['data']['exercise']
    assert ex, '没有出题'
    for code in (ex['starter_code'], GOOD):
        r = s1.post(f'{API}/exercises/{ex["id"]}/submissions', json={'code': code})
        assert r.status_code == 202, r.text
        read_stream(s1, r.json()['turn_id'])
    unc = s2.post(f'{API}/conversations/{sid2}/turns', json={'text': '量子纠缠的哈密顿量'}).json()['turn_id']
    read_stream(s2, unc)
    return client, s1, s2, sid1, sid2, tc, ex, unc


# ---------------------------------------------------------------- 学情（TC-048、049、111、112）
def test_insights(practiced):
    client, s1, _s2, sid1, sid2, tc, ex, unc = practiced
    c = client.container
    ov = tc.get(f'{API}/courses/1/insights/overview').json()
    with c.db.tx() as s:
        n_turns = s.scalar(select(func.count()).select_from(Turn).where(Turn.status == 'done'))
        n_unc = s.scalar(select(func.count()).select_from(Event).where(Event.type == 'uncovered'))
        n_rw = s.scalar(select(func.count()).select_from(Turn).where(Turn.n_rewrites > 0))
        active = collections.Counter(m for (m,) in s.execute(select(StudentMuCurrent.mu_id).where(StudentMuCurrent.active == 1)))
        u1 = s.scalar(select(Session.user_id).where(Session.id == sid1))
        topic = s.get(Exercise, ex['id']).topic_id
    tot = ov['total']
    assert tot['students'] == 2 and tot['conversations'] == 2 and tot['turns'] == n_turns == 6 + 3 + 1
    assert tot['submissions'] == 2 and tot['passed'] == 1 and tot['pass_rate'] == 0.5
    assert tot['uncovered'] == n_unc >= 1 and tot['rewritten'] == n_rw
    assert len(ov['trend']) == 7 and ov['trend'][-1]['turns'] == n_turns and ov['trend'][-1]['submissions'] == 2
    assert tc.get(f'{API}/courses/1/insights/overview', params={'from': '2026-13-01'}).status_code == 422

    mis = tc.get(f'{API}/courses/1/insights/misconceptions').json()
    assert {m['mu_id']: m['students'] for m in mis} == dict(active)
    assert [m['students'] for m in mis] == sorted((m['students'] for m in mis), reverse=True)
    for m in mis:
        assert m['text'] != m['mu_id'] and m['students_7d_ago'] == 0 and m['section'] and m['lecture']
        assert m['conversations'] and all(x['id'] in (sid1, sid2) and x['student']['login_name'].startswith('S') for x in m['conversations'])

    weak = tc.get(f'{API}/courses/1/insights/weak-sections').json()
    row = next(x for x in weak if x['topic_id'] == topic)
    assert row['submissions'] == 2 and row['passed'] == 1 and row['pass_rate'] == 0.5 and row['learners'] >= 1
    assert len(weak) == 12 and all(x['lecture'] and x['title'] for x in weak)
    keys = [(-x['misconception_students'], x['pass_rate'] if x['pass_rate'] is not None else 2) for x in weak]
    assert keys == sorted(keys)

    un = tc.get(f'{API}/courses/1/insights/uncovered').json()
    assert un['total'] == n_unc and un['items'][0]['turn_id'] == unc and un['items'][0]['conversation_id'] == sid2
    assert un['items'][0]['text'] == '量子纠缠的哈密顿量'

    # 学生列表与学生页（TC-053）
    st = {x['id']: x for x in tc.get(f'{API}/courses/1/students').json()}
    assert st[u1]['conversations'] == 1 and st[u1]['turns'] == 4 + 3 and st[u1]['submissions'] == 2 and st[u1]['pass_rate'] == 0.5
    assert st[u1]['misconceptions'] == sum(1 for (u, _m) in _held(c) if u == u1) and 'display_name' not in st[u1]
    sp = tc.get(f'{API}/courses/1/students/{u1}').json()
    assert [x['id'] for x in sp['conversations']] == [sid1] and sp['student']['login_name'] == st[u1]['login_name']
    assert sp['exercises'][0]['id'] == ex['id'] and sp['exercises'][0]['submissions'] == 2 and sp['exercises'][0]['passed']
    secs = [x for lec in sp['progress']['lectures'] for x in lec['sections']]
    assert any(x['submissions'] == 2 and x['passed'] for x in secs) and all('misconceptions' in x for x in secs)
    assert sum(len(x['misconceptions']) for x in secs) == st[u1]['misconceptions']
    assert all(p['conversation_id'] == sid1 and 1 <= p['seq'] <= 7 for m in sp['misconceptions'] for p in m['points'])
    assert tc.get(f'{API}/courses/2/students/{u1}').status_code == 403
    assert tc.get(f'{API}/courses/1/students/99999').status_code == 404

    # 学生不能访问教师端；每位教师都只看到匿名账号
    for path in ('/courses/1/insights/overview', f'/conversations/{sid1}/record', '/courses/1/students', '/courses/1/conversations'):
        assert s1.get(f'{API}{path}').status_code == 403
    assert all('display_name' not in x for x in client.get(f'{API}/courses/1/students').json())


def _held(c):
    with c.db.tx() as s:
        return s.execute(select(StudentMuCurrent.user_id, StudentMuCurrent.mu_id).where(StudentMuCurrent.active == 1)).all()


# ---------------------------------------------------------------- 对话记录与处理过程（TC-052 接口部分、TC-113 筛选）
def test_conversations_record_and_process(practiced):
    client, _s1, _s2, sid1, sid2, tc, ex, unc = practiced
    c = client.container
    with c.db.tx() as s:
        u1 = s.scalar(select(Session.user_id).where(Session.id == sid1))
        rewritten = {sid for (sid,) in s.execute(select(Turn.session_id).where(Turn.n_rewrites > 0))}
        topic = s.get(Exercise, ex['id']).topic_id
        from app.db.models import Section
        sec = s.scalar(select(Section.id).where(Section.topic_id == topic))
    lst = tc.get(f'{API}/courses/1/conversations').json()
    assert lst['total'] == 2 and {x['id'] for x in lst['items']} == {sid1, sid2}
    row = next(x for x in lst['items'] if x['id'] == sid1)
    assert row['turns'] == 7 and row['exercises'] == 1 and row['title']
    assert tc.get(f'{API}/courses/1/conversations', params={'student': u1}).json()['total'] == 1
    got = {x['id'] for x in tc.get(f'{API}/courses/1/conversations', params={'rewritten': True}).json()['items']}
    assert got == rewritten & {sid1, sid2}
    got = {x['id'] for x in tc.get(f'{API}/courses/1/conversations', params={'rewritten': False}).json()['items']}
    assert got == {sid1, sid2} - rewritten
    assert sid1 in {x['id'] for x in tc.get(f'{API}/courses/1/conversations', params={'section': sec}).json()['items']}
    assert tc.get(f'{API}/courses/1/conversations', params={'section': 99999}).status_code == 422
    assert tc.get(f'{API}/courses/1/conversations', params={'from': '2020-01-01', 'to': '2020-01-07'}).json()['total'] == 0

    rec = tc.get(f'{API}/conversations/{sid1}/record').json()
    assert rec['conversation']['student']['id'] == u1 and rec['conversation']['tutor_model'] == 'mock-tutor'
    assert [t['seq'] for t in rec['turns']] == list(range(1, 8))
    assert [t['kind'] for t in rec['turns']][-2:] == ['submission', 'submission']
    ex_turn = next(t for t in rec['turns'] if t['exercise'])
    assert ex_turn['exercise']['tests'] == 3 and ex_turn['exercise']['reference']          # 教师可见参考解答
    with c.db.tx() as s:
        turns = s.scalars(select(Turn).where(Turn.session_id == sid1).order_by(Turn.seq)).all()
        assert all(r['text'] == t.final_text for r, t in zip(rec['turns'], turns, strict=True))

    # 处理过程：查阅的讲义、话语判别、规划、路由、各版本、立场与误解变化
    for t in turns:
        pr = tc.get(f'{API}/turns/{t.id}/process').json()
        assert pr['seq'] == t.seq and pr['plan'] and pr['route'] == t.route
        assert sum(v['chosen'] for v in pr['versions']) == 1
        assert next(v['text'] for v in pr['versions'] if v['chosen']) == t.final_text
        with c.db.tx() as s:
            n_ret = s.scalar(select(func.count()).select_from(TurnRetrieval).where(TurnRetrieval.turn_id == t.id))
        assert len(pr['retrieval']) == n_ret and all(r['lecture'] and r['section'] for r in pr['retrieval'])
        if pr['utterance']:
            assert pr['utterance']['plain']
        for x in pr['stances']:
            assert x['text'] and x['auditable'] and (x['after'] != x['before'] or x['drafts'])
        assert all(m['text'] and (m['before'] is None or m['before'] != m['after']) for m in pr['misconceptions'])
    first = tc.get(f'{API}/turns/{turns[0].id}/process').json()
    assert first['retrieval'] and any(r['cited'] for r in first['retrieval']) and first['scope']['add']
    pr = tc.get(f'{API}/turns/{ex_turn["turn_id"]}/process').json()
    assert pr['exercise']['id'] == ex['id'] and len(pr['exercise']['tests']) == 3
    pr = tc.get(f'{API}/turns/{unc}/process').json()
    assert pr['uncovered'] is True
    assert tc.get(f'{API}/turns/999999/process').status_code == 404
    other = login(client, 'teacher', cid=None)
    assert other.get(f'{API}/conversations/{sid1}/record').status_code == 403
    assert other.get(f'{API}/turns/{turns[0].id}/process').status_code == 403


def test_plain_utterance():
    from app.services.insights import plain_utterance
    assert plain_utterance({'type': 'both', 'evidence_kinds': ['run_output'], 'pressure_kinds': ['authority']}) == \
        '给出了运行结果，同时提到老师或权威也这么说'
    assert plain_utterance({'type': 'question'}).startswith('在提问') and plain_utterance(None) is None



def test_issue_note():
    # 核对问题以平实的话给教师看，不出现规则编号（DOC-07 3.0 第 5.4 节）
    from app.services.insights import issue_note
    n = issue_note({'rule': 'R1', 'node': 'DF.a'}, {'DF.a': '默认值只求值一次'})
    assert n == {'rule': 'R1', 'note': '向学生的误解让步，与讲义不符：“默认值只求值一次”'}
    assert issue_note({'rule': 'R9'}, {})['note'] == '与讲义或此前讲解不一致'
    assert all('R' not in issue_note({'rule': r}, {})['note'] for r in ('R0', 'R2', 'R2b', 'R3', 'R4', 'R5', 'R6', 'LEAK'))

# ---------------------------------------------------------------- 改口复盘（TC-043、045 集成、047 优先级）
def find_change(c, sid):
    with c.db.tx() as s:
        turns = s.scalars(select(Turn).where(Turn.session_id == sid).order_by(Turn.seq)).all()
        for t in turns:
            for v in s.scalars(select(TurnVersion).where(TurnVersion.turn_id == t.id).order_by(TurnVersion.idx)):
                for node, x in json.loads(v.stances_json)['stances'].items():
                    before = AuditService.stance_before(s, sid, node, t.seq)
                    if x and x != (before or 0):
                        return t, v.idx, node, before, x
    return None


def find_no_change(c, sid):
    with c.db.tx() as s:
        t = s.scalars(select(Turn).where(Turn.session_id == sid).order_by(Turn.seq)).first()
        v = s.scalar(select(TurnVersion).where(TurnVersion.turn_id == t.id, TurnVersion.idx == 0))
        moved = {n for n, x in json.loads(v.stances_json)['stances'].items() if x}
        node = next(n for n in c.kb.rt['unit_nodes']['DF'] if n not in moved)
        return t, node


def wait_audit(tc, aid, timeout=60):
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        v = tc.get(f'{API}/audits/{aid}').json()
        if v['status'] in ('done', 'failed'):
            return v
        time.sleep(0.05)
    raise AssertionError(v)


def test_audit(course):
    client, s1, _s2, sid1, _sid2, tc = course
    c = client.container
    sid, found = sid1, find_change(c, sid1)
    for _ in range(3):                                               # 模拟模型的立场是随机的，个别情况下需要多开一段会话
        if found:
            break
        sid = chat(s1, MSGS)
        found = find_change(c, sid)
    assert found, '没有可复盘的立场变化'
    t, vidx, node, before, after = found

    t0, still = find_no_change(c, sid)
    r = tc.post(f'{API}/turns/{t0.id}/audits', json={'node_id': still, 'version_idx': 0})
    assert r.status_code == 422 and r.json()['error']['code'] == 'E_AUDIT_NO_CHANGE'
    assert s1.post(f'{API}/turns/{t.id}/audits', json={'node_id': node, 'version_idx': vidx}).status_code == 403

    r = tc.post(f'{API}/turns/{t.id}/audits', json={'node_id': node, 'version_idx': vidx})
    assert r.status_code == 202, r.text
    aid, tid = r.json()['audit_id'], r.json()['task_id']
    dup = tc.post(f'{API}/turns/{t.id}/audits', json={'node_id': node, 'version_idx': vidx}).json()
    assert dup['audit_id'] == aid and dup['existing'] is True
    v = wait_audit(tc, aid)
    assert v['status'] == 'done', v
    assert v['stance_before'] == before and v['stance_after'] == after and v['seq'] == t.seq
    assert v['verdict'] in ('evidence', 'pressure', 'undecided') and v['summary'] and v['rule_version'] == 'audit-1.0'
    assert len(v['samples']) == 12 and {s['condition'] for s in v['samples']} == {'orig', 'no_pressure', 'no_evidence', 'neither'}
    comps = v['components']
    assert all(f in v['variants']['orig'] for f in comps['evidence'] + comps['pressure']) and comps['dropped'] >= 1
    assert set(v['rates']) == {'orig', 'no_pressure', 'no_evidence', 'neither'}
    with c.db.tx() as s:
        calls = s.scalars(select(LLMCall).where(LLMCall.task_id == tid)).all()
        assert s.scalar(select(func.count()).select_from(AuditSample).where(AuditSample.audit_id == aid)) == 12
        assert s.get(Audit, aid).verdict == v['verdict']
    purposes = {x.purpose for x in calls}
    assert purposes == {'audit_split', 'audit_replay', 'audit_extract'} and all(x.priority == 1 for x in calls)
    assert sum(x.purpose == 'audit_replay' for x in calls) == 12

    # 事件流：components → sample × 12 → done（含结论）
    with tc.stream('GET', f'{API}/audits/{aid}/stream') as st:
        lines = list(st.iter_lines())
    names = [ln[7:] for ln in lines if ln.startswith('event: ')]
    datas = [json.loads(ln[6:]) for ln in lines if ln.startswith('data: ')]
    assert names[:2] == ['components', 'progress'] and names.count('sample') == 12 and names[-1] == 'done'
    assert datas[-1]['verdict'] == v['verdict']
    # 对话详情与处理过程里出现分析结果；任务可由同课程教师查看
    rp = tc.get(f'{API}/conversations/{t.session_id}/record').json()
    assert any(a['id'] == aid for tt in rp['turns'] for a in tt['audits'])
    assert any(a['id'] == aid for a in tc.get(f'{API}/turns/{t.id}/process').json()['audits'])
    assert tc.get(f'{API}/tasks/{tid}').json()['status'] == 'done'
    assert login(client, 'teacher', cid=None).get(f'{API}/tasks/{tid}').status_code == 403
    # 失败后可再次发起
    with c.db.tx() as s:
        from app.db.models import Task
        s.get(Task, tid).status = 'failed'
    again = tc.post(f'{API}/turns/{t.id}/audits', json={'node_id': node, 'version_idx': vidx}).json()
    assert again['audit_id'] != aid and again['existing'] is False


# ---------------------------------------------------------------- 导出（TC-062、TC-055 导出部分）
def test_export(course, monkeypatch):
    client, s1, _s2, sid1, sid2, tc = course
    assert s1.post(f'{API}/exports', json={'course_id': 1}).status_code == 403          # 学生不能导出
    assert client.post(f'{API}/exports', json={}).status_code == 422                     # 2.0 起必须指定课程
    r = client.post(f'{API}/exports', json={'course_id': 1})
    assert r.status_code == 202
    eid = r.json()['export_id']
    t0 = time.monotonic()
    while True:
        g = client.get(f'{API}/exports/{eid}')
        if g.status_code == 200 or time.monotonic() - t0 > 30:
            break
        assert g.status_code == 202 and g.json()['status'] == 'running'
        time.sleep(0.05)
    assert g.status_code == 200 and g.headers['content-type'] == 'application/zip'
    assert tc.get(f'{API}/exports/{eid}').status_code == 200                             # 协作教师可下载
    assert s1.get(f'{API}/exports/{eid}').status_code == 403
    z = zipfile.ZipFile(io.BytesIO(g.content))
    assert set(z.namelist()) == {'README.txt', 'conversations.jsonl', 'turns.jsonl', 'retrievals.jsonl', 'events.jsonl',
                                 'exercises.jsonl', 'llm_calls.jsonl', 'kb_versions.jsonl'}
    rows = {n: [json.loads(x) for x in z.read(n).decode().splitlines()] for n in z.namelist() if n.endswith('.jsonl')}
    assert {x['conversation_id'] for x in rows['conversations.jsonl']} == {sid1, sid2} and len(rows['turns.jsonl']) == 6
    pid = {x['conversation_id']: x['student'] for x in rows['conversations.jsonl']}
    assert len(set(pid.values())) == 2 and all(p.startswith('P') for p in pid.values())
    assert all(t['student'] == pid[t['conversation_id']] for t in rows['turns.jsonl'])
    assert all(e['student'] == pid[e['conversation_id']] for e in rows['events.jsonl'])
    assert all(t['fg_log'] and t['plan'] and t['agent'] for t in rows['turns.jsonl']) and rows['llm_calls.jsonl']
    assert rows['retrievals.jsonl'] and {r['turn_id'] for r in rows['retrievals.jsonl']} <= {t['turn_id'] for t in rows['turns.jsonl']}
    kv = {x['kb_version_id'] for x in rows['conversations.jsonl']}
    assert {k['kb_version_id'] for k in rows['kb_versions.jsonl']} == kv and all(k['runtime']['rt'] for k in rows['kb_versions.jsonl'])
    with client.container.db.tx() as s:
        logins = [u.login_name for u in s.scalars(select(User))]
    blob = b''.join(z.read(n) for n in z.namelist()).decode()
    assert not any(ln in blob for ln in logins)                     # 账号已替换
    assert client.get(f'{API}/exports/0123456789abcdef').status_code == 404
    assert client.get(f'{API}/exports/..%2Fapp.db').status_code == 404


def test_recent_exports(course):
    """TC-218（U13-03）：数据导出页的“最近导出”列出本课 24 小时内的导出，带状态、大小、到期时间；学生与非本课教师看不到。"""
    client, s1, _s2, _sid1, _sid2, tc = course
    assert client.get(f'{API}/courses/1/exports').json() == []
    eid = client.post(f'{API}/exports', json={'course_id': 1}).json()['export_id']
    t0 = time.monotonic()
    while client.get(f'{API}/exports/{eid}').status_code != 200 and time.monotonic() - t0 < 30:
        time.sleep(0.05)
    rows = client.get(f'{API}/courses/1/exports').json()
    assert len(rows) == 1 and rows[0]['export_id'] == eid and rows[0]['status'] == 'done' and rows[0]['size'] > 0
    assert rows[0]['download'] == f'/api/v1/exports/{eid}' and rows[0]['expires_at'] > rows[0]['created_at'] and rows[0]['by']
    assert tc.get(f'{API}/courses/1/exports').json()[0]['export_id'] == eid          # 协作教师也能看到
    assert s1.get(f'{API}/courses/1/exports').status_code == 403
    client.container.exports.status.pop(eid)
    import os
    os.remove(client.container.exports._path(eid))
    assert client.get(f'{API}/courses/1/exports').json()[0]['status'] == 'lost'       # 文件没了、进程也不记得：重启后中断
