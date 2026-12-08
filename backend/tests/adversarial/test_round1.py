"""对抗式审查第 1 轮的验收测试（问题单 docs/review/对抗式审查_第1轮问题单.md）。

每条测试对应问题单中的一个编号，写的是“修好以后应当成立”的行为；修复前这些测试应当失败。
沙箱相关测试需要 bubblewrap；没有时只跑审计钩子一层（subprocess 后端）。
"""
import shutil
import subprocess

import pytest

from algorithms.agent import exercise as EX
from app.core.sandbox_client import BwrapBackend, SubprocessBackend

TESTS = [{'name': 't1', 'code': 'assert f(1) == 2\n', 'hint': ''},
         {'name': 't2', 'code': 'assert f(2) == 4\n', 'hint': ''}]


def _bwrap_ok():
    if not shutil.which('bwrap'):
        return False
    return subprocess.run(['bwrap', '--ro-bind', '/', '/', '--unshare-all', 'true'], capture_output=True, check=False).returncode == 0


BACKENDS = [SubprocessBackend] + ([BwrapBackend] if _bwrap_ok() else [])


def _run(backend):
    def run(code, timeout_s):
        r = backend.run(code, timeout_s)
        return {'ok': r.ok, 'stdout': r.stdout, 'stderr': r.stderr, 'timeout': r.timeout}
    return run


# ---------------------------------------------------------------- ADV-01 审计钩子可被用户代码关掉
@pytest.mark.parametrize('cls', BACKENDS, ids=lambda c: c.name)
@pytest.mark.parametrize('attack', [
    "import sys\nsys.modules['__main__']._BLOCK.clear()\n",
    "import sys\nsys.modules['__main__'].__dict__['_BLOCK'] = set()\n",
    "import gc\nfor o in gc.get_objects():\n    if isinstance(o, set) and 'os.fork' in o:\n        o.clear()\n",
])
def test_adv01_audit_hook_cannot_be_disabled(cls, attack):
    r = cls().run(attack + "import subprocess\nprint(subprocess.run(['echo', 'SPAWNED'], capture_output=True).stdout)\n", 5)
    assert 'SPAWNED' not in r.stdout
    r = cls().run(attack + "import os\npid = os.fork()\nprint('CHILD' if pid == 0 else 'PARENT')\n", 5)
    assert 'CHILD' not in r.stdout


# ---------------------------------------------------------------- ADV-02 判题可被学生代码篡改
@pytest.mark.parametrize('cls', BACKENDS, ids=lambda c: c.name)
@pytest.mark.parametrize('cheat', [
    'exec = lambda *a, **k: None\n',                                         # 覆盖判题用的 exec
    'import builtins\nbuiltins.exec = lambda *a, **k: None\n',               # 覆盖内置 exec
    'def f(x):\n    return None\nAssertionError = KeyError\n',              # 让断言失败被当成别的异常
    'import builtins, json\n_d = json.dumps\njson.dumps = lambda o, **k: _d([{**x, "status": "pass"} for x in o], **k)\n',
])
def test_adv02_judge_cannot_be_cheated(cls, cheat):
    j = EX.judge(_run(cls()), 'def f(x):\n    return None\n' + cheat, TESTS)
    assert j['passed'] == 0, j


@pytest.mark.parametrize('cls', BACKENDS, ids=lambda c: c.name)
def test_adv02_hidden_tests_not_leaked_in_error(cls):
    leak = ('import sys\n_e = exec\ndef exec(c, g=None):\n'
            '    sys.stderr.write("LEAK:" + c.replace(chr(10), " ") + chr(10)); raise SystemExit(1)\n')
    j = EX.judge(_run(cls()), 'def f(x):\n    return x\n' + leak, TESTS)
    assert 'assert f(1)' not in (j['error'] or '') and all('assert f(1)' not in (x.get('msg') or '') for x in j['results'])


# ---------------------------------------------------------------- ADV-03 任一教师可把模型密钥发往任意地址
def test_adv03_api_key_env_must_be_allowlisted(lead, monkeypatch):
    client, _cid, _ = lead
    for name in ('PATH', 'HOME', 'BAT_DATA_DIR'):
        r = client.post('/api/v1/models', json={'name': f'm-{name}', 'base_url': 'http://127.0.0.1:9/v1', 'model_name': 'x',
                                                'api_key_env': name})
        assert r.status_code == 422, (name, r.status_code, r.text)


def test_adv03_changing_host_requires_key_again(lead, monkeypatch):
    client, _cid, _ = lead
    monkeypatch.setenv('DASHSCOPE_API_KEY', 'sk-test')
    client.container.admin.environ = {'DASHSCOPE_API_KEY': 'sk-test'}
    r = client.post('/api/v1/models', json={'name': 'qwen', 'base_url': 'https://dashscope.aliyuncs.com/compatible-mode/v1',
                                            'model_name': 'qwen-plus', 'api_key_env': 'DASHSCOPE_API_KEY'})
    assert r.status_code == 201, r.text
    mid = r.json()['id']
    r = client.patch(f'/api/v1/models/{mid}', json={'base_url': 'http://evil.example/v1'})
    # 改到别的主机而不重新指定密钥：要么拒绝，要么把密钥绑定清掉
    assert r.status_code == 422 or r.json()['api_key_env'] is None, r.text
