"""讲义导入、课程知识与检索（DOC-05 3.4、4.15–4.17；TC-075、080~089、114）。审稿模型指向本地模拟模型服务。"""
import json
import subprocess
import sys
import time

import pytest
import yaml
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.container import Container
from app.core.clock import utcnow
from app.core.sandbox_client import BOOT, RunResult
from app.db.models import Chunk, Claim, CourseConfig, KbVersion, LLMCall, Model, Section
from tests.app.conftest import StubSandbox
from tests.app.test_tutor_api import add_models, student_client

API = '/api/v1'


class ProbeSandbox(StubSandbox):
    """自检照常“全部阻止”；验证代码（含 HOLDS）在真实子进程里运行。"""

    def run(self, code, timeout_s):
        if 'HOLDS' not in code and 'raise' not in code:
            return super().run(code, timeout_s)
        p = subprocess.run([sys.executable, '-I', '-S', '-c', BOOT, code], capture_output=True, text=True, timeout=timeout_s, check=False)
        return RunResult(p.returncode == 0, p.stdout, p.stderr, False, 0, None)


@pytest.fixture
def container(settings):
    return Container(settings, sandbox_backend=ProbeSandbox())


LECTURE = """# Python 程序设计

## 函数的默认参数

默认参数的值在执行 def 语句时求值一次。之后每次调用都使用同一个对象。所以把列表写成默认值要格外小心。

```python
def append_to(x, lst=[]):
    lst.append(x)
    return lst
```

## 关键字参数

关键字参数按名字传递。调用时可以不按位置顺序书写，代码更清楚。

## 课堂说明【空】

本讲义供课堂使用。【空】
"""


@pytest.fixture
def kb(lead, mock_api, monkeypatch):
    from algorithms.kb_builder import split as SP
    monkeypatch.setattr(SP, 'SECTION_MIN', 0)          # 这份测试讲义各节都很短，沿用一节一个知识点；合并短小节见 test_kb_builder
    monkeypatch.setattr(SP, 'TINY', 0)
    client, cid, _ = lead
    with open(mock_api, encoding='utf-8') as f:
        base = yaml.safe_load(f)['defaults']['base_url']
    add_models(client.container, base)
    client.container.gateway.sleep = lambda _s: None
    return client, cid, base


def upload(client, cid, text=LECTURE, name='讲义.md', title=None):
    data = {'title': title} if title else {}
    return client.post(f'{API}/courses/{cid}/lectures', files={'file': (name, text.encode('utf-8'), 'text/markdown')}, data=data)


def wait(client, vid, timeout=60):
    t0 = time.time()
    while time.time() - t0 < timeout:
        v = client.get(f'{API}/lecture-versions/{vid}').json()
        if v['status'] in ('ready', 'failed', 'cancelled'):
            return v
        time.sleep(0.1)
    raise AssertionError(f'导入超时：{v}')


def read_stream(client, vid):
    events, ev = [], {}
    with client.stream('GET', f'{API}/lecture-versions/{vid}/stream') as r:
        assert r.status_code == 200
        for line in r.iter_lines():
            if line.startswith('event: '):
                ev['event'] = line[7:]
            elif line.startswith('data: '):
                ev['data'] = json.loads(line[6:])
            elif line == '' and ev:
                if ev['event'] != 'ping':
                    events.append(ev)
                ev = {}
    return events


def imported(kb):
    client, cid, _ = kb
    r = upload(client, cid)
    assert r.status_code == 202, r.text
    out = r.json()
    v = wait(client, out['version_id'])
    assert v['status'] == 'ready', v
    return client, cid, out, v


