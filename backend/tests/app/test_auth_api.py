"""登录、角色、课程与邀请码接口（TC-001、TC-003 部分、TC-004、TC-005、TC-006、TC-114）。"""
import sqlite3

from fastapi.testclient import TestClient
from sqlalchemy import update

from app.db.models import Invite

API = '/api/v1'


def test_login_me_logout(lead):
    client, cid, login = lead
    me = client.get(f'{API}/me').json()
    assert me['user']['login_name'] == login and me['user']['role'] == 'teacher'
    assert me['courses'] == [{'id': cid, 'name': 'Python 程序设计', 'configured': False,   # 尚未保存设置（U4-01）
                              'domain': None, 'has_code': True, 'domain_auto': True, 'archived': False, 'name_auto': False, 'ended': False}]  # 还没有讲义，领域待推断（N8-01）
    assert client.post(f'{API}/auth/logout').status_code == 204
    r = client.get(f'{API}/me')
    assert r.status_code == 401 and r.json()['error']['code'] == 'E_AUTH_REQUIRED'


def test_login_failures_slow_down_but_correct_code_works(lead):
    """输错 3 次起要等待（R2-05）；等待期间输错返回 429 与剩余秒数，正确的邀请码照常登录。"""
    client, cid, _login = lead
    item = client.post(f'{API}/courses/{cid}/invites', json={'role': 'student', 'count': 1, 'batch': 's'}).json()['items'][0]
    client.post(f'{API}/auth/logout')
    rs = [client.post(f'{API}/auth/login', json={'login_name': item['login_name'], 'invite_code': 'AAAA-AAAA'}) for _ in range(5)]
    assert [r.json()['error']['code'] for r in rs] == ['E_AUTH_INVALID'] * 2 + ['E_AUTH_LOCKED'] * 3
    assert rs[-1].status_code == 429 and 1 <= int(rs[-1].headers['Retry-After']) <= 60
    assert rs[-1].json()['error']['detail']['retry_after'] == int(rs[-1].headers['Retry-After'])
    r = client.post(f'{API}/auth/login', json={'login_name': item['login_name'], 'invite_code': item['invite_code']})
    assert r.status_code == 200, r.text


def test_wait_grows_and_expires(container):
    from app.core.errors import AppError
    from app.services import auth as A
    auth = container.auth
    t = [0.0]
    auth.clock = lambda: t[0]
    with container.db.tx() as s:
        login, code = auth.create_user(s, 'student')
    waits = []
    for _ in range(8):
        try:
            auth.login(login, 'XXXX-XXXX')
        except AppError as e:
            waits.append(e.detail.get('retry_after', 0))
    assert waits == [0, 0, 8, 16, 32, 60, 60, 60]                 # 等待期间输错也计数，封顶 60 秒
    t[0] = 61
    try:
        auth.login(login, 'XXXX-XXXX')
    except AppError as e:
        assert e.detail['retry_after'] == 60
    t[0] = 61 + A.WINDOW_S + 61                                    # 计数满 10 分钟且等待结束后清零
    try:
        auth.login(login, 'XXXX-XXXX')
    except AppError as e:
        assert e.code == 'E_AUTH_INVALID'
    token, p = auth.login(login, code.lower().replace('-', ''))     # 大小写与分隔符不敏感
    assert p.login_name == login and token


def test_csrf_header_required(lead):
    client, cid, _ = lead
    r = client.post(f'{API}/courses/{cid}/invites', json={'role': 'student', 'count': 1, 'batch': 'b'},
                    headers={'X-Requested-With': ''})
    assert r.status_code == 403


