"""讲义导入轮转（U9-11；TC-178）。

一份大讲义上传新版本时，后到的小讲义不必等它整理完；大讲义被放回队尾期间，学生继续用旧版本，
学习进度、检索、引用都不出现空档；新版本整理好后才换上。
"""
import threading
import time

from app.db.models import Lecture
from tests.app.test_lecture_api import API, LECTURE, container, kb, upload, wait  # noqa: F401  container、kb 是夹具
from tests.app.test_scope import _sections, _students
from tests.app.test_tutor_api import new_conv, turn

BIG = '# 大讲义\n\n' + '\n\n'.join(f'## 第 {i} 节 默认参数之{i}\n\n默认参数的值在执行 def 语句时求值一次，第 {i} 个例子。之后每次调用都使用同一个对象。'
                                  for i in range(1, 13))


def test_small_lecture_not_blocked_and_old_version_keeps_serving(kb):  # noqa: F811
    """TC-178"""
    client, cid, _ = kb
    c = client.container
    (a,) = _students(client, cid, 'b-rot', '一班')
    r = upload(client, cid)
    lid, v1 = r.json()['lecture_id'], r.json()['version_id']
    assert wait(client, v1)['status'] == 'ready'
    assert client.put(f'{API}/lectures/{lid}/scope', json={'all': True}).status_code == 200
    before = _sections(a, cid)
    assert before

    c.lectures.slice_items = 1                         # 每做完一节就看一次队列
    slow, orig = threading.Event(), c.lectures._build_section

    def build(vid, n):
        if vid != v1:
            time.sleep(0.15 if not slow.is_set() else 0)
        return orig(vid, n)
    c.lectures._build_section = build
    try:
        r2 = client.post(f'{API}/lectures/{lid}/versions', files={'file': ('大讲义.md', BIG.encode('utf-8'), 'text/markdown')})
        assert r2.status_code == 202, r2.text
        v2 = r2.json()['version_id']
        for _ in range(100):                           # 大讲义开始整理
            if client.get(f'{API}/lecture-versions/{v2}').json()['status'] == 'building':
                break
            time.sleep(0.05)
        r3 = upload(client, cid, text=LECTURE.replace('Python 程序设计', '小讲义'), name='小讲义.md')
        v3 = r3.json()['version_id']
        v3_view = client.get(f'{API}/lecture-versions/{v3}').json()
        assert 'queue_ahead' in v3_view
        assert wait(client, v3)['status'] == 'ready'
        assert client.put(f'{API}/lectures/{r3.json()["lecture_id"]}/scope', json={'mode': 'custom'}).status_code == 200  # 小讲义暂不开放
        mid = client.get(f'{API}/lecture-versions/{v2}').json()
        assert mid['status'] != 'ready' and mid['task']['done'] < mid['task']['total']     # 小讲义整理完时大讲义还没做完

        with c.db.tx() as s:                           # 新版本整理好之前，学生仍用旧版本
            assert s.get(Lecture, lid).current_version_id == v1
        assert _sections(a, cid) == before
        conv = new_conv(a, course_id=cid)['id']
        _tid, ev = turn(a, conv, '默认参数的值是什么时候求值的？')
        cites = ev[-1]['data']['citations']
        assert cites and all(x['lecture'] for x in cites)
    finally:
        slow.set()
    assert wait(client, v2)['status'] == 'ready'
    with c.db.tx() as s:
        assert s.get(Lecture, lid).current_version_id == v2
    assert any('第 1 节' in t for t in _sections(a, cid))
