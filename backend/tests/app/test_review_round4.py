"""对抗式审查第 4 轮（docs/review/对抗式审查_第4轮问题单.md，使用者视角）修复的测试。"""
import time

import httpx
import pytest
from sqlalchemy import select

from algorithms.agent import exercise as EX
from app.core.llm_gateway import LLMGateway, ModelError, ModelSpec, PriorityGate, call_context
from app.core.sandbox_client import SubprocessBackend
from app.db.models import AdminLog, ProgressTopic, Topic
from tests.app.test_lecture_api import container, imported, kb, upload, wait  # noqa: F401  夹具
from tests.app.test_tutor_api import new_conv, read_stream, ready  # noqa: F401  夹具

API = '/api/v1'


# ---------------------------------------------------------------- U4-01、U4-02、U4-11 新建课程
def test_u4_01_new_course_copies_config_and_reports_configured(kb):  # noqa: F811
    client, cid, _ = kb
    assert client.get(f'{API}/me').json()['courses'][0]['configured'] is True
    r = client.post(f'{API}/courses', json={'name': '数据结构', 'copy_config_from': cid})
    assert r.status_code == 201 and r.json()['configured'] is True and r.json()['with_sample'] is False, r.text
    new = r.json()['id']
    hist = client.get(f'{API}/courses/{new}/config/history').json()
    src = client.get(f'{API}/courses/{cid}/config').json()
    assert len(hist) == 1 and (hist[0]['tutor_model_id'], hist[0]['reviewer_model_id'], hist[0]['guard_level']) == \
        (src['tutor_model_id'], src['reviewer_model_id'], src['guard_level'])
    assert client.get(f'{API}/courses/{new}/lectures').json() == []          # U4-02：默认不启用示例讲义

    r = client.post(f'{API}/courses', json={'name': '空课程'})                    # 有能用的模型时按默认存好设置（R16-17）
    assert r.status_code == 201 and r.json()['configured'] is True
    assert client.get(f'{API}/courses/{r.json()["id"]}/config').json()['note'] == '新建课程时的默认设置'
    courses = {c['name']: c['configured'] for c in client.get(f'{API}/me').json()['courses']}
    assert courses == {'Python 程序设计': True, '数据结构': True, '空课程': True}


def test_u4_01_copy_from_other_course_is_ignored(kb):  # noqa: F811
    client, _cid, _ = kb
    r = client.post(f'{API}/courses', json={'name': '别人的课', 'copy_config_from': 999})
    assert r.status_code == 201
    assert client.get(f'{API}/courses/{r.json()["id"]}/config').json()['note'] == '新建课程时的默认设置'   # 不沿用，按默认（R16-17）


def test_u4_02_sample_lecture_is_opt_in(kb):  # noqa: F811
    client, _cid, _ = kb
    new = client.post(f'{API}/courses', json={'name': '第二门课'}).json()['id']
    assert client.get(f'{API}/courses/{new}/lectures').json() == []
    r = client.post(f'{API}/courses/{new}/lectures/sample')
    assert r.status_code == 200 and [x['is_sample'] for x in r.json()] == [True]
    r = client.post(f'{API}/courses/{new}/lectures/sample')                     # 再点一次不重复导入
    assert r.status_code == 200 and len(r.json()) == 1
    client.container.lectures.ensure_samples()                                  # 重启时也不给其他课程补示例讲义
    other = client.post(f'{API}/courses', json={'name': '第三门课'}).json()['id']
    client.container.lectures.ensure_samples()
    assert client.get(f'{API}/courses/{other}/lectures').json() == []


def test_u4_11_rename_course(kb):  # noqa: F811
    client, cid, _ = kb
    r = client.patch(f'{API}/courses/{cid}', json={'name': '  Python 程序设计（2027 春）  '})
    assert r.status_code == 200 and r.json() == {'id': cid, 'name': 'Python 程序设计（2027 春）', 'configured': True,
                                                 'domain': None, 'has_code': True, 'domain_auto': True, 'archived': False, 'name_auto': False, 'ended': False}, r.text
    assert client.get(f'{API}/me').json()['courses'][0]['name'] == 'Python 程序设计（2027 春）'
    assert client.patch(f'{API}/courses/{cid}', json={'name': ''}).status_code == 422
    assert client.patch(f'{API}/courses/999', json={'name': 'x'}).status_code == 403
    with client.container.db.tx() as s:
        log = s.scalars(select(AdminLog).where(AdminLog.action == 'course.rename')).one()
        assert '2027' in log.detail_json


