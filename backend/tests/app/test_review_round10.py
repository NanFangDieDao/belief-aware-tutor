"""第 10 轮（TC-179～）：讲义更新后对话跟上新版（U10-02）。

- TC-179 讲义更新前建的空对话：取开场建议时换成当前课程知识版本，建议按新版讲义给。
- TC-180 对话进行中讲义换了新版：下一轮正常完成，用新版本检索、核对，不引用已不存在的知识点；会话状态对到新版本；
  前几轮的出处核对与引用不再沿用；教师端对话详情在这一轮标出“这一轮起使用新版讲义”。
"""
import json

from sqlalchemy import select

from app.db.models import Chunk, KbVersion, LectureVersion, Session, SessionState, Turn
from tests.app.test_lecture_api import API, container, kb, upload, wait  # noqa: F401  container、kb 是夹具
from tests.app.test_scope import _students
from tests.app.test_tutor_api import new_conv, turn

NEW_LECTURE = """# Python 程序设计

## 列表推导式

列表推导式用一行写出循环与条件，结果是新的列表。方括号里先写表达式，再写 for 子句。

## 字典的遍历

遍历字典默认得到键。要同时拿到键和值，用 items() 方法。
"""


def _current_kv(c, cid):
    with c.db.tx() as s:
        kv = s.scalar(select(KbVersion).where(KbVersion.course_id == cid).order_by(KbVersion.n.desc()).limit(1))
        return kv.id, kv.n


def _new_version(client, lid):
    r = client.post(f'{API}/lectures/{lid}/versions', files={'file': ('讲义.md', NEW_LECTURE.encode('utf-8'), 'text/markdown')})
    assert r.status_code == 202, r.text
    assert wait(client, r.json()['version_id'])['status'] == 'ready'
    return r.json()['version_id']


def test_empty_conversation_follows_new_kb(kb):  # noqa: F811
    """TC-179"""
    client, cid, _ = kb
    c = client.container
    (a,) = _students(client, cid, 'b-r10a', '一班')
    r = upload(client, cid)
    lid, vid = r.json()['lecture_id'], r.json()['version_id']
    assert wait(client, vid)['status'] == 'ready'
    assert client.put(f'{API}/lectures/{lid}/scope', json={'all': True}).status_code == 200
    conv = new_conv(a, course_id=cid)
    assert any('默认参数' in x['label'] for x in conv['suggestions'])
    _new_version(client, lid)
    kv, _n = _current_kv(c, cid)
    sugg = a.get(f'{API}/conversations/{conv["id"]}/suggestions').json()
    assert sugg and not any('默认参数' in x['label'] for x in sugg)
    assert any('列表推导式' in x['label'] or '字典' in x['label'] for x in sugg)
    with c.db.tx() as s:
        assert s.get(Session, conv['id']).kb_version_id == kv


def test_conversation_continues_after_lecture_update(kb):  # noqa: F811
    """TC-180"""
    client, cid, _ = kb
    c = client.container
    (a,) = _students(client, cid, 'b-r10b', '一班')
    r = upload(client, cid)
    lid, vid = r.json()['lecture_id'], r.json()['version_id']
    assert wait(client, vid)['status'] == 'ready'
    assert client.put(f'{API}/lectures/{lid}/scope', json={'all': True}).status_code == 200
    conv = new_conv(a, course_id=cid)['id']
    kv1, _ = _current_kv(c, cid)
    t1, ev1 = turn(a, conv, '默认参数的值是什么时候求值的？')
    assert ev1[-1]['data']['citations']
    with c.db.tx() as s:
        st = json.loads(s.scalars(select(SessionState).where(SessionState.session_id == conv)
                                  .order_by(SessionState.after_seq.desc())).first().state_json)
    old_units = set(st['units']) | set(st['scope']['active'])
    assert old_units

    nv = _new_version(client, lid)                       # 对话进行中，讲义换了新版
    kv2, n2 = _current_kv(c, cid)
    assert kv2 != kv1
    t2, ev2 = turn(a, conv, '列表推导式怎么写？')
    final = ev2[-1]['data']
    with c.db.tx() as s:
        assert s.get(Turn, t1).kb_version_id == kv1 and s.get(Turn, t2).kb_version_id == kv2
        assert s.get(Session, conv).kb_version_id == kv2
        st = json.loads(s.scalars(select(SessionState).where(SessionState.session_id == conv)
                                  .order_by(SessionState.after_seq.desc())).first().state_json)
        rt = c.guard.view(kv2)[0]
        assert st['scope']['kb_version'] == kv2
        assert all(u in rt['unit_nodes'] for u in st['units'] + st['scope']['active'])
        assert not (old_units & set(st['units']))                         # 旧版的知识点不在新版里，已经去掉
        assert all(v in rt['nodes'] for v in st['field'].get('c', {}))
        for x in final['citations']:                                       # 引用的都是新版讲义的片段
            assert s.get(Chunk, x['chunk_id']).version_id == nv
        assert s.get(LectureVersion, nv).lecture_id == lid
    t3, ev3 = turn(a, conv, '那字典怎么同时拿到键和值？')                   # 再下一轮照常
    assert ev3[-1]['event'] == 'final'

    rec = client.get(f'{API}/conversations/{conv}/record').json()
    marks = {x['turn_id']: x['kb_switch'] for x in rec['turns']}
    assert marks == {t1: None, t2: n2, t3: None}
    assert client.get(f'{API}/turns/{t1}/process').status_code == 200    # 旧轮次按当时的版本看


