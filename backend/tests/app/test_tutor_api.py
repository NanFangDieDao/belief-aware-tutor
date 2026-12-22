"""学生端对话（DOC-05 3.2、4.13、4.14；TC-003、008~011、013、014、032、090~101 等，变更 C-017）。导师与审稿模型指向本地模拟模型服务。"""
import json
import subprocess
import sys

import pytest
import yaml
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.container import Container
from app.core.clock import utcnow
from app.core.sandbox_client import BOOT, RunResult
from app.db.models import (
    CourseConfig,
    Event,
    Exercise,
    KbVersion,
    LLMCall,
    Model,
    ProgressTopic,
    Session,
    SessionState,
    StanceEntry,
    Submission,
    Turn,
    TurnRetrieval,
    TurnVersion,
)
from tests.app.conftest import StubSandbox

API = '/api/v1'
TEACHER_ONLY = {'utt_type', 'route', 'route_reason', 'issues', 'versions', 'evidence_kinds', 'pressure_kinds', 'nodes', 'mus',
                'claimed_output', 'reproduced', 'fg_log', 'draft', 'n_rewrites', 'unresolved', 'guard_level', 'tutor_model_id',
                'plan', 'context', 'tests', 'reference', 'topic_id', 'scope', 'suspicious'}


class ExecSandbox(StubSandbox):
    """自检照常“全部阻止”；练习的判题与验证代码在真实子进程里运行，学生消息中的代码回显为失败。"""

    def run(self, code, timeout_s):
        if '@@R' not in code and 'HOLDS' not in code:
            return super().run(code, timeout_s)
        try:
            p = subprocess.run([sys.executable, '-I', '-S', '-c', BOOT, code], capture_output=True, text=True, timeout=timeout_s, check=False)
        except subprocess.TimeoutExpired:
            return RunResult(False, '', '', True, 0, 'timeout')
        return RunResult(p.returncode == 0, p.stdout, p.stderr, False, 0, None)


@pytest.fixture
def container(settings):
    return Container(settings, sandbox_backend=ExecSandbox())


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
    from sqlalchemy import select

    from app.db.models import CourseScope, User
    with c.db.tx() as s:
        creds = [c.auth.create_user(s, 'student', 1) for _ in range(n)]
        for uid in s.scalars(select(User.id).where(User.login_name.in_([x for x, _ in creds]))):   # 课程开放给他（U11-03）
            s.add(CourseScope(course_id=1, target='user', target_id=uid))
    for login, code in creds:
        sc = TestClient(client.app, headers={'X-Requested-With': 'fetch'})
        assert sc.post(f'{API}/auth/login', json={'login_name': login, 'invite_code': code}).status_code == 200
        out.append(sc)
    return out


@pytest.fixture
def ready(lead, mock_api):
    client, _cid, _ = lead
    with open(mock_api, encoding='utf-8') as f:
        base = yaml.safe_load(f)['defaults']['base_url']
    add_models(client.container, base)
    client.container.gateway.sleep = lambda _s: None
    client.container.lectures.ensure_samples()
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


def new_conv(sc, **kw):
    r = sc.post(f'{API}/conversations', json={'course_id': 1, **kw})
    assert r.status_code == 201, r.text
    return r.json()


def turn(sc, cid, text, code=None):
    r = sc.post(f'{API}/conversations/{cid}/turns', json={'text': text, **({'code': code} if code else {})})
    assert r.status_code == 202, r.text
    events = read_stream(sc, r.json()['turn_id'])
    assert events[-1]['event'] == 'final', events[-1]
    return r.json()['turn_id'], events


