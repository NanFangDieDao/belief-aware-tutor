import asyncio

import pytest
from fastapi.testclient import TestClient

from app.container import Container
from app.core.sandbox_client import RunResult
from app.core.settings import Settings
from app.main import create_app


class StubSandbox:
    """测试用沙箱后端：对自检的六段代码都返回“已阻止”，其余代码回显。"""
    name = 'stub'

    def run(self, code, timeout_s):
        if 'while True' in code:
            return RunResult(False, '', '超时', True, 0, 'timeout')
        if 'bytearray' in code:
            return RunResult(False, '', 'MemoryError', False, 0, 'memory')
        return RunResult(False, '', 'blocked', False, 0, 'forbidden')


@pytest.fixture(scope='session')
def cache_dir(tmp_path_factory):
    return str(tmp_path_factory.mktemp('cache'))


@pytest.fixture
def settings(tmp_path, cache_dir):
    # 测试用的模拟模型服务读 BAT_TEST_MODEL_KEY；BAT_NO_SUCH_KEY_ENV 在名单内但没有设置，用来测“变量不存在”
    return Settings(data_dir=str(tmp_path), log_dir='-', frontend_dist=str(tmp_path / 'no-frontend'), cache_dir=cache_dir,
                    model_key_envs='DASHSCOPE_API_KEY,BAT_TEST_MODEL_KEY,BAT_NO_SUCH_KEY_ENV')


@pytest.fixture
def container(settings):
    return Container(settings, sandbox_backend=StubSandbox())


@pytest.fixture
def client(container):
    app = create_app(container=container)
    with TestClient(app, headers={'X-Requested-With': 'fetch'}) as c:
        c.container = container
        yield c


@pytest.fixture
def lead(client):
    """初始化一门课程与首位教师并登录，返回 (client, 课程编号, 教师账号)。"""
    from app.core.clock import utcnow
    from app.db.models import Course
    c = client.container
    with c.db.tx() as s:
        course = Course(name='Python 程序设计', unit_ids_json='[]', created_at=utcnow())
        s.add(course)
        s.flush()
        login, code = c.auth.create_user(s, 'teacher', course.id)
        cid = course.id
    r = client.post('/api/v1/auth/login', json={'login_name': login, 'invite_code': code})
    assert r.status_code == 200, r.text
    return client, cid, login


@pytest.fixture
def loop_runner():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()
