"""一门课挂多份讲义（第 17 轮 U17-02；TC-252；R17-01 教师排先后，TC-254）：学习进度按讲义分组、按上传先后排列；导师从各份讲义检索；
课程停用一份讲义后，学习进度、开场建议与检索都不再有它，再启用立即回来；同名小节分属两份讲义时各自列出。"""
from app.db.models import Turn
from tests.app.test_lecture_api import API, LECTURE, container, kb, upload, wait  # noqa: F401  container、kb 是夹具
from tests.app.test_scope import _students
from tests.app.test_tutor_api import new_conv, turn

SECOND = """# 字典与集合

## 字典的键

字典的键必须是可哈希的对象。列表不能作为字典的键，元组只要元素都可哈希就可以。

## 集合去重

集合会自动去掉重复元素。把列表转成集合再转回列表，元素顺序不一定保留。

## 关键字参数

在调用 dict() 时可以用关键字参数构造字典，例如 dict(a=1, b=2)。
"""


def _progress(sc, cid):
    return [(lec['title'], [x['title'] for x in lec['sections']]) for lec in sc.get(f'{API}/progress', params={'course': cid}).json()['lectures']]


def test_two_lectures_in_one_course(kb):  # noqa: F811
    client, cid, _ = kb
    (a,) = _students(client, cid, 'm-one', '一班')
    r1 = upload(client, cid, title='Python 程序设计')
    assert wait(client, r1.json()['version_id'])['status'] == 'ready'
    r2 = upload(client, cid, text=SECOND, name='字典与集合.md', title='字典与集合')
    assert wait(client, r2.json()['version_id'])['status'] == 'ready'
    l1, l2 = r1.json()['lecture_id'], r2.json()['lecture_id']

    prog = _progress(a, cid)
    assert [t for t, _ in prog] == ['Python 程序设计', '字典与集合']                 # 按上传先后
    assert '关键字参数' in prog[0][1] and '关键字参数' in prog[1][1]                 # 同名小节各在自己的讲义下

    conv = new_conv(a, course_id=cid)['id']
    t1, _ = turn(a, conv, '字典的键为什么不能是列表？')
    with client.container.db.tx() as s:
        ctx = s.get(Turn, t1).context_text
    assert '【课程讲义】' in ctx and '可哈希' in ctx                                  # 从第二份讲义检索到

    assert client.patch(f'{API}/lectures/{l2}', json={'status': 'disabled'}).status_code == 200
    assert [t for t, _ in _progress(a, cid)] == ['Python 程序设计']
    sug = a.get(f'{API}/conversations/{new_conv(a, course_id=cid)["id"]}/suggestions').json()
    assert not any('字典' in x['label'] or '集合' in x['label'] for x in sug)
    t2, _ = turn(a, conv, '集合会去掉重复元素吗？')
    with client.container.db.tx() as s:
        assert '集合会自动去掉重复元素' not in (s.get(Turn, t2).context_text or '')

    assert client.patch(f'{API}/lectures/{l2}', json={'status': 'active'}).status_code == 200
    assert [t for t, _ in _progress(a, cid)] == ['Python 程序设计', '字典与集合']
    assert l1 != l2


def test_teacher_orders_lectures(kb):  # noqa: F811
    """TC-254（R17-01）：教师列表与学生进度同一个顺序；教师调换后两边都变，新导入的放最后；讲义不全或有别的课的讲义时拒绝。"""
    client, cid, _ = kb
    (a,) = _students(client, cid, 'm-ord', '一班')
    ids = []
    for text, name, title in ((LECTURE, '讲义.md', 'Python 程序设计'), (SECOND, '字典与集合.md', '字典与集合')):
        r = upload(client, cid, text=text, name=name, title=title)
        assert wait(client, r.json()['version_id'])['status'] == 'ready'
        ids.append(r.json()['lecture_id'])
    titles = lambda: [x['title'] for x in client.get(f'{API}/courses/{cid}/lectures').json()]
    assert titles() == ['Python 程序设计', '字典与集合'] == [t for t, _ in _progress(a, cid)]

    r = client.put(f'{API}/courses/{cid}/lectures/order', json={'ids': ids[::-1]})
    assert r.status_code == 200 and [x['title'] for x in r.json()] == ['字典与集合', 'Python 程序设计']
    assert [t for t, _ in _progress(a, cid)] == ['字典与集合', 'Python 程序设计']
    tutor = client.container.tutor
    with client.container.db.tx() as s:                     # 导师用的课程顺序（ctx['order'] 的来源）也跟着变
        secs = tutor._sections(s, cid, tutor._current_kv(s, cid))
    assert secs[0]['lecture'] == '字典与集合'

    r3 = upload(client, cid, text=SECOND.replace('字典与集合', '文件读写'), name='文件读写.md', title='文件读写')
    assert wait(client, r3.json()['version_id'])['status'] == 'ready'
    assert titles() == ['字典与集合', 'Python 程序设计', '文件读写']             # 新导入的放最后

    assert client.put(f'{API}/courses/{cid}/lectures/order', json={'ids': ids}).status_code == 422          # 少一份
    assert client.put(f'{API}/courses/{cid}/lectures/order', json={'ids': [*ids, ids[0]]}).status_code == 422
    assert a.put(f'{API}/courses/{cid}/lectures/order', json={'ids': ids}).status_code in (401, 403)


def test_sample_lecture_moves_freely(kb):  # noqa: F811
    """TC-257（R18-01）：示例讲义也能排到前面；启用示例讲义时它放在最后；学生的学习进度跟着教师的顺序。"""
    client, cid, _ = kb
    (a,) = _students(client, cid, 'm-smp', '一班')
    r = upload(client, cid, title='Python 程序设计')
    assert wait(client, r.json()['version_id'])['status'] == 'ready'
    lid = r.json()['lecture_id']
    client.container.lectures.import_sample(cid)                                   # 正式版默认不开示例讲义，直接导入
    rows = client.get(f'{API}/courses/{cid}/lectures').json()
    assert [x['is_sample'] for x in rows] == [False, True]                          # 新启用的示例讲义在最后
    sid = rows[1]['id']
    r = client.put(f'{API}/courses/{cid}/lectures/order', json={'ids': [sid, lid]})
    assert r.status_code == 200 and [x['id'] for x in r.json()] == [sid, lid]
    assert [x['id'] for x in client.get(f'{API}/courses/{cid}/lectures').json()] == [sid, lid]
    assert _progress(a, cid)[0][0] == rows[1]['title'] and _progress(a, cid)[1][0] == 'Python 程序设计'
