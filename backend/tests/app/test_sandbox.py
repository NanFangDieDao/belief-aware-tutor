"""沙箱（DOC-04 2.2；TC-016、TC-017、TC-018、TC-019、TC-021）。bubblewrap 不可用的机器上跳过隔离相关用例。"""
import os
import shutil
import subprocess
import threading
import time

import pytest

from app.core.errors import AppError
from app.core.sandbox_client import BwrapBackend, RunResult, SandboxClient, SelfTestReport, SubprocessBackend
from app.core.settings import BACKEND


def _bwrap_ok():
    if not shutil.which('bwrap'):
        return False
    return subprocess.run(['bwrap', '--ro-bind', '/', '/', '--unshare-all', 'true'], capture_output=True, check=False).returncode == 0


needs_bwrap = pytest.mark.skipif(not _bwrap_ok(), reason='本机没有可用的 bubblewrap')


@pytest.fixture(scope='module')
def sbx():
    c = SandboxClient(BwrapBackend())
    c.report = SelfTestReport(True, {}, 'bwrap')
    return c


@needs_bwrap
def test_stdout_stderr_and_truncation(sbx):
    r = sbx.run("print('hi')\nimport sys\nprint('e', file=sys.stderr)")
    assert r.ok and r.stdout == 'hi\n' and r.stderr == 'e\n' and r.limited is None and r.elapsed_ms > 0 and not r.truncated
    r = sbx.run("print('x' * 5000, end='')")
    assert r.stdout == 'x' * 2000 and r.truncated                         # UX-06：界面据此提示只显示了末尾
    r = sbx.run("print('中' * 2000, end='')")
    assert r.stdout == '中' * 2000 and not r.truncated
    r = sbx.run("x = [1]\nx[3]")
    assert not r.ok and 'IndexError' in r.stderr and 'line 2' in r.stderr and 'x[3]' in r.stderr
    assert r.frozen_dict('c') == {'code': 'c', 'ok': False, 'stdout': '', 'stderr': r.stderr, 'timeout': False}


@needs_bwrap
def test_limits(sbx):
    r = sbx.run('while True:\n    pass', timeout_s=2)
    assert r.timeout and r.limited == 'timeout' and r.stderr == '超时（2 秒）' and r.stdout == ''
    assert sbx.run('x = bytearray(2 << 30)').limited == 'memory'
    assert sbx.run("import sys\nwhile True:\n    sys.stdout.write('y' * 65536)").limited == 'output'


@needs_bwrap
def test_isolation(sbx):
    r = sbx.run("import socket\nsocket.create_connection(('1.1.1.1', 53), timeout=2)")
    assert not r.ok
    r = sbx.run(f"open({os.path.join(BACKEND, 'pyproject.toml')!r}).read()")
    assert not r.ok and 'FileNotFoundError' in r.stderr
    r = sbx.run("open('/usr/probe', 'w')")
    assert not r.ok
    r = sbx.run("import os\nos.listdir('/root')")
    assert not r.ok
    for code in ("import subprocess\nsubprocess.run(['echo', 'x'])", "import os\nos.system('echo x')", "import os\nos.fork()",
                 "import ctypes\nctypes.CDLL(None)"):
        r = sbx.run(code)
        assert not r.ok and r.limited == 'forbidden', code
    r = sbx.run("open('a.txt', 'w').write('ok')\nprint(open('a.txt').read())")       # 工作目录可写
    assert r.ok and r.stdout == 'ok\n'


@needs_bwrap
def test_self_test_bwrap_passes():
    c = SandboxClient(BwrapBackend())
    rep = c.self_test(BACKEND)
    assert rep.ok, rep.checks


def test_self_test_subprocess_backend_fails():
    c = SandboxClient(SubprocessBackend())
    rep = c.self_test(BACKEND)
    assert not rep.ok and not rep.checks['read_project']
    with pytest.raises(AppError) as ei:
        c.run('print(1)')
    assert ei.value.code == 'E_SANDBOX_UNAVAILABLE'


def test_queue_timeout_returns_busy():
    class Slow:
        name = 'slow'

        def run(self, code, t):
            time.sleep(0.5)
            return RunResult(True, '', '', False, 500)
    c = SandboxClient(Slow(), concurrency=2, queue_timeout_s=0.1)
    c.report = SelfTestReport(True, {}, 'slow')
    errs = []

    def go():
        try:
            c.run('x')
        except AppError as e:
            errs.append(e.code)
    ts = [threading.Thread(target=go) for _ in range(3)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert errs == ['E_SANDBOX_BUSY']
