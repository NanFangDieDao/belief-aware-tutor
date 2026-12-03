"""登录、角色与邀请码接口（TC-001、TC-003 部分、TC-004 部分、TC-005、TC-006）。"""
import sqlite3

from fastapi.testclient import TestClient

API = '/api/v1'


def test_login_me_logout(admin):
    client, cid, login = admin
    me = client.get(f'{API}/me').json()
    assert me['user']['login_name'] == login and me['user']['role'] == 'admin'
    assert me['courses'] == [{'id': cid, 'name': 'Python 程序设计'}]
    assert client.post(f'{API}/auth/logout').status_code == 204
    r = client.get(f'{API}/me')
    assert r.status_code == 401 and r.json()['error']['code'] == 'E_AUTH_REQUIRED'


def test_login_failures_lock_account(admin):
    client, _cid, login = admin
    client.post(f'{API}/auth/logout')
    codes = [client.post(f'{API}/auth/login', json={'login_name': login, 'invite_code': 'AAAA-AAAA'}).json()['error']['code']
             for _ in range(5)]
    assert codes == ['E_AUTH_INVALID'] * 4 + ['E_AUTH_LOCKED']
    r = client.post(f'{API}/auth/login', json={'login_name': login, 'invite_code': 'AAAA-AAAA'})
    assert r.status_code == 429 and r.json()['error']['code'] == 'E_AUTH_LOCKED'


def test_lock_expires(container):
    auth = container.auth
    t = [0.0]
    auth.clock = lambda: t[0]
    with container.db.tx() as s:
        login, code = auth.create_user(s, 'student')
    for _ in range(5):
        try:
            auth.login(login, 'XXXX-XXXX')
        except Exception as e:  # noqa: BLE001
            last = e.code
    assert last == 'E_AUTH_LOCKED'
    t[0] = 599
    try:
        auth.login(login, code)
        raise AssertionError('应仍锁定')
    except Exception as e:  # noqa: BLE001
        assert e.code == 'E_AUTH_LOCKED'
    t[0] = 601
    token, p = auth.login(login, code.lower().replace('-', ''))       # 大小写与分隔符不敏感
    assert p.login_name == login and token


def test_csrf_header_required(admin):
    client, cid, _ = admin
    r = client.post(f'{API}/invites', json={'role': 'student', 'course_id': cid, 'count': 1, 'batch': 'b'},
                    headers={'X-Requested-With': ''})
    assert r.status_code == 403


def test_invites_create_list_revoke(admin):
    client, cid, _ = admin
    r = client.post(f'{API}/invites', json={'role': 'student', 'course_id': cid, 'count': 3, 'batch': 'trial-1'})
    assert r.status_code == 200, r.text
    items = r.json()['items']
    assert [i['login_name'] for i in items] == ['S001', 'S002', 'S003']
    assert all(len(i['invite_code']) == 9 and i['invite_code'][4] == '-' for i in items)
    assert not set(''.join(i['invite_code'] for i in items)) & set('0O1IL')
    # 重名批次
    assert client.post(f'{API}/invites', json={'role': 'student', 'course_id': cid, 'count': 1, 'batch': 'trial-1'}).status_code == 422
    # 列表不含明文
    lst = client.get(f'{API}/invites', params={'batch': 'trial-1'}).json()
    assert len(lst['items']) == 3 and 'invite_code' not in str(lst)
    # 学生登录成功，并只看到自己的课程
    stu = TestClient(client.app, headers={'X-Requested-With': 'fetch'})
    r = stu.post(f'{API}/auth/login', json={'login_name': 's001', 'invite_code': items[0]['invite_code']})
    assert r.status_code == 200 and r.json()['user']['role'] == 'student'
    assert r.json()['user']['display_name'] == 'S001'
    # 学生不能调用管理员接口
    r = stu.post(f'{API}/invites', json={'role': 'student', 'course_id': cid, 'count': 1, 'batch': 'x'})
    assert r.status_code == 403 and r.json()['error']['code'] == 'E_FORBIDDEN'
    assert stu.get(f'{API}/invites', params={'batch': 'trial-1'}).status_code == 403
    # 作废整批：已登录的会话失效，之后不能登录
    assert client.post(f'{API}/invites/trial-1/revoke').json()['revoked'] == 3
    assert stu.get(f'{API}/me').status_code == 401
    r = stu.post(f'{API}/auth/login', json={'login_name': 'S002', 'invite_code': items[1]['invite_code']})
    assert r.json()['error']['code'] == 'E_AUTH_INVALID'


def test_invite_other_course_forbidden(admin):
    client, cid, _ = admin
    r = client.post(f'{API}/invites', json={'role': 'teacher', 'course_id': cid + 99, 'count': 1, 'batch': 'x'})
    assert r.json()['error']['code'] == 'E_FORBIDDEN'


def test_expired_invite_cannot_login(admin):
    client, cid, _ = admin
    items = client.post(f'{API}/invites', json={'role': 'teacher', 'course_id': cid, 'count': 1, 'batch': 'old',
                                                 'expires_at': '2020-01-01T00:00:00Z'}).json()['items']
    r = client.post(f'{API}/auth/login', json={'login_name': items[0]['login_name'], 'invite_code': items[0]['invite_code']})
    assert r.json()['error']['code'] == 'E_AUTH_INVALID'


def test_secrets_not_stored_in_plaintext(admin, settings):
    client, cid, _ = admin
    items = client.post(f'{API}/invites', json={'role': 'student', 'course_id': cid, 'count': 2, 'batch': 'p'}).json()['items']
    token = client.cookies.get('bat_session')
    dump = '\n'.join(sqlite3.connect(settings.db_path).iterdump())
    for i in items:
        assert i['invite_code'] not in dump
    assert token and token not in dump
    assert '$argon2id$' in dump


def test_validation_error_shape(admin):
    client, cid, _ = admin
    r = client.post(f'{API}/invites', json={'role': 'admin', 'course_id': cid, 'count': 0, 'batch': '空 格'})
    body = r.json()
    assert r.status_code == 422 and body['error']['code'] == 'E_VALIDATION'
    assert set(body['error']['detail']['fields']) >= {'role', 'count', 'batch'}


def test_health_public_and_admin(admin):
    client, _cid, _ = admin
    full = client.get(f'{API}/health').json()
    assert full['status'] == 'ok', full
    assert full['detail']['sandbox']['ok'] and full['detail']['knowledge_base']['ok']
    anon = TestClient(client.app).get(f'{API}/health').json()
    assert anon == {'status': 'ok'}


def test_unknown_route_error_shape(client):
    r = client.get(f'{API}/nope')
    assert r.status_code == 404 and r.json()['error']['code'] == 'E_NOT_FOUND'
