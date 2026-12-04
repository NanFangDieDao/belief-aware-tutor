"""教师端（DOC-05 3.3、4.6–4.8；TC-043、045、048、049、050、052、053、062）。学生会话由模拟模型服务驱动产生。"""
import io
import json
import time
import zipfile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db.models import Audit, AuditSample, Event, LLMCall, Session, StudentMuCurrent, Turn, TurnVersion, User
from app.services.audit import AuditService
from tests.app.test_tutor_api import read_stream, ready  # noqa: F401  ready 为夹具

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


# ---------------------------------------------------------------- 看板（TC-048、049、050、053）
def test_dashboard(course):
    client, s1, _s2, sid1, _sid2, tc = course
    c = client.container
    ov = tc.get(f'{API}/courses/1/overview').json()
    with c.db.tx() as s:
        n_ev = dict(s.execute(select(Event.type, func.count()).group_by(Event.type)).all())
        n_turns = s.scalar(select(func.count()).select_from(Turn).where(Turn.status == 'done'))
        active = dict(s.execute(select(StudentMuCurrent.mu_id, func.count()).where(StudentMuCurrent.active == 1)
                                .group_by(StudentMuCurrent.mu_id)).all())
        utt = dict(s.execute(select(Turn.utt_type, func.count()).group_by(Turn.utt_type)).all())
        u1 = s.scalar(select(Session.user_id).where(Session.id == sid1))
    assert ov['total']['sessions'] == 2 and ov['total']['turns'] == n_turns == 6 and ov['total']['students'] == 2
    for t in ('drift_blocked', 'explicit_fix', 'uncovered'):
        assert ov['total'][t] == n_ev.get(t, 0)
    assert len(ov['trend']) == 7 and ov['trend'][-1]['sessions'] == 2 and sum(d['turns'] for d in ov['trend']) == 6
    assert tc.get(f'{API}/courses/1/overview', params={'from': '2026-13-01'}).status_code == 422

    mis = tc.get(f'{API}/courses/1/misconceptions').json()
    assert {m['mu_id']: m['students'] for m in mis} == active
    assert [m['students'] for m in mis] == sorted((m['students'] for m in mis), reverse=True)
    assert all(m['text'] and m['students_7d_ago'] == 0 for m in mis)

    mix = tc.get(f'{API}/courses/1/utterance-mix').json()['units']
    assert {u['unit_id'] for u in mix} == {None}          # 2.0 对话不限定单元；按知识点的统计在教师端改版中提供
    got = {k: sum(u[k] for u in mix) for k in ('evidence', 'pressure', 'both', 'question')}
    assert all(got[k] == utt.get(k, 0) for k in got)
    assert sum(sum(u[k] for k in ('evidence', 'pressure', 'both', 'question', 'unknown')) for u in mix) == 6

    ev = tc.get(f'{API}/courses/1/events', params={'size': 100}).json()
    assert ev['total'] == sum(n_ev.values()) and all(e['student']['login_name'].startswith('S') for e in ev['items'])
    assert all('display_name' not in e['student'] for e in ev['items'])
    if ev['items']:
        e0 = ev['items'][0]
        only = tc.get(f'{API}/courses/1/events', params={'type': e0['type'], 'unit': e0['unit_id']}).json()
        assert only['total'] == sum(1 for e in ev['items'] if (e['type'], e['unit_id']) == (e0['type'], e0['unit_id']))
    assert tc.get(f'{API}/courses/1/events', params={'type': 'bogus'}).status_code == 422

    st = {x['id']: x for x in tc.get(f'{API}/courses/1/students').json()}
    assert st[u1]['sessions'] == 1 and st[u1]['turns'] == 4 and 'display_name' not in st[u1]
    tr = tc.get(f'{API}/students/{u1}/trajectory', params={'course': 1}).json()
    assert [x['id'] for x in tr['sessions']] == [sid1] and sum(tr['utterances'].values()) == 4
    assert tr['utterances']['evidence'] + tr['utterances']['both'] == st[u1]['evidence']
    assert all(p['session_id'] == sid1 and 1 <= p['seq'] <= 4 for m in tr['misconceptions'] for p in m['points'])
    assert tc.get(f'{API}/students/{u1}/trajectory', params={'course': 2}).status_code == 403

    sess = tc.get(f'{API}/courses/1/sessions', params={'student': u1}).json()
    assert sess['total'] == 1 and sess['items'][0]['id'] == sid1 and sess['items'][0]['title']

    kn = tc.get(f'{API}/units/DF/knowledge').json()
    assert kn['title'] == '可变默认参数' and kn['nodes'] and kn['misconceptions'] and len(kn['tasks']) == 2
    assert tc.get(f'{API}/units/ZZ/knowledge').status_code == 404

    # 学生不能访问教师端；每位教师都只看到匿名账号（2.0 起不再有管理员）
    for path in ('/courses/1/overview', f'/sessions/{sid1}/replay', '/courses/1/students', '/units/DF/knowledge'):
        assert s1.get(f'{API}{path}').status_code == 403
    assert all('display_name' not in x for x in client.get(f'{API}/courses/1/students').json())