# ---------------------------------------------------------------- 上传与导入
def test_upload_validation(kb, monkeypatch):
    """TC-075：类型、文件头、大小与无文字层。"""
    client, cid, _ = kb
    r = client.post(f'{API}/courses/{cid}/lectures', files={'file': ('a.exe', b'MZ...', 'application/octet-stream')})
    assert r.status_code == 415 and r.json()['error']['code'] == 'E_FILE_TYPE'
    r = client.post(f'{API}/courses/{cid}/lectures', files={'file': ('a.pdf', b'not a pdf', 'application/pdf')})
    assert r.status_code == 415
    r = client.post(f'{API}/courses/{cid}/lectures', files={'file': ('../../etc/a.docx', b'PK\x03\x04', 'application/zip')})
    assert r.status_code == 415
    import app.api.routes.lecture as R
    import app.services.lecture as L
    monkeypatch.setattr(R, 'MAX_BYTES', 100)
    monkeypatch.setattr(L, 'MAX_BYTES', 100)
    r = upload(client, cid, 'x' * 200)
    assert r.status_code == 413 and r.json()['error']['code'] == 'E_FILE_TOO_LARGE'
    monkeypatch.undo()
    import io

    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.showPage()
    c.save()
    r = client.post(f'{API}/courses/{cid}/lectures', files={'file': ('扫描版.pdf', buf.getvalue(), 'application/pdf')})
    assert r.status_code == 202
    v = wait(client, r.json()['version_id'])
    assert v['status'] == 'failed' and v['error_code'] == 'E_LECTURE_NO_TEXT'
    ev = read_stream(client, r.json()['version_id'])
    assert ev[-1]['event'] == 'failed' and ev[-1]['data']['code'] == 'E_LECTURE_NO_TEXT' and not ev[-1]['data']['resumable']


def test_import_builds_and_verifies(kb):
    """TC-078、080、084：解析、构建、验证、准备步骤与质量摘要；进度事件；结果与数据库一致。"""
    client, _cid, out, _v = imported(kb)
    c = client.container
    ev = read_stream(client, out['version_id'])
    kinds = [e['event'] for e in ev]
    assert kinds[-1] == 'done' and 'section' in kinds and 'progress' in kinds
    assert ev[-1]['data']['kb_version'] == 1 and ev[-1]['data']['summary']['topics'] == 2

    d = client.get(f'{API}/lectures/{out["lecture_id"]}').json()
    assert d['title'] == 'Python 程序设计' and d['current']['version_no'] == 1          # 讲义名取文档自己的标题（R8-06）
    assert [s['title'] for s in d['sections']] == ['函数的默认参数', '关键字参数', '课堂说明【空】']   # 书名不再作前缀（N8-04）
    assert d['sections'][2]['topic'] is None and d['sections'][2]['status'] == 'built'

    tid = d['sections'][0]['topic']['id']
    t = client.get(f'{API}/topics/{tid}').json()
    code = t['code']
    assert code == f'T{tid}'
    st = {x['code']: (x['status'], x['value'], x['reason']) for x in t['claims']}
    assert st[f'{code}.1'] == ('verified_exec', 1, None) and st[f'{code}.2'] == ('verified_exec', 0, None)
    # kb-2.1（R10-10）：验证代码修过仍跑不通的改按原文核对，不再留待确认；没有依据段落的说法仍待确认
    assert st[f'{code}.3'] == ('verified_source', 1, None) and st[f'{code}.7'][:2] == ('verified_exec', 1)
    assert st[f'{code}.6'][0] == 'pending'
    assert st[f'{code}.4'][:2] == ('verified_source', 1) and st[f'{code}.5'][:2] == ('verified_source', 0)
    assert all(x['negation'] for x in t['claims'])
    assert [x['code'] for x in t['excerpts']] == [f'D-{code}-1', f'D-{code}-2']             # 依据原文＝说法引用的段落（kb-2.0）
    assert t['relations'] == [{'kind': 'exclusive', 'nodes': [f'{code}.1', f'{code}.2']},
                              {'kind': 'implies', 'from': f'{code}.1', 'to': f'{code}.7'}]
    assert len(t['dropped_relations']) == 2
    assert [(m['code'], m['status']) for m in t['misconceptions']] == [(f'M-{code}-1', 'active'), (f'M-{code}-2', 'pending')]

    summ = d['current']['summary']
    with c.db.tx() as s:
        n_claims = s.scalar(select(func.count()).select_from(Claim).join(Section, Section.topic_id == Claim.topic_id)
                            .where(Section.version_id == out['version_id']))
        n_exec = s.scalar(select(func.count()).select_from(Claim).join(Section, Section.topic_id == Claim.topic_id)
                          .where(Section.version_id == out['version_id'], Claim.status == 'verified_exec'))
        purposes = set(s.scalars(select(LLMCall.purpose).where(LLMCall.task_id == out['task_id'])))
    assert summ['sections'] == 3 and summ['topics'] == 2 and summ['claims'] == n_claims == 14 and summ['verified_exec'] == n_exec == 6
    assert '验证代码报错' not in summ['pending_reasons'] and summ['dropped_excerpts'] == 0 and summ['dropped_constraints'] == 4
    assert summ['coverage'] == 1.0 and summ['faith_checked'] == 14 and summ['faith_rewritten'] == summ['faith_dropped'] == 0
    assert purposes == {'lecture'}
    with c.db.tx() as s:                                                    # 说法记下依据段落号（kb-2.0）
        srcs = dict(s.execute(select(Claim.code, Claim.src_json).where(Claim.topic_id == tid)).all())
    assert srcs[f'{code}.1'] == '[1]' and srcs[f'{code}.7'] == '[1, 2]' and srcs[f'{code}.6'] is None