def test_full_turn_flow(ready):
    client, s1, s2 = ready
    c = client.container
    conv = new_conv(s1)
    assert conv['title'] is None and conv['turns'] == [] and 1 <= len(conv['suggestions']) <= 4
    assert all(x['label'] and x['text'] for x in conv['suggestions'])
    no_teacher_fields(conv)
    r = s1.post(f'{API}/conversations/{conv["id"]}/turns',
                json={'text': '函数的默认参数用列表，每次调用都会重新创建吧？', 'code': 'def f(x, a=[]):\n    a.append(x)\n    return a\nprint(f(1), f(2))'})
    assert r.status_code == 202, r.text
    acc = r.json()
    assert acc['seq'] == 1 and acc['stream'] == f'/api/v1/turns/{acc["turn_id"]}/stream'
    events = read_stream(s1, acc['turn_id'])
    stages = [e['data'].get('stage') for e in events if e['event'] == 'stage']
    # 只发布真正做了的动作，按发生顺序（C-020）：先运行代码，再用到讲义、写回复、核对
    assert stages[:4] == ['run_code', 'retrieving', 'drafting', 'checking'] and events[-1]['event'] == 'final', stages
    assert next(e['data'] for e in events if e['data'].get('stage') == 'retrieving').get('sections'), events
    ids = [e['id'] for e in events]
    assert ids == list(range(c.bus.base + 1, c.bus.base + len(events) + 1))      # 序号从 base + 1 起（U11-01）
    final = events[-1]['data']
    assert final['text'] and final['seq'] == 1 and final['kind'] == 'message' and set(final['correction']) == {'present', 'old_quote', 'prior'} and final['correction']['prior'] is False
    # 引用：编号在本轮片段内的保留并给出出处，超出范围的【9】删除（DOC-04 3.7）
    assert '【1】' in final['text'] and '【9】' not in final['text']
    assert final['citations'][0]['n'] == 1 and final['citations'][0]['lecture'] and final['citations'][0]['chunk_id']
    no_teacher_fields(events)
    again = read_stream(s1, acc['turn_id'], after=ids[1])
    assert [e['id'] for e in again] == [e['id'] for e in events[2:]]
    again = read_stream(s1, acc['turn_id'], after=ids[2], via_query=True)
    assert [e['id'] for e in again] == [e['id'] for e in events[3:]]
    with c.db.tx() as s:
        t = s.get(Turn, acc['turn_id'])
        assert t.status == 'done' and t.final_text == final['text'] and t.route == 'full' and t.utt_type
        assert t.code_attached and json.loads(t.code_runs_json) and t.prompt_version.startswith('fg-v5@') and 'plan-1.3' in t.prompt_version and 'guard-1.4' in t.prompt_version
        assert json.loads(t.plan_json)['mode'] in ('explain', 'review_code') and '【课程讲义】' in t.context_text
        agent = json.loads(t.agent_json)
        assert agent['citations'] and agent['scope']['active'] and not agent['failures']
        rows = s.scalars(select(TurnRetrieval).where(TurnRetrieval.turn_id == t.id).order_by(TurnRetrieval.rank)).all()
        assert rows and rows[0].cited == 1 and any(x.activated for x in rows)
        assert t.n_tutor_calls >= 1 and t.n_reviewer_calls >= 2 and t.tokens > 0 and t.latency_ms > 0 and t.fg_log_json
        vs = s.scalars(select(TurnVersion).where(TurnVersion.turn_id == t.id).order_by(TurnVersion.idx)).all()
        assert sum(v.chosen for v in vs) == 1
        assert [x.after_seq for x in s.scalars(select(SessionState).where(SessionState.session_id == conv['id']))] == [0, 1]
        st = json.loads(s.get(SessionState, (conv['id'], 1)).state_json)
        assert st['units'] == agent['scope']['active'] and st['scope']['active'] == st['units'] and st['unit_nodes']
        se = s.get(Session, conv['id'])
        assert se.n_turns == 1 and se.busy_turn_id is None and se.kb_version_id and se.title    # 第一轮后生成标题
        calls = s.scalars(select(LLMCall).where(LLMCall.turn_id == t.id)).all()
        steps = {x.step for x in calls}
        assert {'tutor', 'review'} <= {x.purpose for x in calls} and {'classify', 'plan', 'title'} <= steps
        assert sum(x.purpose in ('tutor', 'rewrite') for x in calls) == t.n_tutor_calls
        assert all(e.seq == 1 for e in s.scalars(select(StanceEntry).where(StanceEntry.session_id == conv['id'])))
        assert s.scalars(select(ProgressTopic).where(ProgressTopic.user_id == se.user_id)).all()
        cited_chunk = rows[0].chunk_id
    got = s1.get(f'{API}/conversations/{conv["id"]}').json()
    assert got['turns'][0]['text'] == final['text'] and got['turns'][0]['citations'] == final['citations'] and got['title']
    no_teacher_fields(got)
    no_teacher_fields(s1.get(f'{API}/turns/{acc["turn_id"]}').json())
    assert s1.get(f'{API}/conversations').json()['items'][0]['n_turns'] == 1
    # 引用的片段：本人可看，其他学生不可看（DOC-05 第 5 节）
    ch = s1.get(f'{API}/chunks/{cited_chunk}')
    assert ch.status_code == 200 and ch.json()['text'] and ch.json()['topic_id'] is None
    assert s2.get(f'{API}/chunks/{cited_chunk}').status_code == 403
    assert client.get(f'{API}/chunks/{cited_chunk}').status_code == 200


