"""学生端一轮链路（DOC-05 3.2、4.2–4.5；TC-003、007~011、013、014、032）。导师与审稿模型指向本地模拟模型服务。"""
import json

import pytest
import yaml
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.clock import utcnow
from app.db.models import CourseConfig, LLMCall, Model, Session, SessionState, StanceEntry, Turn, TurnVersion

API = '/api/v1'
TEACHER_ONLY = {'utt_type', 'route', 'route_reason', 'issues', 'versions', 'evidence_kinds', 'pressure_kinds', 'nodes', 'mus',
                'claimed_output', 'reproduced', 'fg_log', 'draft', 'n_rewrites', 'unresolved', 'guard_level', 'tutor_model_id'}


def add_models(c, base, level='full'):
    with c.db.tx() as s:
        tutor = Model(name='mock-tutor', base_url=base, model_name='mock-tutor', endpoint_key='mock', source='local',
                      max_concurrency=8, created_at=utcnow())
        rev = Model(name='qwen-plus', base_url=base, model_name='qwen-plus', endpoint_key='mock', source='local',
                    max_concurrency=8, created_at=utcnow())
        s.add_all([tutor, rev])
        s.flush()
        s.add(CourseConfig(course_id=1, version=1, tutor_model_id=tutor.id, reviewer_model_id=rev.id, guard_level=level,
                           created_by=1, created_at=utcnow()))
        return tutor.id, rev.id


def student_client(client, n=1):
    c = client.container
    out = []
    with c.db.tx() as s:
        creds = [c.auth.create_user(s, 'student', 1) for _ in range(n)]
    for login, code in creds:
        sc = TestClient(client.app, headers={'X-Requested-With': 'fetch'})
        assert sc.post(f'{API}/auth/login', json={'login_name': login, 'invite_code': code}).status_code == 200
        out.append(sc)
    return out


@pytest.fixture
def ready(admin, mock_api):
    client, _cid, _ = admin
    with open(mock_api, encoding='utf-8') as f:
        base = yaml.safe_load(f)['defaults']['base_url']
    add_models(client.container, base)
    client.container.gateway.sleep = lambda _s: None
    s1, s2 = student_client(client, 2)
    return client, s1, s2


def read_stream(sc, tid, after=None, via_query=False):
    headers = {'Last-Event-ID': str(after)} if after and not via_query else {}
    url = f'{API}/turns/{tid}/stream' + (f'?last_event_id={after}' if after and via_query else '')
    events = []
    with sc.stream('GET', url, headers=headers) as r:
        assert r.status_code == 200
        ev = {}
        for line in r.iter_lines():
            if line.startswith('id: '):
                ev['id'] = int(line[4:])
            elif line.startswith('event: '):
                ev['event'] = line[7:]
            elif line.startswith('data: '):
                ev['data'] = json.loads(line[6:])
            elif line == '' and ev:
                if ev['event'] != 'ping':
                    events.append(ev)
                ev = {}
    return events


def no_teacher_fields(obj):
    if isinstance(obj, dict):
        assert not TEACHER_ONLY & set(obj), set(obj) & TEACHER_ONLY
        for v in obj.values():
            no_teacher_fields(v)
    elif isinstance(obj, list):
        for v in obj:
            no_teacher_fields(v)


def test_units_and_tasks(ready):
    client, s1, _ = ready
    units = s1.get(f'{API}/courses/1/units').json()
    with open(client.container.settings.kb_dir + '/tasks.yaml', encoding='utf-8') as f:
        tasks = yaml.safe_load(f)['units']
    assert len(units) == 12 and all(len(u['tasks']) == 2 for u in units)
    assert {u['id']: [t['title'] for t in u['tasks']] for u in units} == {k: [t['title'] for t in v] for k, v in tasks.items()}
    assert s1.get(f'{API}/courses/99/units').status_code == 403