def test_failed_section_and_retry(kb):
    """TC-077、080：两次都输出坏结构的章节标为失败，其余章节照常；失败章节可单独重试。"""
    client, cid, _ = kb
    r = upload(client, cid, '## 好的一节\n\n默认参数的值只求值一次。之后每次都共享。\n\n## 坏的一节\n\n【全坏】这一节总是失败。\n\n## 重问一次\n\n【坏】第一次故意坏。之后正常。\n')
    vid = r.json()['version_id']
    v = wait(client, vid)
    assert v['status'] == 'ready' and v['summary']['sections_failed'] == 1 and v['summary']['topics'] == 2
    d = client.get(f'{API}/lectures/{r.json()["lecture_id"]}').json()
    assert [s['status'] for s in d['sections']] == ['built', 'failed', 'built'] and '不合格式' in d['sections'][1]['error']
    assert client.post(f'{API}/lecture-versions/{vid}/sections/1/retry').status_code == 409
    rr = client.post(f'{API}/lecture-versions/{vid}/sections/2/retry')
    assert rr.status_code == 202
    v = wait(client, vid)
    assert v['task']['id'] == rr.json()['task_id'] and v['status'] == 'ready'
    with client.container.db.tx() as s:
        assert s.scalar(select(func.count()).select_from(KbVersion).where(KbVersion.course_id == cid)) == 2


def test_cancel_import(kb, monkeypatch):
    """TC-080：导入中途取消，版本标为已取消，不生成课程知识版本，辅导仍用原有知识。"""
    import threading
    client, cid, _ = kb
    c = client.container
    gate, entered = threading.Event(), threading.Event()
    orig = c.lectures._run

    def slow(code):
        entered.set()
        gate.wait(10)
        return orig(code)

    monkeypatch.setattr(c.lectures, '_run', slow)
    with c.db.tx() as s:
        before = s.scalar(select(func.count()).select_from(KbVersion).where(KbVersion.course_id == cid))
    r = upload(client, cid)
    assert entered.wait(20)
    assert client.post(f'{API}/tasks/{r.json()["task_id"]}/cancel').status_code == 200
    gate.set()
    v = wait(client, r.json()['version_id'])
    assert v['status'] == 'cancelled'
    d = client.get(f'{API}/lectures/{r.json()["lecture_id"]}').json()
    assert d['current'] is None
    with c.db.tx() as s:
        assert s.scalar(select(func.count()).select_from(KbVersion).where(KbVersion.course_id == cid)) == before