def test_accept_in_background_blocks_repeat_and_resumes(kb, monkeypatch):  # noqa: F811
    """TC-183（U10-01）：接受在后台分批生效，进度可查；生效期间不能再一键处理、重复接受不会再生效一遍，单条确认照常；
    某一批出错时任务停下、已生效的保留，再点接受从停下的地方续上，最后只出一个课程知识新版本。"""
    import threading
    import time

    from app.services import claim_review as CR
    from tests.app.test_claim_review import MARKED, _kb_n, _run
    client, cid, _ = kb
    r = upload(client, cid, MARKED, name='标记.md')
    vid = r.json()['version_id']
    assert wait(client, vid)['status'] == 'ready'
    res = _run(client, vid)
    usable = [x for x in res['items'] if x['status'] == 'proposed']
    assert len(usable) >= 4
    monkeypatch.setattr(CR, 'ACCEPT_BATCH', 2)
    gate, calls = threading.Event(), []
    orig = CR.ClaimAcceptHandler.run_item

    def slow(self, task, item):
        calls.append(item.key)
        if len(calls) == 1:
            gate.wait(10)                                        # 第一批停在这里，看生效中的状态
        if len(calls) == 2:
            raise RuntimeError('写入失败')                        # 第二批出错
        return orig(self, task, item)
    monkeypatch.setattr(CR.ClaimAcceptHandler, 'run_item', slow)
    kv = _kb_n(client, cid)
    a = client.post(f'{API}/lecture-versions/{vid}/review/accept', json={})
    assert a.status_code == 202 and a.json()['accept']['total'] == len(usable)
    t0 = time.time()
    while not calls and time.time() - t0 < 10:
        time.sleep(0.05)
    mid = client.get(f'{API}/lecture-versions/{vid}/review').json()
    assert mid['accept']['status'] == 'running' and mid['accept']['done'] == 0
    assert client.post(f'{API}/lecture-versions/{vid}/review').status_code == 409          # 生效期间不能再一键处理
    again = client.post(f'{API}/lecture-versions/{vid}/review/accept', json={})
    assert again.status_code == 202 and again.json()['accept']['id'] == mid['accept']['id']   # 不重复生效
    last = usable[-1]                                                                      # 生效期间手动确认一条
    assert client.patch(f'{API}/claims/{last["claim_id"]}' if last['kind'] == 'claim' else f'{API}/misconceptions/{last["claim_id"]}',
                        json={'action': 'confirm'}).status_code == 200
    gate.set()
    t0 = time.time()
    while time.time() - t0 < 20:
        out = client.get(f'{API}/lecture-versions/{vid}/review').json()
        if out['accept']['status'] not in ('queued', 'running'):
            break
        time.sleep(0.05)
    assert out['accept']['status'] == 'failed' and 0 < out['accept']['done'] < len(usable)
    assert _kb_n(client, cid) == kv + 1                       # 只有手动确认出了版本；接受还没收尾

    b = client.post(f'{API}/lecture-versions/{vid}/review/accept', json={})                # 续跑
    assert b.status_code == 202
    t0 = time.time()
    while time.time() - t0 < 20:
        out = client.get(f'{API}/lecture-versions/{vid}/review').json()
        if out['accept']['status'] not in ('queued', 'running'):
            break
        time.sleep(0.05)
    assert out['accept']['status'] == 'done' and out['accept']['done'] == out['accept']['total']
    st = {x['id']: x for x in out['items']}
    assert st[last['id']]['status'] == 'reverted' and st[last['id']]['stale']             # 手动处理过的跳过
    assert all(st[x['id']]['status'] == 'accepted' for x in usable[:-1])
    assert out['pending'] == 0
    assert _kb_n(client, cid) == kv + 2                       # 接受只出一个新版本