def test_invites_create_list_revoke(lead):
    client, cid, _ = lead
    r = client.post(f'{API}/courses/{cid}/invites', json={'role': 'student', 'count': 3, 'batch': 'trial-1'})
    assert r.status_code == 200, r.text
    items = r.json()['items']
    assert [i['login_name'] for i in items] == ['S001', 'S002', 'S003']
    assert all(len(i['invite_code']) == 9 and i['invite_code'][4] == '-' for i in items)
    assert not set(''.join(i['invite_code'] for i in items)) & set('0O1IL')
    # 重名批次
    assert client.post(f'{API}/courses/{cid}/invites', json={'role': 'student', 'count': 1, 'batch': 'trial-1'}).status_code == 422
    # 列表不含明文
    lst = client.get(f'{API}/courses/{cid}/invites', params={'batch': 'trial-1'}).json()
    assert len(lst['items']) == 3 and 'invite_code' not in str(lst)
    # 学生登录成功，并只看到自己的课程
    stu = TestClient(client.app, headers={'X-Requested-With': 'fetch'})
    r = stu.post(f'{API}/auth/login', json={'login_name': 's001', 'invite_code': items[0]['invite_code']})
    assert r.status_code == 200 and r.json()['user']['role'] == 'student'
    assert r.json()['user']['display_name'] == 'S001'
    # 学生不能调用教师接口
    r = stu.post(f'{API}/courses/{cid}/invites', json={'role': 'student', 'count': 1, 'batch': 'x'})
    assert r.status_code == 403 and r.json()['error']['code'] == 'E_FORBIDDEN'
    assert stu.get(f'{API}/courses/{cid}/invites', params={'batch': 'trial-1'}).status_code == 403
    # 作废整批：已登录的会话失效，之后不能登录
    assert client.post(f'{API}/courses/{cid}/invites/trial-1/revoke').json()['revoked'] == 3
    assert stu.get(f'{API}/me').status_code == 401
    r = stu.post(f'{API}/auth/login', json={'login_name': 'S002', 'invite_code': items[1]['invite_code']})
    assert r.json()['error']['code'] == 'E_AUTH_INVALID'


def test_invite_other_course_forbidden(lead):
    client, cid, _ = lead
    r = client.post(f'{API}/courses/{cid + 99}/invites', json={'role': 'teacher', 'count': 1, 'batch': 'x'})
    assert r.json()['error']['code'] == 'E_FORBIDDEN'


def test_expired_invite_cannot_login(lead):
    client, cid, _ = lead
    # 不能生成一出生就过期的邀请码（ADV-08）
    r = client.post(f'{API}/courses/{cid}/invites', json={'role': 'teacher', 'count': 1, 'batch': 'old',
                                                    'expires_at': '2020-01-01T00:00:00Z'})
    assert r.status_code == 422 and r.json()['error']['detail']['fields'] == ['expires_at']
    items = client.post(f'{API}/courses/{cid}/invites', json={'role': 'teacher', 'count': 1, 'batch': 'old',
                                                 'expires_at': '2099-01-01T00:00:00Z'}).json()['items']
    with client.container.db.tx() as s:                       # 模拟到期
        s.execute(update(Invite).where(Invite.batch == 'old').values(expires_at='2020-01-01T00:00:00Z'))
    r = client.post(f'{API}/auth/login', json={'login_name': items[0]['login_name'], 'invite_code': items[0]['invite_code']})
    assert r.json()['error']['code'] == 'E_AUTH_INVALID'


def test_secrets_not_stored_in_plaintext(lead, settings):
    client, cid, _ = lead
    items = client.post(f'{API}/courses/{cid}/invites', json={'role': 'student', 'count': 2, 'batch': 'p'}).json()['items']
    token = client.cookies.get('bat_session')
    dump = '\n'.join(sqlite3.connect(settings.db_path).iterdump())
    for i in items:
        assert i['invite_code'] not in dump
    assert token and token not in dump
    assert '$argon2id$' in dump


def test_validation_error_shape(lead):
    client, cid, _ = lead
    r = client.post(f'{API}/courses/{cid}/invites', json={'role': 'admin', 'count': 0, 'batch': '空 格'})
    body = r.json()
    assert r.status_code == 422 and body['error']['code'] == 'E_VALIDATION'
    assert set(body['error']['detail']['fields']) >= {'role', 'count', 'batch'}


