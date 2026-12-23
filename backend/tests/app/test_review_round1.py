"""对抗式审查第 1 轮的开发侧补充测试（问题单 docs/review/对抗式审查_第1轮问题单.md）。

审查线程的验收测试在 tests/adversarial；这里补它们没覆盖到的边界。
"""
import json

from sqlalchemy import select

from app.db.models import AdminLog
from tests.app.test_auth_api import login

API = '/api/v1'
QWEN = {'name': 'qwen', 'base_url': 'https://dashscope.aliyuncs.com/compatible-mode/v1', 'model_name': 'qwen-plus',
        'api_key_env': 'DASHSCOPE_API_KEY', 'default_params': {'temperature': 0.3}}


# ---------------------------------------------------------------- ADV-03
def test_adv03_only_admin_teacher_manages_models(lead, monkeypatch):
    client, cid, _ = lead
    monkeypatch.setenv('DASHSCOPE_API_KEY', 'sk-test')
    assert client.get(f'{API}/me').json()['user']['is_admin'] is True
    r = client.post(f'{API}/models', json=QWEN)
    assert r.status_code == 201, r.text
    mid = r.json()['id']
    t2 = login(client, client.post(f'{API}/courses/{cid}/invites', json={'role': 'teacher', 'count': 1, 'batch': 'co'}).json()['items'][0])
    assert t2.get(f'{API}/me').json()['user']['is_admin'] is False
    assert [m['name'] for m in t2.get(f'{API}/models').json()] == ['qwen']           # 只读可以
    for method, path, body in (('post', '/models', {**QWEN, 'name': 'q2'}), ('patch', f'/models/{mid}', {'disabled': True}),
                               ('post', f'/models/{mid}/ping', None)):
        r = getattr(t2, method)(f'{API}{path}', **({'json': body} if body is not None else {}))
        assert r.status_code == 403, (path, r.text)


def test_adv03_host_change_and_log(lead, monkeypatch):
    client, _cid, _ = lead
    monkeypatch.setenv('DASHSCOPE_API_KEY', 'sk-test')
    mid = client.post(f'{API}/models', json=QWEN).json()['id']
    # 同一主机换路径可以；换主机必须同时给出密钥变量（清空也算给出）
    assert client.patch(f'{API}/models/{mid}', json={'base_url': 'https://dashscope.aliyuncs.com/v2'}).status_code == 200
    r = client.patch(f'{API}/models/{mid}', json={'base_url': 'http://evil.example/v1'})
    assert r.status_code == 422 and r.json()['error']['detail']['fields'] == ['api_key_env']
    r = client.patch(f'{API}/models/{mid}', json={'base_url': 'http://127.0.0.1:9/v1', 'api_key_env': None})
    assert r.status_code == 200 and r.json()['api_key_env'] is None
    r = client.patch(f'{API}/models/{mid}', json={'default_params': {'temperature': 0.9}})
    assert r.status_code == 200
    with client.container.db.tx() as s:
        logs = [(a.action, json.loads(a.detail_json)) for a in s.scalars(select(AdminLog).order_by(AdminLog.id))]
    assert ('model.create', {**{k: QWEN[k] for k in ('base_url', 'model_name', 'api_key_env')},
                             'default_params': {'temperature': 0.3}}) in logs
    assert logs[-1] == ('model.update', {'default_params': {'temperature': 0.9}})


def test_adv03_allowlist_message_names_allowed(lead):
    client, _cid, _ = lead
    r = client.post(f'{API}/models', json={**QWEN, 'api_key_env': 'HOME'})
    assert r.status_code == 422 and 'DASHSCOPE_API_KEY' in r.json()['error']['detail']['allowed']