# ---------------------------------------------------------------- 条目操作与版本
def test_item_operations_and_versions(kb):
    """TC-081、082、085：确认、停用、修改；修改重新验证；停用与待确认的条目不进入课程知识版本；连续操作合并为一个版本。"""
    client, cid, out, _v = imported(kb)
    c = client.container
    tid = client.get(f'{API}/lectures/{out["lecture_id"]}').json()['sections'][0]['topic']['id']
    t = client.get(f'{API}/topics/{tid}').json()
    code = t['code']
    by = {x['code']: x for x in t['claims']}
    rt = c.lectures.runtime(_kv(c, cid).id)['rt']
    assert f'{code}.6' not in rt['nodes'] and f'{code}.1' in rt['nodes'] and f'M-{code}-2' not in rt['mus']

    r = client.patch(f'{API}/claims/{by[f"{code}.6"]["id"]}', json={'action': 'confirm'})
    assert r.status_code == 200 and {x['code']: x['status'] for x in r.json()['claims']}[f'{code}.6'] == 'confirmed'
    client.patch(f'{API}/claims/{by[f"{code}.1"]["id"]}', json={'action': 'disable'})
    kv = _kv(c, cid)
    assert kv.n == 2 and '；' in kv.reason                                         # 5 秒内两次操作合并为一个版本
    rt = json.loads(kv.runtime_json)['rt']
    assert f'{code}.6' in rt['nodes'] and f'{code}.1' not in rt['nodes']
    assert all(f'{code}.1' not in (x.get('nodes') or [x.get('from'), x.get('to')]) for x in rt['constraints'])

    r = client.patch(f'{API}/claims/{by[f"{code}.2"]["id"]}', json={'action': 'edit', 'text': '改过的说法',
                                                                        'probe': "print('HOLDS=True')"})
    assert r.status_code == 200
    new = {x['code']: x for x in r.json()['claims']}[f'{code}.2']
    assert new['id'] == r.json()['new_id'] and new['text'] == '改过的说法' and (new['status'], new['value']) == ('verified_exec', 1)
    with c.db.tx() as s:
        assert s.get(Claim, by[f'{code}.2']['id']).status == 'superseded'
    assert client.patch(f'{API}/claims/{by[f"{code}.2"]["id"]}', json={'action': 'confirm'}).status_code == 409

    mu = {m['code']: m for m in t['misconceptions']}[f'M-{code}-2']
    r = client.patch(f'{API}/misconceptions/{mu["id"]}', json={'action': 'confirm'})
    assert {m['code']: m['status'] for m in r.json()['misconceptions']}[f'M-{code}-2'] == 'confirmed'
    ex = t['excerpts'][0]
    assert client.patch(f'{API}/excerpts/{ex["id"]}', json={'action': 'edit', 'text': '原文没有的话'}).status_code == 422
    assert client.patch(f'{API}/excerpts/{ex["id"]}', json={'action': 'disable'}).status_code == 200
    rt = json.loads(_kv(c, cid).runtime_json)['rt']
    assert f'M-{code}-2' in rt['mus'] and ex['code'] not in rt['docs']

    lid = out['lecture_id']
    n_before = _kv(c, cid).n
    r = client.patch(f'{API}/lectures/{lid}', json={'status': 'disabled'})
    assert r.status_code == 200 and r.json()['status'] == 'disabled'
    kv = _kv(c, cid)
    assert kv.n == n_before + 1 and json.loads(kv.runtime_json)['rt']['nodes'] == {}
    hist = client.get(f'{API}/courses/{cid}/kb-versions').json()
    assert [h['n'] for h in hist] == list(range(kv.n, 0, -1)) and hist[0]['reason'].startswith('停用讲义')


def _kv(c, cid):
    with c.db.tx() as s:
        kv = c.lectures.current_kb(s, cid)
        s.expunge(kv)
        return kv


def test_new_version_replaces_old(kb):
    """TC-082：上传新版本后新的课程知识版本只含新版本的知识；旧版本仍可查看。"""
    client, cid, out, _v = imported(kb)
    lid = out['lecture_id']
    r = client.post(f'{API}/lectures/{lid}/versions', files={'file': ('v2.md', '## 只有一节\n\n新版本的内容。只讲一件事。\n'.encode(), 'text/markdown')})
    assert r.status_code == 202
    wait(client, r.json()['version_id'])
    d = client.get(f'{API}/lectures/{lid}').json()
    assert d['current']['version_no'] == 2 and [v['version_no'] for v in d['versions']] == [2, 1]
    snap = client.container.lectures.runtime(_kv(client.container, cid).id)
    assert list(snap['rt']['unit_names'].values()) == ['只有一节']