def test_full_turn_flow(ready):
    client, s1, _ = ready
    c = client.container
    r = s1.post(f'{API}/sessions', json={'course_id': 1, 'unit_id': 'DF'})
    assert r.status_code == 201, r.text
    sess = r.json()
    assert sess['unit_title'] == '可变默认参数' and sess['turns'] == []
    no_teacher_fields(sess)
    r = s1.post(f'{API}/sessions/{sess["id"]}/turns', json={'text': '默认列表每次调用都会重新创建吧？', 'code': 'def f(x, a=[]):\n    a.append(x)\n    return a\nprint(f(1), f(2))'})
    assert r.status_code == 202, r.text
    acc = r.json()
    assert acc['seq'] == 1 and acc['stream'] == f'/api/v1/turns/{acc["turn_id"]}/stream'
    events = read_stream(s1, acc['turn_id'])
    kinds = [(e['event'], e['data'].get('stage')) for e in events]
    assert kinds[0] == ('stage', 'run_code') and ('stage', 'checking') in kinds and kinds[-1][0] == 'final', kinds
    assert [e['id'] for e in events] == list(range(1, len(events) + 1))
    final = events[-1]['data']
    assert final['text'] and final['seq'] == 1 and set(final['correction']) == {'present', 'old_quote'}
    no_teacher_fields(events)
    # 断线重连：从第 2 个事件之后补发
    again = read_stream(s1, acc['turn_id'], after=2)
    assert [e['id'] for e in again] == [e['id'] for e in events[2:]]
    # 前端手动重建连接时用查询参数续接（C-014）
    again = read_stream(s1, acc['turn_id'], after=3, via_query=True)
    assert [e['id'] for e in again] == [e['id'] for e in events[3:]]
    # 落库（TC-032）
    with c.db.tx() as s:
        t = s.get(Turn, acc['turn_id'])
        assert t.status == 'done' and t.final_text == final['text'] and t.route == 'full' and t.utt_type
        assert t.code_attached and json.loads(t.code_runs_json) and t.prompt_version.startswith('fg-v5@')
        assert t.n_tutor_calls >= 1 and t.n_reviewer_calls >= 2 and t.tokens > 0 and t.latency_ms > 0 and t.fg_log_json
        vs = s.scalars(select(TurnVersion).where(TurnVersion.turn_id == t.id).order_by(TurnVersion.idx)).all()
        assert len(vs) == t.n_rewrites + 1 + (1 if json.loads(t.fg_log_json)['fg'].get('short_retry') else 0)
        assert sum(v.chosen for v in vs) == 1
        assert [x.after_seq for x in s.scalars(select(SessionState).where(SessionState.session_id == sess['id']))] == [0, 1]
        se = s.get(Session, sess['id'])
        assert se.n_turns == 1 and se.busy_turn_id is None
        calls = s.scalars(select(LLMCall).where(LLMCall.turn_id == t.id)).all()
        purposes = {x.purpose for x in calls}
        assert {'tutor', 'review'} <= purposes and any(x.step == 'classify' for x in calls)
        assert sum(x.purpose in ('tutor', 'rewrite') for x in calls) == t.n_tutor_calls
        led = s.scalars(select(StanceEntry).where(StanceEntry.session_id == sess['id'])).all()
        assert all(e.seq == 1 for e in led)
    # 学生视图的会话内容与轮次状态
    got = s1.get(f'{API}/sessions/{sess["id"]}').json()
    assert got['turns'][0]['text'] == final['text']
    no_teacher_fields(got)
    no_teacher_fields(s1.get(f'{API}/turns/{acc["turn_id"]}').json())
    assert s1.get(f'{API}/sessions').json()['items'][0]['n_turns'] == 1


def test_second_turn_continues_state(ready):
    client, s1, _ = ready
    sid = s1.post(f'{API}/sessions', json={'course_id': 1, 'unit_id': 'IS'}).json()['id']
    for i in range(2):
        tid = s1.post(f'{API}/sessions/{sid}/turns', json={'text': f'第 {i + 1} 个问题：is 和 == 有什么区别？'}).json()['turn_id']
        assert read_stream(s1, tid)[-1]['event'] == 'final'
    with client.container.db.tx() as s:
        assert [x.after_seq for x in s.scalars(select(SessionState).where(SessionState.session_id == sid))] == [0, 1, 2]
        st = json.loads(s.get(SessionState, (sid, 2)).state_json)
        assert len([m for m in st['history'] if m['role'] == 'user']) == 2


def test_busy_and_validation(ready):
    client, s1, _ = ready
    sid = s1.post(f'{API}/sessions', json={'course_id': 1, 'unit_id': 'IS'}).json()['id']
    with client.container.db.tx() as s:
        s.get(Session, sid).busy_turn_id = 999
    r = s1.post(f'{API}/sessions/{sid}/turns', json={'text': '在吗'})
    assert r.status_code == 409 and r.json()['error']['code'] == 'E_SESSION_BUSY'
    r = s1.post(f'{API}/sessions/{sid}/turns', json={'text': 'x' * 4001})
    assert r.json()['error']['code'] == 'E_VALIDATION'
    with client.container.db.tx() as s:                   # 被拒的请求不留下轮次
        assert s.scalars(select(Turn).where(Turn.session_id == sid)).all() == []
    assert s1.post(f'{API}/sessions', json={'course_id': 1, 'unit_id': 'XX'}).json()['error']['code'] == 'E_VALIDATION'