# ---------------------------------------------------------------- ADV-04
def test_adv04_rate_limits_and_inflight(container):
    from app.core.errors import AppError
    from app.services import tutor as T
    svc = container.tutor
    t = [0.0]
    real = T.time.monotonic
    T.time.monotonic = lambda: t[0]
    try:
        for _ in range(T.SENDS_PER_MINUTE):
            svc._rate(7, 'send', T.SENDS_PER_MINUTE)
        t[0] = 20.0
        try:
            svc._rate(7, 'send', T.SENDS_PER_MINUTE)
            raise AssertionError('应限流')
        except AppError as e:
            assert e.code == 'E_RATE_LIMITED' and e.detail['retry_after'] == 40 and '40 秒' in e.message
        svc._rate(8, 'send', T.SENDS_PER_MINUTE)                  # 别人不受影响
        svc._rate(7, 'conversation', T.CONVS_PER_MINUTE)          # 不同种类分开计
        t[0] = 61.0
        svc._rate(7, 'send', T.SENDS_PER_MINUTE)                  # 窗口过去后恢复
    finally:
        T.time.monotonic = real


def test_adv04_rate_limited_response_has_retry_after(lead, monkeypatch):
    client, cid, _ = lead
    from app.services import tutor as T
    monkeypatch.setattr(T, 'CONVS_PER_MINUTE', 1)
    stu = login(client, client.post(f'{API}/courses/{cid}/invites', json={'role': 'student', 'count': 1, 'batch': 's'}).json()['items'][0])
    stu.post(f'{API}/conversations', json={'course_id': cid})             # 第一次计数（课程未配置，结果无关）
    r = stu.post(f'{API}/conversations', json={'course_id': cid})
    assert r.status_code == 429 and r.json()['error']['code'] == 'E_RATE_LIMITED'
    assert int(r.headers['Retry-After']) >= 1 and r.json()['error']['detail']['retry_after'] >= 1


# ---------------------------------------------------------------- ADV-05
def _login(client, login, code, ip):
    return client.post(f'{API}/auth/login', json={'login_name': login, 'invite_code': code},
                       headers={'X-Forwarded-For': ip})


def test_adv05_lock_is_per_source(lead):
    client, cid, _ = lead
    item = client.post(f'{API}/courses/{cid}/invites', json={'role': 'student', 'count': 1, 'batch': 's'}).json()['items'][0]
    # TestClient 的来源地址是 testclient，不在可信代理名单里，X-Forwarded-For 不被采信：先放开名单模拟同机反向代理
    client.container.settings.trusted_proxies = 'testclient'
    codes = [_login(client, item['login_name'], 'AAAA-AAAA', '203.0.113.9').json()['error']['code'] for _ in range(5)]
    assert codes[-1] == 'E_AUTH_LOCKED'
    # 别处的输错不影响本人：另一个来源第一次输错只是 E_AUTH_INVALID，正确的邀请码在哪里都能登录（R2-05）
    assert _login(client, item['login_name'], 'AAAA-AAAA', '198.51.100.7').json()['error']['code'] == 'E_AUTH_INVALID'
    assert _login(client, item['login_name'], item['invite_code'], '203.0.113.9').status_code == 200


def test_adv05_forwarded_header_ignored_from_untrusted_peer(lead):
    client, cid, _ = lead
    item = client.post(f'{API}/courses/{cid}/invites', json={'role': 'student', 'count': 1, 'batch': 's'}).json()['items'][0]
    codes = [_login(client, item['login_name'], 'AAAA-AAAA', f'10.0.0.{i}').json()['error']['code'] for i in range(4)]
    assert codes == ['E_AUTH_INVALID'] * 2 + ['E_AUTH_LOCKED'] * 2          # 每次伪造不同的来源，仍按真实来源计数


