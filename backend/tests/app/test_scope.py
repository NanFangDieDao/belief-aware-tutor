"""班级与学习范围（第 8 轮 N8-05；TC-152～TC-154）：新导入的讲义默认不开放；开放给某个班级后只有这个班的学生能看到、
检索到、练到；改了范围立即生效；学情与对话记录可以按班级、按讲义筛选。"""
from fastapi.testclient import TestClient

from app.db.models import Turn
from tests.app.test_lecture_api import API, container, kb, upload, wait  # noqa: F401  container、kb 是夹具
from tests.app.test_tutor_api import new_conv, turn


def _students(client, cid, batch, group, n=1):
    r = client.post(f'{API}/courses/{cid}/invites', json={'role': 'student', 'count': n, 'batch': batch, 'group': group})
    assert r.status_code == 200, r.text
    out = []
    for it in r.json()['items']:
        sc = TestClient(client.app, headers={'X-Requested-With': 'fetch'})
        assert sc.post(f'{API}/auth/login', json=it).status_code == 200
        out.append(sc)
    return out


def _sections(sc, cid):
    return [x['title'] for lec in sc.get(f'{API}/progress', params={'course': cid}).json()['lectures'] for x in lec['sections']]


def test_scope_by_group_takes_effect_immediately(kb):  # noqa: F811
    """TC-152：新讲义随课程；改为只开放给一班后只有一班能看到、检索到、练到；改为全体后二班立即能用；移出后已有对话保留、不再用这份讲义。"""
    client, cid, _ = kb
    (a,) = _students(client, cid, 'b-one', '一班')
    (b,) = _students(client, cid, 'b-two', '二班')
    g = client.get(f'{API}/courses/{cid}/groups').json()
    gid = {x['name']: x['id'] for x in g['groups']}
    assert set(gid) == {'一班', '二班'} and all(len(x['members']) == 1 for x in g['groups'])

    r = upload(client, cid)
    lid, vid = r.json()['lecture_id'], r.json()['version_id']
    assert wait(client, vid)['status'] == 'ready'
    lec = client.get(f'{API}/courses/{cid}/lectures').json()[0]
    assert lec['scope'] == {'mode': 'course', 'all': False, 'groups': [], 'users': [], 'closed': False,   # 新导入的讲义随课程（U11-03）
                            'course': {'label': '2 个班级', 'closed': False}}
    assert _sections(a, cid) and _sections(b, cid)

    r = client.put(f'{API}/lectures/{lid}/scope', json={'groups': [gid['一班']]})
    assert r.status_code == 200 and r.json()['groups'] == [{'id': gid['一班'], 'name': '一班'}]
    assert _sections(a, cid) and _sections(b, cid) == []

    ca, cb = new_conv(a, course_id=cid)['id'], new_conv(b, course_id=cid)['id']
    ta, _ = turn(a, ca, '默认参数的值是什么时候求值的？')
    tb, _ = turn(b, cb, '默认参数的值是什么时候求值的？')
    with client.container.db.tx() as s:
        assert '【课程讲义】' in s.get(Turn, ta).context_text
        assert '【课程讲义】' not in (s.get(Turn, tb).context_text or '')
    sec = client.get(f'{API}/lectures/{lid}').json()['sections'][0]['id']
    assert b.post(f'{API}/conversations/{cb}/exercises', json={'section_id': sec}).status_code == 403

    assert client.put(f'{API}/lectures/{lid}/scope', json={'all': True}).json()['mode'] == 'course'   # 讲义的“全体”即随课程（W11-04）
    assert _sections(b, cid)                                                           # 改了范围立即生效
    tb2, _ = turn(b, cb, '默认参数的值是什么时候求值的？')
    with client.container.db.tx() as s:
        assert '【课程讲义】' in s.get(Turn, tb2).context_text

    assert client.put(f'{API}/lectures/{lid}/scope', json={}).json() == {'mode': 'custom', 'all': False, 'groups': [], 'users': [],
                                                                          'closed': True, 'course': {'label': '2 个班级', 'closed': False}}
    ta2, _ = turn(a, ca, '再讲讲默认参数？')
    with client.container.db.tx() as s:
        assert '【课程讲义】' not in (s.get(Turn, ta2).context_text or '')
    assert len(a.get(f'{API}/conversations/{ca}').json()['turns']) == 2               # 已有对话保留