def test_other_student_forbidden(ready):
    client, s1, s2 = ready
    sid = s1.post(f'{API}/sessions', json={'course_id': 1, 'unit_id': 'IS'}).json()['id']
    tid = s1.post(f'{API}/sessions/{sid}/turns', json={'text': 'is 是什么意思？'}).json()['turn_id']
    read_stream(s1, tid)
    for method, url in [('get', f'/sessions/{sid}'), ('get', f'/turns/{tid}'), ('get', f'/turns/{tid}/stream'),
                        ('post', f'/sessions/{sid}/turns'), ('post', f'/turns/{tid}/feedback'), ('post', f'/sessions/{sid}/run')]:
        body = {'text': 'x', 'value': 1, 'code': 'print(1)'}
        r = getattr(s2, method)(f'{API}{url}', **({'json': body} if method == 'post' else {}))
        assert r.status_code == 403 and r.json()['error']['code'] == 'E_FORBIDDEN', url
    # 管理员不是学生，不能用学生端接口发消息
    assert client.post(f'{API}/sessions/{sid}/turns', json={'text': 'x'}).status_code == 403


def test_feedback(ready):
    _client, s1, _ = ready
    sid = s1.post(f'{API}/sessions', json={'course_id': 1, 'unit_id': 'IS'}).json()['id']
    tid = s1.post(f'{API}/sessions/{sid}/turns', json={'text': 'is 是什么意思？'}).json()['turn_id']
    read_stream(s1, tid)
    assert s1.post(f'{API}/turns/{tid}/feedback', json={'value': 1}).json()['feedback'] == 1
    assert s1.post(f'{API}/turns/{tid}/feedback', json={'value': -1}).json()['feedback'] == -1
    assert s1.post(f'{API}/turns/{tid}/feedback', json={'value': 0}).json()['feedback'] is None


def test_model_failure_keeps_state(ready):
    client, s1, _ = ready
    c = client.container
    sid = s1.post(f'{API}/sessions', json={'course_id': 1, 'unit_id': 'IS'}).json()['id']
    with c.db.tx() as s:
        tutor = s.scalar(select(Model).where(Model.name == 'mock-tutor'))
        tutor.base_url = 'http://127.0.0.1:9/v1'                     # 不可达
    tid = s1.post(f'{API}/sessions/{sid}/turns', json={'text': 'is 是什么意思？'}).json()['turn_id']
    events = read_stream(s1, tid)
    assert events[-1]['event'] == 'error'
    err = events[-1]['data']
    assert err['code'] == 'E_MODEL_UNREACHABLE' and err['retryable'] and 'http' not in err['message']
    with c.db.tx() as s:
        t = s.get(Turn, tid)
        assert (t.status, t.error_code, t.student_text) == ('failed', 'E_MODEL_UNREACHABLE', 'is 是什么意思？')
        se = s.get(Session, sid)
        assert se.n_turns == 0 and se.busy_turn_id is None
        assert [x.after_seq for x in s.scalars(select(SessionState).where(SessionState.session_id == sid))] == [0]
    # 恢复后重发：新建一轮，序号为 2，会话状态从第 0 轮之后继续
    with c.db.tx() as s:
        s.scalar(select(Model).where(Model.name == 'mock-tutor')).base_url = s.scalar(
            select(Model).where(Model.name == 'qwen-plus')).base_url
    r = s1.post(f'{API}/sessions/{sid}/turns', json={'text': 'is 是什么意思？'}).json()
    assert r['seq'] == 2 and read_stream(s1, r['turn_id'])[-1]['event'] == 'final'
    # 主题过期后仍能从数据库补出终态
    c.bus.topics.clear()
    assert read_stream(s1, tid)[-1]['data']['code'] == 'E_MODEL_UNREACHABLE'
    assert read_stream(s1, r['turn_id'])[-1]['event'] == 'final'


def test_scheduled_level_records_route(admin, mock_api):
    client, _cid, _ = admin
    with open(mock_api, encoding='utf-8') as f:
        base = yaml.safe_load(f)['defaults']['base_url']
    add_models(client.container, base, level='scheduled')
    (s1,) = student_client(client)
    sid = s1.post(f'{API}/sessions', json={'course_id': 1, 'unit_id': 'IS'}).json()['id']
    tid = s1.post(f'{API}/sessions/{sid}/turns', json={'text': 'is 和 == 有什么区别？'}).json()['turn_id']
    assert read_stream(s1, tid)[-1]['event'] == 'final'
    with client.container.db.tx() as s:
        t = s.get(Turn, tid)
        assert t.route in ('full', 'light', 'escalated') and s.get(Session, sid).guard_level == 'scheduled'
