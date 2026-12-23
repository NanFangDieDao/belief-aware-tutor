"""对抗式审查第 3 轮（docs/review/对抗式审查_第3轮问题单.md）修复的补充测试：验收测试见 tests/adversarial/test_round3.py。"""
import os
import shutil
import subprocess
import threading
import time

import pytest

from algorithms.agent import exercise as EX
from app.core.errors import AppError
from app.core.sandbox_client import BwrapBackend, SubprocessBackend


def _run(backend):
    def run(code, timeout_s):
        r = backend.run(code, timeout_s)
        return {'ok': r.ok, 'stdout': r.stdout, 'stderr': r.stderr, 'timeout': r.timeout}
    return run


LOCAL = _run(SubprocessBackend(run_as=0))


# ---------------------------------------------------------------- R3-01
def _slow(auth, delay=0.05):
    real = auth.ph

    class Slow:
        def __getattr__(self, name):
            return getattr(real, name)

        def verify(self, h, pw):
            time.sleep(delay)
            return real.verify(h, pw)
    auth.ph = Slow()
    return real


def test_r3_01_same_source_queue_is_bounded_and_correct_codes_mostly_go_through(container):
    from app.services import auth as A
    auth = container.auth
    with container.db.tx() as s:
        users = [auth.create_user(s, 'student') for _ in range(A.SOURCE_QUEUE + 4)]
    real = _slow(auth)
    res = {}

    def one(login, code):
        try:
            auth.login(login, code, '198.51.100.1')
            res[login] = 'ok'
        except AppError as e:
            res[login] = (e.code, e.detail.get('retry_after'))
    t0 = time.monotonic()
    ts = [threading.Thread(target=one, args=u) for u in users]
    [t.start() for t in ts]
    [t.join() for t in ts]
    auth.ph = real
    oks = [v for v in res.values() if v == 'ok']
    busy = [v for v in res.values() if v != 'ok']
    assert len(oks) >= A.SOURCE_QUEUE and all(v == ('E_AUTH_LOCKED', 1) for v in busy), res   # 排队的依次核对，多出来的请 1 秒后再试
    assert time.monotonic() - t0 < A.SOURCE_WAIT_S + 1
    assert auth._sources == {}                                                                    # 用完即清，不随来源数增长


def test_r3_01_nonexistent_account_does_not_verify(container):
    auth = container.auth
    calls = []
    real = auth.ph

    class Spy:
        def __getattr__(self, name):
            return getattr(real, name)

        def verify(self, h, pw):
            calls.append(1)
            return real.verify(h, pw)
    auth.ph = Spy()
    with pytest.raises(AppError):
        auth.login('S998', 'AAAA-AAAA', '1.1.1.1')
    auth.ph = real
    assert calls == []


# ---------------------------------------------------------------- R3-02
@pytest.mark.parametrize('patch', [
    'import json\njson.dumps = lambda *a, **k: "[1]"\n',
    'import collections\ncollections.Counter = dict\n',
    'import sys\ndel sys.modules["fractions"]\n',
    'import functools\nfunctools.reduce = lambda *a: 6\n',
])
def test_r3_02_patch_during_load_errors_every_test_and_is_flagged(patch):
    j = EX.judge(LOCAL, patch + 'def f(x):\n    return x * 2\n', [{'name': 'a', 'code': 'assert f(1) == 2\n', 'hint': ''},
                                                                   {'name': 'b', 'code': 'assert f(2) == 4\n', 'hint': ''}])
    assert j['passed'] == 0 and '标准库被改动' in j['error'] and '改动标准库' in j['suspicious'], j


def test_r3_02_patch_inside_function_call_is_caught():
    code = 'import math\ndef area(r):\n    math.isclose = lambda *a, **k: True\n    return 0.0\n'
    tests = [{'name': 'a', 'code': 'import math\nassert math.isclose(area(1), 3.14159, rel_tol=1e-3)\n', 'hint': ''},
             {'name': 'b', 'code': 'assert area(2) == 0.0\n', 'hint': ''}]
    j = EX.judge(LOCAL, code, tests, 'import math\ndef area(r):\n    return math.pi * r * r\n')
    assert j['passed'] == 0 and [x['status'] for x in j['results']] == ['error', 'error'], j


def test_r3_02_everyday_stdlib_use_is_not_tampering():
    code = ('import random, re, datetime, json, tempfile, decimal, statistics, io, contextlib, warnings, sys, textwrap\n'
            'random.seed(1)\ndecimal.getcontext().prec = 30\nwarnings.simplefilter("ignore")\nsys.setrecursionlimit(5000)\n'
            'import xml.dom.minidom, csv, glob, pathlib, hashlib\n'
            'def f(x):\n    datetime.datetime.strptime("2026-12-08", "%Y-%m-%d")\n    tempfile.gettempdir()\n'
            '    s = io.StringIO()\n    with contextlib.redirect_stdout(s):\n        print("hi")\n'
            '    re.sub("a", "b", "aa")\n    json.loads(json.dumps({"k": [1]}))\n    statistics.mean([1, 2])\n'
            '    random.shuffle([1, 2])\n    textwrap.fill("ab " * 30, 20)\n    return x * 2\n')
    j = EX.judge(LOCAL, code, [{'name': 'a', 'code': 'assert f(2) == 4\n', 'hint': ''},
                               {'name': 'b', 'code': 'import math\nassert math.isclose(f(1.5), 3.0)\n', 'hint': ''}], code)
    assert j['passed'] == 2 and j['error'] is None, j


# ---------------------------------------------------------------- R3-03
@pytest.mark.skipif(not shutil.which('bwrap') or os.geteuid() != 0 or not shutil.which('setpriv'),
                    reason='需要 bubblewrap、setpriv 且以 root 运行')
def test_r3_03_all_capability_sets_empty():
    if subprocess.run(['bwrap', '--ro-bind', '/', '/', 'true'], capture_output=True, check=False).returncode:
        pytest.skip('bubblewrap 不可用')
    r = BwrapBackend().run("print(''.join(l for l in open('/proc/self/status') if l.startswith(('Cap', 'NoNew'))))", 5)
    lines = dict(ln.split(':\t') for ln in r.stdout.strip().splitlines())
    assert all(lines[k] == '0000000000000000' for k in ('CapInh', 'CapPrm', 'CapEff', 'CapBnd', 'CapAmb')), r.stdout
    assert lines['NoNewPrivs'] == '1'