def test_health_public_and_teacher(lead):
    client, _cid, _ = lead
    full = client.get(f'{API}/health').json()
    assert full['status'] == 'ok', full
    assert full['detail']['sandbox']['ok'] and full['detail']['knowledge_base']['ok']
    anon = TestClient(client.app).get(f'{API}/health').json()
    assert anon == {'status': 'ok'}


def test_unknown_route_error_shape(client):
    r = client.get(f'{API}/nope')
    assert r.status_code == 404 and r.json()['error']['code'] == 'E_NOT_FOUND'


def login(client, item):
    c = TestClient(client.app, headers={'X-Requested-With': 'fetch'})
    r = c.post(f'{API}/auth/login', json={'login_name': item['login_name'], 'invite_code': item['invite_code']})
    assert r.status_code == 200, r.text
    return c


def test_co_teacher_has_same_rights(lead):
    """TC-006：教师邀请码使用后即为该课程的协作教师，与原教师权限相同。"""
    client, cid, first = lead
    t2 = login(client, client.post(f'{API}/courses/{cid}/invites', json={'role': 'teacher', 'count': 1, 'batch': 'co'}).json()['items'][0])
    me = t2.get(f'{API}/me').json()
    assert me['user']['role'] == 'teacher' and me['user']['login_name'] == 'T02' and me['courses'][0]['id'] == cid
    # 协作教师也能生成邀请码、查看与作废原教师生成的批次
    client.post(f'{API}/courses/{cid}/invites', json={'role': 'student', 'count': 2, 'batch': 'by-first'})
    assert len(t2.get(f'{API}/courses/{cid}/invites', params={'batch': 'by-first'}).json()['items']) == 2
    assert t2.post(f'{API}/courses/{cid}/invites/by-first/revoke').json()['revoked'] == 2
    teachers = t2.get(f'{API}/courses/{cid}/teachers').json()
    assert [t['login_name'] for t in teachers] == [first, 'T02']
    # 操作记录对两位教师都可见
    actions = [x['action'] for x in client.get(f'{API}/courses/{cid}/logs').json()['items']]
    assert actions[:3] == ['invite.revoke', 'invite.create', 'invite.create']


def test_course_create_and_isolation(lead):
    """TC-114、TC-004：新建课程者成为该课程教师；教师只能访问自己所在课程。"""
    client, cid, _ = lead
    r = client.post(f'{API}/courses', json={'name': '数据结构'})
    assert r.status_code == 201, r.text
    new = r.json()['id']
    assert [c['id'] for c in client.get(f'{API}/courses').json()] == [cid, new]
    # 另一门课程的教师看不到本课程
    t2 = login(client, client.post(f'{API}/courses/{new}/invites', json={'role': 'teacher', 'count': 1, 'batch': 'ds'}).json()['items'][0])
    assert [c['id'] for c in t2.get(f'{API}/me').json()['courses']] == [new]
    for method, path in (('get', f'/courses/{cid}/teachers'), ('get', f'/courses/{cid}/config'),
                         ('get', f'/courses/{cid}/config/history'), ('get', f'/courses/{cid}/logs'),
                         ('get', f'/courses/{cid}/students'), ('get', f'/courses/{cid}/insights/overview'),
                         ('post', f'/courses/{cid}/invites/x/revoke')):
        r = getattr(t2, method)(f'{API}{path}')
        assert r.status_code == 403, (path, r.text)
    assert t2.post(f'{API}/exports', json={'course_id': cid}).status_code == 403
    # 学生不能新建课程
    stu = login(client, client.post(f'{API}/courses/{cid}/invites', json={'role': 'student', 'count': 1, 'batch': 's'}).json()['items'][0])
    assert stu.post(f'{API}/courses', json={'name': 'x'}).status_code == 403
    assert stu.get(f'{API}/courses').status_code == 403
    assert client.post(f'{API}/courses', json={'name': 'x' * 61}).status_code == 422   # 名字可不填（W10-06），但不能过长
