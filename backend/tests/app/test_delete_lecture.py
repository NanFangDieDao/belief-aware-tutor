"""删除讲义与课程归档（第 9 轮 U9-06；TC-171～TC-173）。

- TC-171 删除一份学生用过的讲义：讲义的版本、章节、片段、知识点与条目都删掉，外键核对通过，原文件删除；课程知识出新版本；
  学生的对话保留，引用与正文里的【n】去掉，学习进度不再有这份讲义的节，之后的对话检索不到它；写管理日志。
- TC-172 示例讲义也能删除，删除后启动时不再补回（第 18 轮 R18-02，此前只能停用）；导入还在进行时不能删。
- TC-173 课程归档后学生端不再列出这门课和它的对话、不能开新对话、已有对话不再接受新消息；教师端仍列出并标为归档，可以恢复。
"""
import os
import re

from sqlalchemy import func, select, text

from app.db.models import AdminLog, Chunk, KbVersion, Lecture, LectureVersion, ProgressTopic, Section, Topic, Turn
from tests.app.test_lecture_api import API, container, kb, upload, wait  # noqa: F401  container、kb 是夹具
from tests.app.test_scope import _sections, _students
from tests.app.test_tutor_api import new_conv, turn


def _count(c, model, *where):
    with c.db.tx() as s:
        return s.scalar(select(func.count()).select_from(model).where(*where))


def test_delete_lecture(kb):  # noqa: F811
    """TC-171"""
    client, cid, _ = kb
    c = client.container
    (a,) = _students(client, cid, 'b-del', '一班')
    r = upload(client, cid)
    lid, vid = r.json()['lecture_id'], r.json()['version_id']
    assert wait(client, vid)['status'] == 'ready'
    assert _sections(a, cid)
    conv = new_conv(a, course_id=cid)['id']
    tid, ev = turn(a, conv, '默认参数的值是什么时候求值的？')
    cites = ev[-1]['data']['citations']
    assert cites and all(x['lecture'] for x in cites)
    with c.db.tx() as s:
        path = os.path.join(c.settings.data_dir, s.get(LectureVersion, vid).file_path)
        chunk_id = cites[0]['chunk_id']
        n_kv = s.scalar(select(func.count()).select_from(KbVersion).where(KbVersion.course_id == cid))
    assert os.path.exists(path)

    assert a.delete(f'{API}/lectures/{lid}').status_code == 403                 # 学生不能删
    assert client.delete(f'{API}/lectures/{lid}').status_code == 204
    assert client.get(f'{API}/lectures/{lid}').status_code == 404
    assert all(x['id'] != lid for x in client.get(f'{API}/courses/{cid}/lectures').json())
    assert client.get(f'{API}/chunks/{chunk_id}').status_code == 404
    for model, cond in ((Lecture, Lecture.id == lid), (LectureVersion, LectureVersion.lecture_id == lid),
                        (Section, Section.version_id == vid), (Chunk, Chunk.version_id == vid)):
        assert _count(c, model, cond) == 0, model
    with c.db.tx() as s:
        assert s.execute(text('PRAGMA foreign_key_check')).fetchall() == []
        assert s.scalar(select(func.count()).select_from(KbVersion).where(KbVersion.course_id == cid)) == n_kv + 1
        assert s.scalar(select(func.count()).select_from(Topic)) == s.scalar(select(func.count()).select_from(Topic).join(Section, Section.id == Topic.section_id))
        assert s.scalar(select(func.count()).select_from(ProgressTopic).where(ProgressTopic.topic_id.not_in(select(Topic.id)))) == 0
        log = s.scalar(select(AdminLog).where(AdminLog.action == 'lecture.delete'))
        assert log is not None and log.target == f'lecture:{lid}'
        assert s.get(Turn, tid) is not None                                     # 对话保留
    assert not os.path.exists(path)

    view = a.get(f'{API}/conversations/{conv}').json()['turns'][0]
    assert view['citations'] == [] and not re.search(r'【\d+】', view['text'] or '')
    assert _sections(a, cid) == []
    rec = client.get(f'{API}/conversations/{conv}/record')
    assert rec.status_code == 200
    _t2, ev2 = turn(a, conv, '默认参数的值是什么时候求值的？')                   # 之后的对话检索不到这份讲义
    assert ev2[-1]['data']['citations'] == []


def test_delete_lecture_guards(kb):  # noqa: F811
    """TC-172"""
    client, cid, _ = kb
    sample = client.post(f'{API}/courses/{cid}/lectures/sample').json()
    sid = next(x['id'] for x in sample if x.get('is_sample') or x.get('sample'))
    assert client.delete(f'{API}/lectures/{sid}').status_code == 204                # R18-02：示例讲义也能删
    assert not any(x['is_sample'] for x in client.get(f'{API}/courses/{cid}/lectures').json())
    with client.container.db.tx() as s:
        first = s.scalar(text('SELECT min(id) FROM course'))
    client.container.lectures.ensure_samples()                                      # 启动时补示例讲义的那一步
    assert first == cid and not any(x['is_sample'] for x in client.get(f'{API}/courses/{cid}/lectures').json())
    assert client.post(f'{API}/courses/{cid}/lectures/sample').status_code == 200    # 要用时可以再启用
    assert any(x['is_sample'] for x in client.get(f'{API}/courses/{cid}/lectures').json())
    r = upload(client, cid)
    lid, vid = r.json()['lecture_id'], r.json()['version_id']
    c = client.container
    with c.db.tx() as s:
        st = s.get(LectureVersion, vid).status
    if st in ('queued', 'running'):
        assert client.delete(f'{API}/lectures/{lid}').status_code == 409
    assert wait(client, vid)['status'] == 'ready'
    assert client.delete(f'{API}/lectures/{lid}').status_code == 204


def test_course_archive(kb):  # noqa: F811
    """TC-173"""
    client, cid, _ = kb
    (a,) = _students(client, cid, 'b-arc', '一班')
    assert [x['id'] for x in a.get(f'{API}/me').json()['courses']] == [cid]
    vid = upload(client, cid).json()['version_id']
    assert wait(client, vid)['status'] == 'ready'
    conv = new_conv(a, course_id=cid)['id']
    r = client.patch(f'{API}/courses/{cid}', json={'archived': True})
    assert r.status_code == 200 and r.json()['archived'] is True
    assert next(x for x in client.get(f'{API}/courses', params={'archived': 1}).json() if x['id'] == cid)['archived'] is True
    assert a.get(f'{API}/me').json()['courses'] == []
    assert a.post(f'{API}/conversations', json={'course_id': cid}).status_code == 404
    assert a.get(f'{API}/conversations').json()['items'] == []                      # 归档课程的对话不列（U9-09）
    r = a.post(f'{API}/conversations/{conv}/turns', json={'text': '还在吗'})           # 不再接受新消息（U9-10）
    assert r.status_code == 404 and r.json()['error']['message'] == '这门课已归档'
    assert client.patch(f'{API}/courses/{cid}', json={'archived': False}).json()['archived'] is False
    assert [x['id'] for x in a.get(f'{API}/me').json()['courses']] == [cid]
    assert [x['id'] for x in a.get(f'{API}/conversations').json()['items']] == [conv]
    with client.container.db.tx() as s:
        acts = [x.action for x in s.scalars(select(AdminLog).where(AdminLog.target == f'course:{cid}'))]
    assert 'course.archive' in acts and 'course.restore' in acts
