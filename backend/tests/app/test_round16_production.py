"""第 16 轮 R16-06、R16-15：投产前清空工具与正式版不提供示例讲义（TC-227、TC-228）。"""
import json
import os
import sqlite3

import pytest

from app.core.settings import Settings
from app.db.models import Course, Lecture, Model, User
from tools import reset_for_production as RP

API = '/api/v1'


def test_sample_lectures_off_from_env(monkeypatch):
    monkeypatch.delenv('BAT_SAMPLE_LECTURES', raising=False)
    assert Settings.from_env().sample_lectures is False
    monkeypatch.setenv('BAT_SAMPLE_LECTURES', '1')
    assert Settings.from_env().sample_lectures is True


@pytest.fixture
def prod(settings):
    settings.sample_lectures = False
    return settings


def test_production_offers_no_sample_lecture(prod, lead):
    client, cid, _ = lead
    r = client.post(f'{API}/courses', json={'name': '第二门课', 'with_sample': True})
    assert r.status_code == 201 and r.json()['with_sample'] is False
    assert client.get(f'{API}/courses/{r.json()["id"]}/lectures').json() == []
    assert client.post(f'{API}/courses/{cid}/lectures/sample').status_code == 404
    with client.container.db.tx() as s:
        assert s.query(Lecture).count() == 0                     # 启动时也没有给第一门课导入


def _seed(db_path):
    """造一份“测试过的”库：两位教师（A01、T02）、几个学生、模型、课程、对话。"""
    from app.db.database import Database
    from app.services.auth import AuthService
    from app.core.clock import utcnow
    db = Database(db_path)
    auth = AuthService(db)
    with db.tx() as s:
        c = Course(name='测试课', unit_ids_json='[]', created_at=utcnow())
        s.add(c)
        s.flush()
        auth.create_user(s, 'teacher', c.id)
        auth.create_user(s, 'teacher', c.id)
        for _ in range(3):
            auth.create_user(s, 'student', c.id)
        s.query(User).filter(User.login_name == 'T01').update({'login_name': 'A01'})
        s.add(Model(name='m', base_url='http://x/v1', model_name='m', api_key_env='DASHSCOPE_API_KEY', endpoint_key='x', source='cloud', created_at=utcnow()))
    return db


def test_reset_lists_then_wipes_keeping_a01(tmp_path, monkeypatch, capsys):
    data = tmp_path / 'data'
    data.mkdir()
    _seed(str(data / 'app.db'))
    for d in ('lectures/1', 'exports', 'eval', 'cache', 'logs'):
        (data / d).mkdir(parents=True, exist_ok=True)
    (data / 'lectures/1/1.md').write_text('# 讲义', encoding='utf-8')
    (data / 'eval/x.json').write_text('{}', encoding='utf-8')
    (data / 'logs/app.log').write_text('log', encoding='utf-8')
    monkeypatch.setenv('BAT_DATA_DIR', str(data))
    monkeypatch.setenv('BAT_PORT', '1')                           # 没有服务在跑
    monkeypatch.delenv('BAT_LOG_DIR', raising=False)

    assert RP.main([]) == 0                                       # 只列清单
    out = capsys.readouterr().out
    assert '保留的教师账号：A01' in out and '这次只列清单' in out
    with sqlite3.connect(data / 'app.db') as con:
        assert con.execute('SELECT COUNT(*) FROM user').fetchone()[0] == 5

    assert RP.main(['--apply']) == 0
    out = capsys.readouterr().out
    backups = [p for p in os.listdir(data) if p.startswith('backup-')]
    assert len(backups) == 1
    b = data / backups[0]
    with sqlite3.connect(b / 'app.db') as con:
        assert con.execute('SELECT COUNT(*) FROM user').fetchone()[0] == 5      # 备份是清空前的
    assert (b / 'lectures/1/1.md').exists() and (b / 'logs/app.log').exists()
    with sqlite3.connect(data / 'app.db') as con:
        users = con.execute('SELECT login_name, role FROM user ORDER BY id').fetchall()
        assert users == [('A01', 'teacher'), ('S001', 'student')]
        for t in ('course', 'model', 'course_member', 'session', 'auth_session'):
            assert con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] == 0, t
        assert con.execute('SELECT course_id FROM invite WHERE user_id = 1').fetchone() == (None,)
        assert con.execute('PRAGMA foreign_key_check').fetchall() == []
    assert not os.listdir(data / 'lectures') and not os.listdir(data / 'eval') and not os.listdir(data / 'logs')
    assert '测试学生：S001' in out and '邀请码（只显示这一次）：' in out
    code = out.split('邀请码（只显示这一次）：')[1].split()[0]
    assert code not in (b / 'logs/app.log').read_text(encoding='utf-8')
    from app.db.database import Database
    from app.services.auth import AuthService
    _token, who = AuthService(Database(str(data / 'app.db'))).login('S001', code, '127.0.0.1')
    assert who.role == 'student'


def test_session_is_null_when_logged_out(client):
    """登录页打开时取登录信息不再是 401（R16-16，TC-229）。"""
    r = client.get(f'{API}/session')
    assert r.status_code == 200 and r.json() is None
    assert client.get(f'{API}/me').status_code == 401              # 原接口不变