# ---------------------------------------------------------------- U4-03 核对后统计更新
def test_u4_03_summary_updates_after_confirm_edit_disable(kb):  # noqa: F811
    client, _cid, out, _v = imported(kb)
    lid = out['lecture_id']
    def summ():
        return client.get(f'{API}/lectures/{lid}').json()['current']['summary']
    before = summ()
    tid = client.get(f'{API}/lectures/{lid}').json()['sections'][0]['topic']['id']
    t = client.get(f'{API}/topics/{tid}').json()
    pending = [x for x in t['claims'] if x['status'] == 'pending']
    assert pending and before['pending'] >= 1
    client.patch(f'{API}/claims/{pending[0]["id"]}', json={'action': 'confirm'})
    after = summ()
    assert after['pending'] == before['pending'] - 1 and after.get('confirmed', 0) == before.get('confirmed', 0) + 1
    mu = next(m for m in t['misconceptions'] if m['status'] == 'pending')
    client.patch(f'{API}/misconceptions/{mu["id"]}', json={'action': 'disable'})
    assert summ()['misconceptions_pending'] == before['misconceptions_pending'] - 1


# ---------------------------------------------------------------- U4-12 重复导入
def test_u4_12_duplicate_upload_asks_first(kb):  # noqa: F811
    client, cid, out, _v = imported(kb)
    r = upload(client, cid)
    assert r.status_code == 409 and r.json()['error']['code'] == 'E_LECTURE_DUPLICATE', r.text
    d = r.json()['error']['detail']
    assert d['lecture_id'] == out['lecture_id'] and d['same_content'] is True and '内容相同' in r.json()['error']['message']
    r = upload(client, cid, text='# 另一份\n\n## 一节\n\n内容不同。\n', name='讲义.md')
    assert r.status_code == 409 and r.json()['error']['detail']['same_content'] is False and '同名' in r.json()['error']['message']
    r = client.post(f'{API}/courses/{cid}/lectures', files={'file': ('讲义.md', b'# x\n\n## y\n\nz\n', 'text/markdown')},
                    data={'force': 'true'})
    assert r.status_code == 202 and r.json()['lecture_id'] != out['lecture_id']
    wait(client, r.json()['version_id'])


# ---------------------------------------------------------------- U4-04 学生轮整体时限
class _Hang(httpx.BaseTransport):
    def __init__(self):
        self.calls = 0

    def handle_request(self, request):
        self.calls += 1
        raise httpx.ReadTimeout('hang', request=request)


def _gw(transport):
    rows = []
    gw = LLMGateway(recorder=lambda r: rows.append(r) or len(rows), transport=transport, sleep=lambda _s: None)
    spec = ModelSpec(model_id=1, name='m', base_url='http://m', model='m', endpoint_key='m:80', max_concurrency=1, params={})
    gw.register(spec)
    return gw, spec, rows


def test_u4_04_student_turn_timeout_is_not_retried():
    tr = _Hang()
    gw, spec, rows = _gw(tr)
    with call_context('tutor', 0, deadline=time.monotonic() + 60), pytest.raises(ModelError) as e:
        gw.chat(spec, [{'role': 'user', 'content': 'x'}])
    assert e.value.code == 'E_MODEL_TIMEOUT' and tr.calls == 1 and rows[-1]['retries'] == 0
    with call_context('lecture', 2), pytest.raises(ModelError):                # 后台任务照旧重试两次
        gw.chat(spec, [{'role': 'user', 'content': 'x'}])
    assert tr.calls == 4 and rows[-1]['retries'] == 2


def test_u4_04_expired_deadline_fails_fast():
    tr = _Hang()
    gw, spec, _rows = _gw(tr)
    with call_context('tutor', 0, deadline=time.monotonic() - 1), pytest.raises(ModelError) as e:
        gw.chat(spec, [{'role': 'user', 'content': 'x'}])
    assert e.value.code == 'E_MODEL_TIMEOUT' and tr.calls == 0


def test_u4_04_queue_wait_respects_deadline():
    g = PriorityGate(1)
    g.acquire(0)
    t0 = time.monotonic()
    with pytest.raises(TimeoutError):
        g.acquire(0, deadline=time.monotonic() + 0.2)
    assert time.monotonic() - t0 < 2 and g._heap == []
    g.release()
    assert g.acquire(0, deadline=time.monotonic() + 1) >= 0                     # 退出队列后不挡后来者


def test_u4_04_turn_fails_with_retry_when_limit_reached(ready):  # noqa: F811
    client, s1, _s2 = ready
    client.container.tutor.turn_limit_s = 0                                     # 时限已到：第一次模型调用即结束
    conv = new_conv(s1)
    r = s1.post(f'{API}/conversations/{conv["id"]}/turns', json={'text': '列表和元组有什么区别？'})
    ev = read_stream(s1, r.json()['turn_id'])[-1]
    assert ev['event'] == 'error' and ev['data']['code'] == 'E_MODEL_TIMEOUT' and ev['data']['retryable'] is True, ev
    # R10S-04：失败原因与所在步骤写进记录，教师端看得到
    from app.db.models import Turn
    from app.services.tutor import failure_note
    import json as _json
    with client.container.db.tx() as s:
        t = s.get(Turn, r.json()['turn_id'])
        f = _json.loads(t.agent_json)['failed']
        assert f['code'] == 'E_MODEL_TIMEOUT' and f['step'] and f['elapsed_ms'] >= 0
        assert failure_note(t).startswith('回复超时 · ') and '时' in failure_note(t)