def test_adv05_ip_throttle_and_capacity(container):
    from app.core.errors import AppError
    from app.services import auth as A
    auth = container.auth
    t = [0.0]
    auth.clock = lambda: t[0]
    with container.db.tx() as s:
        login, code = auth.create_user(s, 'student')
    codes = []
    for i in range(A.IP_MAX_FAILS):                       # 同一来源输错满 50 次（每个账号只错一次）
        try:
            auth.login(f'S{i:03d}', 'XXXX-XXXX', ip='1.2.3.4')
        except AppError as e:
            codes.append(e.code)
    assert codes[-1] == 'E_AUTH_LOCKED' and codes.count('E_AUTH_LOCKED') == 1
    try:
        auth.login('S999', 'XXXX-XXXX', ip='1.2.3.4')
    except AppError as e:
        assert e.code == 'E_AUTH_LOCKED' and e.detail['retry_after'] == A.WAIT_CAP
    assert auth.login(login, code, ip='1.2.3.4')[1].login_name == login     # 正确的邀请码不受来源减速影响（R2-05）
    t[0] = A.WINDOW_S + A.WAIT_CAP + 1
    try:
        auth.login('S999', 'XXXX-XXXX', ip='1.2.3.4')
    except AppError as e:
        assert e.code == 'E_AUTH_INVALID'
    # 乱填账号名不会让计数表无限增长
    A_MAX, A.MAX_ENTRIES = A.MAX_ENTRIES, 100
    try:
        for i in range(500):
            try:
                auth.login(f'X{i}', 'XXXX-XXXX', ip=f'9.9.{i // 250}.{i % 250}')
            except AppError:
                pass
        assert len(auth._fails) <= 100
    finally:
        A.MAX_ENTRIES = A_MAX


# ---------------------------------------------------------------- ADV-07、ADV-09
def test_adv07_api_docs_off_by_default(client):
    assert client.get(f'{API}/docs').status_code == 404
    assert client.get(f'{API}/openapi.json').status_code == 404


def test_adv09_static_files_stay_in_dist(tmp_path):
    from fastapi.testclient import TestClient

    from app.main import create_app
    from app.core.settings import Settings
    dist = tmp_path / 'dist'
    (dist / 'assets').mkdir(parents=True)
    (dist / 'index.html').write_text('INDEX')
    (dist / 'robots.txt').write_text('ROBOTS')
    (tmp_path / 'dist-old').mkdir()
    (tmp_path / 'dist-old' / 'secret.txt').write_text('SECRET')
    app = create_app(Settings(data_dir=str(tmp_path / 'data'), log_dir='-', frontend_dist=str(dist)))
    with TestClient(app) as c:
        assert c.get('/robots.txt').text == 'ROBOTS'
        assert 'SECRET' not in c.get('/../dist-old/secret.txt').text
        assert 'SECRET' not in c.get('/%2e%2e/dist-old/secret.txt').text


# ---------------------------------------------------------------- ADV-08
def test_adv08_revoke_scoped_to_course(lead):
    client, cid, first = lead
    t2 = login(client, client.post(f'{API}/courses/{cid}/invites', json={'role': 'teacher', 'count': 1, 'batch': 'co'}).json()['items'][0])
    # T02 自己再开一门课；T01 把 T02 移出本课程：另一门课照常（U11-03 起教师账号不随课程，移出在课程的协作教师里做）
    other = t2.post(f'{API}/courses', json={'name': '数据结构'}).json()['id']
    uid2 = t2.get(f'{API}/me').json()['user']['id']
    assert client.delete(f'{API}/courses/{cid}/teachers/{uid2}').status_code == 200
    me = t2.get(f'{API}/me')
    assert me.status_code == 200 and [c['id'] for c in me.json()['courses']] == [other]
    assert t2.get(f'{API}/courses/{cid}/teachers').status_code == 403
    # 停用整批时，T02 是“数据结构”的首位教师，不会被停用
    assert client.post(f'{API}/invite-batches/co/revoke').json()['revoked'] == 0
    assert t2.get(f'{API}/me').status_code == 200
    # 协作教师不能停用首位教师所在的批次里的首位教师
    t3 = login(client, client.post(f'{API}/courses/{cid}/invites', json={'role': 'teacher', 'count': 1, 'batch': 'co3'}).json()['items'][0])
    with client.container.db.tx() as s:
        from app.db.models import Invite, User
        uid = s.scalar(select(User.id).where(User.login_name == first))
        s.get(Invite, uid).batch = 'co3' if s.get(Invite, uid) else None
    assert t3.post(f'{API}/courses/{cid}/invites/co3/revoke').json()['revoked'] == 0
    assert client.get(f'{API}/me').status_code == 200