def test_session_and_setup_for_first_run(client):
    """清空后的库：教师登录后 /session 有课程空表，/setup 六步都是 0（R16-07，TC-229）。"""
    c = client.container
    with c.db.tx() as s:
        login, code = c.auth.create_user(s, 'teacher', None)
    assert client.post(f'{API}/auth/login', json={'login_name': login, 'invite_code': code}).status_code == 200
    me = client.get(f'{API}/session').json()
    assert me['user']['login_name'] == login and me['courses'] == []
    st = client.get(f'{API}/setup').json()
    assert st == {'models': 0, 'checkups': 0, 'courses': 0, 'course_id': None, 'configured': 0, 'lectures': 0, 'opened': 0, 'students': 0}


def test_setup_counts_progress(prod, lead):
    client, cid, _ = lead
    from app.core.clock import utcnow
    with client.container.db.tx() as s:
        s.add(Model(name='m', base_url='http://x/v1', model_name='m', api_key_env='DASHSCOPE_API_KEY', endpoint_key='x', source='cloud', created_at=utcnow()))
        client.container.auth.create_user(s, 'student', cid)
    st = client.get(f'{API}/setup').json()
    assert st['models'] == 1 and st['courses'] == 1 and st['course_id'] == cid and st['students'] == 1
    assert st['checkups'] == 0 and st['lectures'] == 0


def test_new_course_gets_default_config_when_model_ready(prod, lead, monkeypatch):
    """有能用的对话模型时，新建课程直接存好默认导师设置（导师、审稿同一个模型，检查强度自动；R16-17，TC-229）。"""
    client, cid, _ = lead
    from app.core.clock import utcnow
    monkeypatch.setenv('DASHSCOPE_API_KEY', 'x')
    client.container.admin.environ = {'DASHSCOPE_API_KEY': 'x'}
    with client.container.db.tx() as s:
        s.add(Model(name='m', base_url='http://x/v1', model_name='m', api_key_env='DASHSCOPE_API_KEY', endpoint_key='x', source='cloud', created_at=utcnow()))
    r = client.post(f'{API}/courses', json={'name': '第二门课'})
    assert r.status_code == 201 and r.json()['configured'] is True
    cfg = client.get(f'{API}/courses/{r.json()["id"]}/config').json()
    assert cfg['tutor_model_id'] == cfg['reviewer_model_id'] and cfg['guard_level'] == 'auto'
    assert client.get(f'{API}/setup').json()['configured'] == 1


def test_task_error_text_is_human_readable():
    """R16-08：任务记录里的错误码或异常类名不直接显示给老师。"""
    from app.core.errors import error_text
    assert error_text(None) is None
    assert error_text('E_CONFIG_INVALID') == '课程设置里的模型不可用'
    assert error_text('KeyError') == '中途出错，已完成的部分保留，可以续跑。'
    assert error_text('httpx.ReadTimeout') == '中途出错，已完成的部分保留，可以续跑。'
    assert error_text('有 2 项没完成，可以续跑') == '有 2 项没完成，可以续跑'


def test_frontend_assets_compressed_and_cached(settings, tmp_path):
    """R16-10：带哈希的静态文件按一年缓存，有 .br/.gz 时按浏览器支持发压缩文件；index.html 每次确认；目录外的文件拿不到。"""
    from fastapi.testclient import TestClient

    from app.container import Container
    from app.main import create_app
    from tests.app.conftest import StubSandbox
    dist = tmp_path / 'dist'
    (dist / 'assets').mkdir(parents=True)
    (dist / 'index.html').write_text('<!doctype html><title>课程辅导</title>')
    (dist / 'favicon.svg').write_text('<svg/>')
    js = 'console.log(1);' * 200
    (dist / 'assets' / 'index-abc.js').write_text(js)
    import gzip
    (dist / 'assets' / 'index-abc.js.gz').write_bytes(gzip.compress(js.encode()))
    (dist / 'assets' / 'index-abc.js.br').write_bytes(b'br-bytes')
    settings.frontend_dist = str(dist)
    with TestClient(create_app(container=Container(settings, sandbox_backend=StubSandbox()))) as c:
        r = c.get('/assets/index-abc.js', headers={'Accept-Encoding': 'gzip, deflate'})
        assert r.status_code == 200 and r.headers['content-encoding'] == 'gzip' and r.text == js
        assert 'immutable' in r.headers['cache-control'] and r.headers['content-type'].startswith('text/javascript')
        r = c.get('/assets/index-abc.js', headers={'Accept-Encoding': 'gzip, br'})
        assert r.headers['content-encoding'] == 'br'
        r = c.get('/assets/index-abc.js', headers={'Accept-Encoding': 'identity'})
        assert 'content-encoding' not in r.headers and r.text == js
        assert c.get('/assets/../index.html').status_code in (200, 404)        # 规范化后不会越出 dist
        assert c.get('/assets/%2e%2e/%2e%2e/etc/passwd').status_code == 404
        assert c.get('/assets/missing.js').status_code == 404
        r = c.get('/teach/courses')
        assert r.status_code == 200 and r.headers['cache-control'] == 'no-cache' and '课程辅导' in r.text
        assert c.get('/favicon.svg').headers['content-type'].startswith('image/svg+xml')
        assert c.get('/api/v1/nothing').status_code == 404