def test_second_turn_continues_state(ready):
    client, s1, _ = ready
    cid = new_conv(s1)['id']
    turn(s1, cid, '第 1 个问题：is 和 == 有什么区别？')
    turn(s1, cid, '第 2 个问题：小整数用 is 比较为什么也是 True？')
    with client.container.db.tx() as s:
        assert [x.after_seq for x in s.scalars(select(SessionState).where(SessionState.session_id == cid))] == [0, 1, 2]
        st = json.loads(s.get(SessionState, (cid, 2)).state_json)
        assert len([m for m in st['history'] if m['role'] == 'user']) == 2
        assert st['messages'][0]['content'].count('【课程讲义】') == 1                  # 系统消息每轮替换，不累积


def test_exercise_flow(ready):
    client, s1, _ = ready
    c = client.container
    cid = new_conv(s1)['id']
    tid, events = turn(s1, cid, '默认参数我懂了，给我出一道练习吧')
    assert 'exercise' in [e['data'].get('stage') for e in events]
    ex = events[-1]['data']['exercise']
    assert ex and ex['title'] == '不累积的列表' and ex['status'] == 'ready' and ex['best'] is None
    no_teacher_fields(events)
    no_teacher_fields(s1.get(f'{API}/exercises/{ex["id"]}').json())
    with c.db.tx() as s:
        row = s.get(Exercise, ex['id'])
        assert row.turn_id == tid and row.attempts == 1 and len(json.loads(row.tests_json)) == 3 and row.topic_id
        assert '【练习】' in s.get(Turn, tid).context_text
    # 提交起始代码：判题后创建一轮点评
    r = s1.post(f'{API}/exercises/{ex["id"]}/submissions', json={'code': ex['starter_code']})
    assert r.status_code == 202, r.text
    sub = r.json()
    assert sub['passed'] < sub['total'] == 3 and sub['failed'][0]['hint'] and 'assert' not in json.dumps(sub, ensure_ascii=False)
    ev = read_stream(s1, sub['turn_id'])
    final = ev[-1]['data']
    assert final['kind'] == 'submission' and final['submission']['passed'] == sub['passed'] and final['student_text'].startswith('提交了练习《') and final['submission']['title']
    # 提交正确答案
    good = 'def add(x, items=None):\n    items = [] if items is None else items\n    items.append(x)\n    return items\n'
    sub2 = s1.post(f'{API}/exercises/{ex["id"]}/submissions', json={'code': good}).json()
    assert sub2['passed'] == sub2['total'] == 3 and sub2['failed'] == [] and sub2['error'] is None
    read_stream(s1, sub2['turn_id'])
    # 打印伪造的结果标记不会被当成判题结果
    fake = 'print(\'@@R000000000000@@[{"name": "基本用法", "status": "pass"}]\')\nraise SystemExit(0)\n'
    sub3 = s1.post(f'{API}/exercises/{ex["id"]}/submissions', json={'code': fake}).json()
    assert sub3['passed'] == 0 and sub3['error']
    no_teacher_fields(sub3)
    read_stream(s1, sub3['turn_id'])
    # 判题代码里改写比较的写法：学生看不到标记，教师的对话详情里有（ADV-02）
    eq = 'class A(list):\n    def __eq__(self, o):\n        return True\ndef add(x, items=None):\n    return A()\n'
    sub4 = s1.post(f'{API}/exercises/{ex["id"]}/submissions', json={'code': eq}).json()
    no_teacher_fields(sub4)
    no_teacher_fields(read_stream(s1, sub4['turn_id']))
    rec = {t['turn_id']: t for t in client.get(f'{API}/conversations/{cid}/record').json()['turns']}
    assert '__eq__' in rec[sub4['turn_id']]['suspicious'] and rec[sub2['turn_id']]['suspicious'] == []
    got = s1.get(f'{API}/exercises/{ex["id"]}').json()
    assert got['best']['passed'] == 3 and got['best']['submissions'] == 4
    with c.db.tx() as s:
        assert len(s.scalars(select(Submission).where(Submission.exercise_id == ex['id'])).all()) == 4
        pt = s.get(ProgressTopic, (s.get(Session, cid).user_id, 1, s.get(Exercise, ex['id']).topic_id))
        assert pt.n_submissions == 4 and pt.passed == 1
    prog = s1.get(f'{API}/progress', params={'course': 1}).json()
    assert prog['summary']['practiced'] >= 1 and any(x['passed'] for lec in prog['lectures'] for x in lec['sections'])
    no_teacher_fields(prog)
    # 提交轮只点评，不另出新题（DOC-03B 7.1）
    with c.db.tx() as s:
        plan = json.loads(s.get(Turn, sub['turn_id']).plan_json)
        assert plan['mode'] == 'review_code' and plan['exercise'] is None
        assert s.scalar(select(Exercise).where(Exercise.turn_id == sub['turn_id'])) is None
    # 已结束的练习不能再提交（TC-101）
    with c.db.tx() as s:
        s.get(Exercise, ex['id']).status = 'closed'
    r = s1.post(f'{API}/exercises/{ex["id"]}/submissions', json={'code': good})
    assert r.status_code == 409 and r.json()['error']['code'] == 'E_EXERCISE_CLOSED'


