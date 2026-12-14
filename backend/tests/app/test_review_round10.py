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