def test_scope_single_user_and_insights_filters(kb):  # noqa: F811
    """TC-153：开放给个别学生；学情、学生列表、对话记录按班级与讲义筛选；非本课程的班级与学生不能指定。"""
    client, cid, _ = kb
    (a,) = _students(client, cid, 'c-one', '甲班')
    (b,) = _students(client, cid, 'c-two', '乙班')
    g = client.get(f'{API}/courses/{cid}/groups').json()
    gid = {x['name']: x['id'] for x in g['groups']}
    uid = {x['login_name']: x['id'] for x in g['students']}
    r = upload(client, cid)
    lid = r.json()['lecture_id']
    wait(client, r.json()['version_id'])
    me_b = b.get(f'{API}/me').json()['user']['login_name']
    assert client.put(f'{API}/lectures/{lid}/scope', json={'users': [uid[me_b]]}).status_code == 200
    assert _sections(b, cid) and _sections(a, cid) == []
    assert client.put(f'{API}/lectures/{lid}/scope', json={'groups': [99999]}).status_code == 422
    assert client.put(f'{API}/lectures/{lid}/scope', json={'users': [99999]}).status_code == 422

    turn(a, new_conv(a, course_id=cid)['id'], '你好')
    turn(b, new_conv(b, course_id=cid)['id'], '默认参数的值是什么时候求值的？')
    st = client.get(f'{API}/courses/{cid}/students', params={'group': gid['乙班']}).json()
    assert [x['login_name'] for x in st] == [me_b]
    conv = client.get(f'{API}/courses/{cid}/conversations', params={'group': gid['甲班']}).json()
    assert conv['total'] == 1 and conv['items'][0]['student']['login_name'] != me_b
    conv = client.get(f'{API}/courses/{cid}/conversations', params={'lecture': lid}).json()
    assert conv['total'] == 1 and conv['items'][0]['student']['login_name'] == me_b
    assert client.get(f'{API}/courses/{cid}/insights/overview', params={'group': gid['乙班']}).json()['total']['students'] == 1
    assert client.get(f'{API}/courses/{cid}/insights/overview', params={'group': 99999}).status_code == 422
    assert len(client.get(f'{API}/courses/{cid}/insights/weak-sections', params={'lecture': lid}).json()) >= 1


def test_groups_crud(kb):  # noqa: F811
    """TC-154：新建、改名、调整成员、删除班级（同时去掉以它为对象的开放范围）；邀请码可放进已有班级。"""
    client, cid, _ = kb
    (a,) = _students(client, cid, 'd-one', '丙班')
    g = client.post(f'{API}/courses/{cid}/groups', json={'name': '提高班'}).json()
    gid = {x['name']: x['id'] for x in g['groups']}
    assert client.post(f'{API}/courses/{cid}/groups', json={'name': '提高班'}).status_code == 422
    uid = g['students'][0]['id']
    g = client.patch(f'{API}/groups/{gid["提高班"]}', json={'name': '提高一班', 'add': [uid]}).json()
    row = next(x for x in g['groups'] if x['id'] == gid['提高班'])
    assert row['name'] == '提高一班' and row['members'] == [uid]
    assert client.patch(f'{API}/groups/{gid["提高班"]}', json={'add': [99999]}).status_code == 422
    r = client.post(f'{API}/courses/{cid}/invites', json={'role': 'student', 'count': 2, 'batch': 'd-two', 'group_id': gid['提高班']})
    assert r.status_code == 200
    row = next(x for x in client.get(f'{API}/courses/{cid}/groups').json()['groups'] if x['id'] == gid['提高班'])
    assert len(row['members']) == 3
    r = upload(client, cid)
    lid = r.json()['lecture_id']
    wait(client, r.json()['version_id'])
    client.put(f'{API}/lectures/{lid}/scope', json={'groups': [gid['提高班']]})
    assert _sections(a, cid)
    g = client.delete(f'{API}/groups/{gid["提高班"]}').json()
    assert all(x['id'] != gid['提高班'] for x in g['groups'])
    assert client.get(f'{API}/lectures/{lid}/scope').json()['groups'] == [] and _sections(a, cid) == []