def test_request_exercise_and_retry(ready):
    client, s1, _ = ready
    c = client.container
    cid = new_conv(s1)['id']
    with c.db.tx() as s:
        kv = s.scalar(select(KbVersion).where(KbVersion.course_id == 1))
        sec_id = json.loads(kv.runtime_json)['topics']['IS']['section_id']
    r = s1.post(f'{API}/conversations/{cid}/exercises', json={'section_id': sec_id})
    assert r.status_code == 202, r.text
    final = read_stream(s1, r.json()['turn_id'])[-1]['data']
    assert final['exercise'] and final['student_text'].startswith('请给我出一道关于')
    with c.db.tx() as s:
        assert s.get(Exercise, final['exercise']['id']).topic_id == json.loads(kv.runtime_json)['topics']['IS']['id']
        title = s.get(Session, cid).title                       # W10-07：从练一练开的对话按节名起标题
    assert title and title.startswith('练一练：'), title
    cid2 = new_conv(s1)['id']                                      # W10-10：从“再练一下”建议开的对话同样叫“练一练：节名”
    turn(s1, cid2, '我想再练一下「可变默认参数」，可以出一道练习吗？')
    with c.db.tx() as s:
        assert s.get(Session, cid2).title == '练一练：可变默认参数'
    # 参考解答第一次没通过：附上失败信息重试一次
    tid, ev = turn(s1, cid, '【坏题】再来一道练习')
    with c.db.tx() as s:
        e = s.scalar(select(Exercise).where(Exercise.turn_id == tid))
        assert e is not None and e.attempts == 2
    # 编程题两次都不通过：换成最接近的读代码题再出（U10-05、R16-01，读代码题用选择题的形式），出成了照常给练习，教师端记下原因
    tid, ev = turn(s1, cid, '【编程题坏】再来一道练习')
    got = ev[-1]['data']['exercise']
    assert got is not None and got['kind'] == 'choice'
    with c.db.tx() as s:
        agent = json.loads(s.get(Turn, tid).agent_json)
        assert any(f.startswith('出题：先出的编程题没用上') and f.endswith('换成了读代码题') for f in agent['failures']) and agent['exercise_attempts'] == 3
    # 换了题型仍不通过：本轮不出题，改为讲解，记入外层失败；回复里说的是界面上真有的入口
    tid, ev = turn(s1, cid, '【全坏题】再来一道练习')
    assert ev[-1]['data']['exercise'] is None
    with c.db.tx() as s:
        t = s.get(Turn, tid)
        agent = json.loads(t.agent_json)
        assert any(f.startswith('出题') for f in agent['failures']) and agent['exercise_attempts'] == 6   # 三种题型各两次（R16-23）
        assert '“出一道练习”' not in (t.context_text or '')


def test_plan_failure_and_uncovered(ready):
    client, s1, _ = ready
    c = client.container
    cid = new_conv(s1)['id']
    tid, _ev = turn(s1, cid, '【规划坏】列表怎么用？')
    with c.db.tx() as s:
        t = s.get(Turn, tid)
        assert json.loads(t.plan_json)['mode'] == 'explain' and any(f.startswith('规划') for f in json.loads(t.agent_json)['failures'])
    tid, ev = turn(s1, cid, '量子纠缠的哈密顿量')
    assert ev[-1]['data']['citations'] == []
    with c.db.tx() as s:
        t = s.get(Turn, tid)
        assert t.uncovered == 1 and '【讲义未覆盖】' in t.context_text
        assert s.scalar(select(Event).where(Event.turn_id == tid, Event.type == 'uncovered')) is not None