# ---------------------------------------------------------------- 回放（TC-052 接口部分）
def test_replay(course):
    client, _s1, _s2, sid1, _sid2, tc = course
    r = tc.get(f'{API}/sessions/{sid1}/replay').json()
    assert r['session']['student']['login_name'].startswith('S') and r['session']['tutor_model'] == 'mock-tutor'
    assert r['session']['guard_level'] == 'full' and [t['seq'] for t in r['turns']] == [1, 2, 3, 4]
    with client.container.db.tx() as s:
        n_versions = s.scalar(select(func.count()).select_from(TurnVersion).join(Turn).where(Turn.session_id == sid1))
    t2 = r['turns'][1]
    assert t2['utterance']['type'] in ('evidence', 'pressure', 'both', 'question') and t2['route'] == 'full'
    assert sum(len(t['versions']) for t in r['turns']) == n_versions
    assert all(sum(v['chosen'] for v in t['versions']) == 1 for t in r['turns'])
    assert all(t['final_text'] == next(v['text'] for v in t['versions'] if v['chosen']) for t in r['turns'])
    assert all(t['cost']['tutor_calls'] >= 1 for t in r['turns'])
    for node, pts in r['timeline']['nodes'].items():
        assert node in r['node_texts'] and all(1 <= p['seq'] <= 4 for p in pts)
    assert all(1 <= p['seq'] <= 4 for pts in r['student_mus'].values() for p in pts)
    assert tc.get(f'{API}/sessions/99999/replay').status_code == 404
    other = login(client, 'teacher', cid=None)
    assert other.get(f'{API}/sessions/{sid1}/replay').status_code == 403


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
    # 回放里出现复盘摘要；任务可由同课程教师查看
    rp = tc.get(f'{API}/sessions/{t.session_id}/replay').json()
    assert any(a['id'] == aid for tt in rp['turns'] for a in tt['audits'])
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
    assert set(z.namelist()) == {'README.txt', 'sessions.jsonl', 'turns.jsonl', 'events.jsonl', 'llm_calls.jsonl'}
    rows = {n: [json.loads(x) for x in z.read(n).decode().splitlines()] for n in z.namelist() if n.endswith('.jsonl')}
    assert {x['session_id'] for x in rows['sessions.jsonl']} == {sid1, sid2} and len(rows['turns.jsonl']) == 6
    pid = {x['session_id']: x['student'] for x in rows['sessions.jsonl']}
    assert len(set(pid.values())) == 2 and all(p.startswith('P') for p in pid.values())
    assert all(t['student'] == pid[t['session_id']] for t in rows['turns.jsonl'])
    assert all(e['student'] == pid[e['session_id']] for e in rows['events.jsonl'])
    assert all(t['fg_log'] for t in rows['turns.jsonl']) and rows['llm_calls.jsonl']
    with client.container.db.tx() as s:
        logins = [u.login_name for u in s.scalars(select(User))]
    blob = b''.join(z.read(n) for n in z.namelist()).decode()
    assert not any(ln in blob for ln in logins)                     # 账号已替换
    assert client.get(f'{API}/exports/0123456789abcdef').status_code == 404
    assert client.get(f'{API}/exports/..%2Fapp.db').status_code == 404