# ---------------------------------------------------------------- 检索
def test_search_keyword_and_vector(kb):
    """TC-086、087：中文词与代码标识符都能命中；结果带讲义名、章节与出处；按版本过滤；配置向量模型后融合。"""
    client, cid, _out, _v = imported(kb)
    hits = client.get(f'{API}/courses/{cid}/search', params={'q': '默认参数为什么只求值一次'}).json()
    assert hits and hits[0]['section'].endswith('函数的默认参数') and hits[0]['lecture'] == 'Python 程序设计' and hits[0]['page'].startswith('第 ')
    assert hits[0]['source'] == 'fts' and hits[0]['topic_id']
    hits = client.get(f'{API}/courses/{cid}/search', params={'q': 'append_to'}).json()
    assert hits and 'append_to' in hits[0]['text']
    assert client.get(f'{API}/courses/{cid}/search', params={'q': '键'}).json()                  # 不足三个字时退化为 LIKE
    assert client.get(f'{API}/courses/{cid}/search', params={'q': '量子纠缠'}).json() == []
    # 空格分开的两字词也能检索到，同时含两个词的片段排在前面（UX-03）
    both = client.get(f'{API}/courses/{cid}/search', params={'q': '位置 名字'}).json()
    assert both and '位置' in both[0]['text'] and '名字' in both[0]['text']
    one = client.get(f'{API}/courses/{cid}/search', params={'q': '列表 课堂'}).json()      # 两个词分别在两节
    assert {h['section'].split(' › ')[-1] for h in one} >= {'函数的默认参数', '课堂说明【空】'}
    mixed = client.get(f'{API}/courses/{cid}/search', params={'q': '默认参数 可变'}).json()      # 三字组与两字词同时用
    assert mixed and '默认参数' in mixed[0]['text'] + mixed[0]['section']

    c = client.container
    base = _kv(c, cid)
    with c.db.tx() as s:
        m = Model(name='mock-embed', base_url=kb[2], model_name='mock-embed', endpoint_key='mock', source='local', purpose='embedding',
                  created_at=utcnow())
        s.add(m)
        s.flush()
        cfg = s.scalar(select(CourseConfig).where(CourseConfig.course_id == cid))
        cfg.embedding_model_id = m.id
    r = upload(client, cid, '## 列表推导式\n\n列表推导式可以用一行生成列表。它比循环更简洁。\n', name='b.md')
    wait(client, r.json()['version_id'])
    with c.db.tx() as s:
        assert s.scalar(select(func.count()).select_from(Chunk).where(Chunk.version_id == r.json()['version_id'],
                                                                      Chunk.embedding.is_not(None))) >= 1
    hits = client.get(f'{API}/courses/{cid}/search', params={'q': '列表推导式'}).json()
    assert hits[0]['section'] == '列表推导式' and hits[0]['source'] in ('both', 'fts', 'vec') and any(h['source'] != 'fts' for h in hits)
    with c.db.tx() as s:
        assert c.index.search(s, base.id, '列表推导式') == []                                # 旧版本里没有这份讲义


# ---------------------------------------------------------------- 示例讲义与权限
def test_sample_lecture_on_new_course(kb):
    """TC-083、114：新建课程成为教师；示例讲义按需启用（U4-02），编号保留、全部生效、运行时视图与原单元相同。"""
    client, _cid, _ = kb
    r = client.post(f'{API}/courses', json={'name': '第二门课', 'with_sample': True})
    assert r.status_code == 201 and r.json()['with_sample'] is True
    cid2 = r.json()['id']
    lec = client.get(f'{API}/courses/{cid2}/lectures').json()
    assert len(lec) == 1 and lec[0]['is_sample'] and lec[0]['current']['summary']['sections'] == 12
    topics = client.get(f'{API}/courses/{cid2}/topics').json()
    assert sorted(t['code'] for t in topics) == sorted(client.container.kb.unit_ids)
    df = next(t for t in topics if t['code'] == 'DF')
    t = client.get(f'{API}/topics/{df["id"]}').json()
    assert 'DF1' in [x['code'] for x in t['claims']] and all(x['status'] != 'pending' for x in t['claims'])
    assert {m['code'] for m in t['misconceptions']} == {'M-DF-fresh', 'M-DF-env-bug'}
    snap = client.container.lectures.runtime(_kv(client.container, cid2).id)
    rt = client.container.kb.rt
    for k in ('nodes', 'constraints', 'mus', 'docs', 'unit_nodes'):
        assert snap['rt'][k] == rt[k], k
    hits = client.get(f'{API}/courses/{cid2}/search', params={'q': '可变默认参数'}).json()
    assert hits and hits[0]['topic_id'] == df['id']
    assert client.post(f'{API}/lectures/{lec[0]["id"]}/versions', files={'file': ('x.md', b'# x\n\ny', 'text/markdown')}).status_code == 422