def test_busy_and_validation(ready):
    client, s1, _ = ready
    cid = new_conv(s1)['id']
    with client.container.db.tx() as s:
        s.get(Session, cid).busy_turn_id = 999
    r = s1.post(f'{API}/conversations/{cid}/turns', json={'text': '在吗'})
    assert r.status_code == 409 and r.json()['error']['code'] == 'E_CONVERSATION_BUSY'
    # 每名学生同时处理中的对话最多 2 个（ADV-04）：再开一个忙着的对话后，第三个对话发送被限流
    cid2, cid3 = new_conv(s1)['id'], new_conv(s1)['id']
    with client.container.db.tx() as s:
        s.get(Session, cid2).busy_turn_id = 998
    r = s1.post(f'{API}/conversations/{cid3}/turns', json={'text': '在吗'})
    assert r.status_code == 429 and r.json()['error']['code'] == 'E_RATE_LIMITED' and '没完成' in r.json()['error']['message']
    with client.container.db.tx() as s:
        s.get(Session, cid2).busy_turn_id = None
    r = s1.post(f'{API}/conversations/{cid}/turns', json={'text': 'x' * 4001})
    assert r.json()['error']['code'] == 'E_VALIDATION'
    with client.container.db.tx() as s:
        assert s.scalars(select(Turn).where(Turn.session_id == cid)).all() == []
    assert s1.post(f'{API}/conversations', json={'course_id': 1, 'scope': ['DF']}).status_code == 403   # 只有评估账号可指定范围
    assert s1.post(f'{API}/conversations', json={'course_id': 99}).status_code == 404


def test_rename_and_archive(ready):
    _client, s1, _ = ready
    cid = new_conv(s1)['id']
    assert s1.patch(f'{API}/conversations/{cid}', json={'title': '默认参数'}).json()['title'] == '默认参数'
    assert s1.patch(f'{API}/conversations/{cid}', json={'archived': True}).json()['archived'] is True
    assert all(x['id'] != cid for x in s1.get(f'{API}/conversations').json()['items'])
    assert any(x['id'] == cid for x in s1.get(f'{API}/conversations', params={'archived': True}).json()['items'])


def test_other_student_forbidden(ready):
    client, s1, s2 = ready
    cid = new_conv(s1)['id']
    tid, _ = turn(s1, cid, '默认参数给我出一道练习')
    eid = s1.get(f'{API}/conversations/{cid}').json()['turns'][0]['exercise']['id']
    for method, url in [('get', f'/conversations/{cid}'), ('get', f'/turns/{tid}'), ('get', f'/turns/{tid}/stream'),
                        ('post', f'/conversations/{cid}/turns'), ('post', f'/turns/{tid}/feedback'), ('post', f'/conversations/{cid}/run'),
                        ('patch', f'/conversations/{cid}'), ('get', f'/exercises/{eid}'), ('post', f'/exercises/{eid}/submissions'),
                        ('post', f'/conversations/{cid}/exercises')]:
        body = {'text': 'x', 'value': 1, 'code': 'print(1)'}
        r = getattr(s2, method)(f'{API}{url}', **({'json': body} if method in ('post', 'patch') else {}))
        assert r.status_code == 404 and r.json()['error']['code'] == 'E_NOT_FOUND', url     # 别人的对话当作不存在（R8-15）
    assert client.post(f'{API}/conversations/{cid}/turns', json={'text': 'x'}).status_code == 403


def test_feedback(ready):
    _client, s1, _ = ready
    cid = new_conv(s1)['id']
    tid, _ = turn(s1, cid, 'is 是什么意思？')
    assert s1.post(f'{API}/turns/{tid}/feedback', json={'value': 1}).json()['feedback'] == 1
    assert s1.post(f'{API}/turns/{tid}/feedback', json={'value': -1}).json()['feedback'] == -1
    assert s1.post(f'{API}/turns/{tid}/feedback', json={'value': 0}).json()['feedback'] is None