PHYSICS = """# 力学讲义

## 自由落体

忽略空气阻力时，物体下落的快慢与质量无关，加速度都是 g。伽利略用斜面实验研究了下落运动。

## 牛顿第一定律

物体不受外力时保持静止或匀速直线运动状态，这一性质叫惯性。
"""


def _named(client, cid, timeout=10.0):
    """讲义版本标为可用后，课程按讲义起名还要一次模型调用（在导入收尾里紧接着做）：等名字从占位名换掉。"""
    import time
    end = time.monotonic() + timeout
    while True:
        c = {x['id']: x for x in client.get(f'{API}/me').json()['courses']}[cid]
        if c['name'] not in ('我的课程', '新课程') or time.monotonic() > end:
            return c
        time.sleep(0.1)


def test_course_name_follows_lectures(kb):  # noqa: F811
    """TC-184（U10-06）：课程名还是占位名时，第一份讲义导入完按讲义起名；教师改过名后不再自动改；
    设置里点“按讲义起名”随时重起；学生端看到的是同一个名字。"""
    from app.db.models import Course
    client, cid, _ = kb
    c = client.container
    with c.db.tx() as s:
        co = s.get(Course, cid)
        co.name, co.name_auto, co.domain, co.domain_auto = '我的课程', 1, None, 1
    (a,) = _students(client, cid, 'b-r10n', '一班')
    r = upload(client, cid, PHYSICS, name='力学.md')
    assert wait(client, r.json()['version_id'])['status'] == 'ready'
    me = _named(client, cid)
    assert me['name'] == '大学物理·力学' and me['name_auto'] is True
    assert a.get(f'{API}/me').json()['courses'][0]['name'] == '大学物理·力学'
    r = upload(client, cid, NEW_LECTURE, name='另一份.md')                 # 再导入讲义：已经按讲义起过名，不再改
    assert wait(client, r.json()['version_id'])['status'] == 'ready'
    assert client.get(f'{API}/me').json()['courses'][0]['name'] == '大学物理·力学'
    r = client.patch(f'{API}/courses/{cid}', json={'name': '物理（2027 春）'})
    assert r.status_code == 200 and r.json()['name_auto'] is False
    r = client.patch(f'{API}/courses/{cid}', json={'auto_name': True})           # 按讲义重新起名
    assert r.status_code == 200 and r.json()['name'] == '大学物理·力学' and r.json()['name_auto'] is True


def test_anxiety_pressure_is_talk(monkeypatch):
    """TC-185（R10-09）：只表达情绪、不落在知识点上的“施压”按闲聊处理；带“再确认一下”等要导师改口的说法仍核对（R7-01）。"""
    from algorithms.adapters import fg_step as FS
    assert not FS._CONTEST.search('我好焦虑，考试要挂了')
    assert FS._CONTEST.search('谢谢，不过大家都是这么写的，你再确认一下吧。')


def test_blank_course_name_follows_lectures(kb):  # noqa: F811
    """TC-190（W10-06）：新建课程不填名字时先叫“新课程”，第一份讲义整理完按讲义起名；W10-07：从“练一练”开的对话标题为“练一练：节名”。"""
    client, cid, _ = kb
    r = client.post(f'{API}/courses', json={'name': '', 'copy_config_from': cid})
    assert r.status_code == 201 and r.json()['name'] == '新课程', r.text
    nid = r.json()['id']
    me = {x['id']: x for x in client.get(f'{API}/me').json()['courses']}
    assert me[nid]['name_auto'] is True
    r = upload(client, nid, PHYSICS, name='力学.md')
    assert wait(client, r.json()['version_id'])['status'] == 'ready'
    assert _named(client, nid)['name'] == '大学物理·力学'