def test_students_and_other_courses_forbidden(kb):
    """TC-088：学生访问讲义与知识接口返回 E_FORBIDDEN；其他课程的教师同样不能访问。"""
    client, cid, out, _v = imported(kb)
    (sc,) = student_client(client, 1)
    tid = client.get(f'{API}/lectures/{out["lecture_id"]}').json()['sections'][0]['topic']['id']
    for url in (f'/courses/{cid}/lectures', f'/lectures/{out["lecture_id"]}', f'/topics/{tid}', f'/courses/{cid}/topics',
                f'/courses/{cid}/search?q=默认参数', f'/lecture-versions/{out["version_id"]}/file'):
        assert sc.get(API + url).status_code == 403, url
    assert sc.post(f'{API}/courses/{cid}/lectures', files={'file': ('a.md', b'# a', 'text/markdown')}).status_code == 403
    c = client.container
    with c.db.tx() as s:
        from app.db.models import Course
        other = Course(name='别的课', unit_ids_json='[]', created_at=utcnow())
        s.add(other)
        s.flush()
        login, code = c.auth.create_user(s, 'teacher', other.id)
    t2 = TestClient(client.app, headers={'X-Requested-With': 'fetch'})
    assert t2.post(f'{API}/auth/login', json={'login_name': login, 'invite_code': code}).status_code == 200
    assert t2.get(f'{API}/topics/{tid}').status_code == 403 and t2.get(f'{API}/lectures/{out["lecture_id"]}').status_code == 403
    f = client.get(f'{API}/lecture-versions/{out["version_id"]}/file')
    assert f.status_code == 200 and f.content.decode() == LECTURE


def test_search_latency_5000_chunks(kb):
    """TC-089（NFR-PERF-06）：5000 个片段规模下单次关键词检索不超过 200 毫秒（取 20 次查询的中位数）。"""
    import random
    import statistics

    client, cid, out, _v = imported(kb)
    c = client.container
    rnd = random.Random(7)
    words = ['默认参数', '列表推导式', '字典', '集合', '生成器', '装饰器', '闭包', '异常处理', '文件读写', '类与对象', '继承',
             '切片', '迭代器', '作用域', 'lambda', 'append', 'range', '字符串格式化', '模块导入', '递归']
    with c.db.tx() as s:
        sec_id = s.scalar(select(Section.id).where(Section.version_id == out['version_id']).limit(1))
        s.add_all(Chunk(section_id=sec_id, version_id=out['version_id'], n=100 + i, title=f'第 {i} 节',
                        text='。'.join(f'{rnd.choice(words)}的用法与{rnd.choice(words)}有关，示例代码说明了它的行为' for _ in range(8)),
                        loc=f'第 {i // 10} 页') for i in range(5000))
    kv = _kv(c, cid)
    times = []
    for q in ['默认参数为什么只求值一次', '生成器和迭代器的区别', 'append 与切片', '装饰器怎么写', '递归的作用域'] * 4:
        t0 = time.perf_counter()
        with c.db.tx() as s:
            assert c.index.search(s, kv.id, q, 5)
        times.append(time.perf_counter() - t0)
    print(f"检索耗时中位数 {statistics.median(times) * 1000:.1f} ms")
    assert statistics.median(times) < 0.2, times