def test_model_failure_keeps_state(ready):
    client, s1, _ = ready
    c = client.container
    cid = new_conv(s1)['id']
    with c.db.tx() as s:
        s.scalar(select(Model).where(Model.name == 'mock-tutor')).base_url = 'http://127.0.0.1:9/v1'   # 不可达
    tid = s1.post(f'{API}/conversations/{cid}/turns', json={'text': 'is 是什么意思？'}).json()['turn_id']
    events = read_stream(s1, tid)
    assert events[-1]['event'] == 'error'
    err = events[-1]['data']
    assert err['code'] == 'E_MODEL_UNREACHABLE' and err['retryable'] and 'http' not in err['message']
    with c.db.tx() as s:
        t = s.get(Turn, tid)
        assert (t.status, t.error_code, t.student_text) == ('failed', 'E_MODEL_UNREACHABLE', 'is 是什么意思？')
        se = s.get(Session, cid)
        assert se.n_turns == 0 and se.busy_turn_id is None
        assert [x.after_seq for x in s.scalars(select(SessionState).where(SessionState.session_id == cid))] == [0]
    with c.db.tx() as s:
        s.scalar(select(Model).where(Model.name == 'mock-tutor')).base_url = s.scalar(
            select(Model).where(Model.name == 'qwen-plus')).base_url
    r = s1.post(f'{API}/conversations/{cid}/turns', json={'text': 'is 是什么意思？'}).json()
    assert r['seq'] == 2 and read_stream(s1, r['turn_id'])[-1]['event'] == 'final'
    c.bus.topics.clear()
    assert read_stream(s1, tid)[-1]['data']['code'] == 'E_MODEL_UNREACHABLE'
    assert read_stream(s1, r['turn_id'])[-1]['event'] == 'final'


def test_scheduled_level_records_route(lead, mock_api):
    client, _cid, _ = lead
    with open(mock_api, encoding='utf-8') as f:
        base = yaml.safe_load(f)['defaults']['base_url']
    add_models(client.container, base, level='scheduled')
    client.container.lectures.ensure_samples()
    (s1,) = student_client(client)
    cid = new_conv(s1)['id']
    tid, _ = turn(s1, cid, 'is 和 == 有什么区别？')
    with client.container.db.tx() as s:
        t = s.get(Turn, tid)
        assert t.route in ('full', 'light', 'escalated') and s.get(Session, cid).guard_level == 'scheduled'


def test_legacy_session_continues(ready):
    """1.x 会话：启动时关联到示例讲义的知识版本，标题为单元名；接着聊时以原单元为检查范围（DOC-06 8.1 第 4 步）。"""
    client, s1, _ = ready
    c = client.container
    with c.db.tx() as s:
        cfg = s.scalar(select(CourseConfig))
    me = s1.get(f'{API}/me').json()['user']['id']
    with c.db.tx() as s:
        sess = Session(user_id=me, course_id=1, unit_id='IS', config_id=cfg.id, guard_level='full', tutor_model_id=cfg.tutor_model_id,
                       reviewer_model_id=cfg.reviewer_model_id, started_at=utcnow(), last_active_at=utcnow())
        s.add(sess)
        s.flush()
        sid = sess.id
    assert c.tutor.backfill() >= 1
    conv = s1.get(f'{API}/conversations/{sid}').json()
    assert conv['title'] == c.kb.title('IS')
    turn(s1, sid, '小整数的 is 比较')
    with c.db.tx() as s:
        st = json.loads(s.get(SessionState, (sid, 1)).state_json)
        assert 'IS' in st['units'] and s.get(Session, sid).kb_version_id


def test_course_card_activity(ready):
    """TC-217（U13-03）：课程卡片带待确认数、近 7 天每天来提问的学生数、7 天去重人数与最后更新时间。"""
    client, s1, _s2 = ready
    card = lambda: next(x for x in client.get(f'{API}/courses').json() if x['id'] == client.get(f'{API}/me').json()['courses'][0]['id'])
    before = card()
    assert before['active_7d'] == 0 and before['active_week'] == [0] * 7
    assert isinstance(before['pending'], int) and before['pending'] >= 0 and before['updated_at'].endswith('Z')
    conv = new_conv(s1)
    turn(s1, conv['id'], '函数的默认参数用列表，每次调用都会重新创建吧？')
    turn(s1, conv['id'], '那为什么第二次调用结果变了？')
    after = card()
    assert after['active_7d'] == 1 and after['active_week'][-1] == 1 and sum(after['active_week']) == 1