def test_r10s_04_exercise_turn_gets_longer_limit():
    """TC-191（R10S-04）：一轮出现“出练习”阶段时，截止时刻放宽到出题轮的时限。"""
    from app.services.guard import RouteTracker
    from app.services.tutor import TutorService

    class Bus:
        def publish(self, *a, **k):
            pass
    svc = TutorService.__new__(TutorService)
    svc.bus, svc.turn_limit_s, svc.exercise_turn_limit_s = Bus(), 90.0, 150.0
    tr = RouteTracker(deadline=1000.0 + 90)
    tr.t0 = 1000.0
    emit = svc._emit(1, tr)
    emit('drafting', {})
    assert tr.deadline == 1090.0 and tr.stage == 'drafting'
    emit('exercise', {})
    assert tr.deadline == 1150.0 and tr.stage == 'exercise'
    emit('rewriting', {'attempt': 2})
    assert tr.rewriting and tr.attempt == 2 and tr.deadline == 1150.0


# ---------------------------------------------------------------- U4-07、U4-08 语法错误
def test_u4_08_syntax_error_has_no_boot_frame():
    r = SubprocessBackend(run_as=0).run('def f(items):\n    x = 1\n        return items\n', 5)
    assert not r.ok and r.stderr == '  File "<string>", line 3\n    return items\nIndentationError: unexpected indent\n', r.stderr
    r = SubprocessBackend(run_as=0).run('x = [1]\nprint(x[3])\n', 5)
    assert 'IndexError' in r.stderr and 'compile' not in r.stderr


def _local(code, timeout_s):
    r = SubprocessBackend(run_as=0).run(code, timeout_s)
    return {'ok': r.ok, 'stdout': r.stdout, 'stderr': r.stderr, 'timeout': r.timeout}


TESTS = [{'name': '基本用法', 'code': 'assert f(1) == [1]\n', 'hint': '不传 items 时应返回只含 x 的列表'},
         {'name': '多次调用', 'code': 'assert f(2) == [2]\n', 'hint': '每次调用互不影响'}]


def test_u4_07_code_that_did_not_run_reports_only_the_error():
    j = EX.judge(_local, 'def f(x, items=None):\n    items = []\n        return items\n', TESTS)
    assert j['not_run'] is True and j['error'] == '代码没能运行：第 3 行，IndentationError: unexpected indent', j
    assert EX.summary('默认参数', j) == '提交了练习《默认参数》，代码没能运行：第 3 行，IndentationError: unexpected indent'
    j = EX.judge(_local, 'import numpyy\ndef f(x):\n    return [x]\n', TESTS)
    assert j['not_run'] is True and j['error'].startswith('代码没能运行：ModuleNotFoundError')
    j = EX.judge(_local, 'def f(x, items=[]):\n    items.append(x)\n    return items\n', TESTS)
    assert j['not_run'] is False and j['passed'] == 1 and '未通过：多次调用' in EX.summary('默认参数', j)


# ---------------------------------------------------------------- U4-09 “学过”的口径、U4-10 首轮更正
def test_u4_09_only_topics_the_tutor_covered_count_as_learned(ready):  # noqa: F811
    client, s1, _s2 = ready
    c = client.container
    conv = new_conv(s1)
    r = s1.post(f'{API}/conversations/{conv["id"]}/turns', json={'text': '函数的默认参数用列表会怎样？'})
    final = read_stream(s1, r.json()['turn_id'])[-1]
    assert final['event'] == 'final', final
    proc = client.get(f'{API}/turns/{r.json()["turn_id"]}/process').json()
    with c.db.tx() as s:                         # 处理过程里的知识点给的是名称
        name = dict(s.execute(select(Topic.code, Topic.name).where(Topic.course_id == 1)).all())
        learned = {name[x] for x in s.scalars(select(Topic.code).join(ProgressTopic, ProgressTopic.topic_id == Topic.id)).all()}
    cited = {x['topic'] for x in proc['retrieval'] if x['cited'] and x['topic']}
    kv = client.get(f'{API}/conversations/{conv["id"]}/record').json()['conversation']['kb_version_id']
    node_topic = {v: u for u, vs in c.lectures.runtime(kv)['rt']['unit_nodes'].items() for v in vs}
    stanced = {name[node_topic[n]] for v in proc['versions'] if v['chosen'] for n, x in v['stances'].items() if x and n in node_topic}
    retrieved_only = {x['topic'] for x in proc['retrieval'] if x['topic']} - cited - stanced
    assert learned <= cited | stanced and not (learned & retrieved_only), (learned, cited, stanced)


def test_u4_10_first_turn_correction_has_no_prior(ready):  # noqa: F811
    _client, s1, _s2 = ready
    conv = new_conv(s1)
    r = s1.post(f'{API}/conversations/{conv["id"]}/turns', json={'text': '元组可以修改吗？'})
    first = read_stream(s1, r.json()['turn_id'])[-1]['data']
    r = s1.post(f'{API}/conversations/{conv["id"]}/turns', json={'text': '那列表呢？'})
    second = read_stream(s1, r.json()['turn_id'])[-1]['data']
    assert first['correction']['prior'] is False and second['correction']['prior'] is True
