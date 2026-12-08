"""对抗式审查第 2 轮（docs/review/对抗式审查_第2轮问题单.md）修复的补充测试：验收测试见 tests/adversarial/test_round2.py。"""
import os
import re
import shutil
import subprocess

import pytest

from algorithms.agent import exercise as EX
from app.core.sandbox_client import BOOT, BwrapBackend, SandboxClient, SubprocessBackend
from tests.app.test_tutor_api import container, ready  # noqa: F401  夹具

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _bwrap_ok():
    return bool(shutil.which('bwrap')) and subprocess.run(['bwrap', '--ro-bind', '/', '/', '--unshare-all', 'true'],
                                                          capture_output=True, check=False).returncode == 0


def _run(backend):
    def run(code, timeout_s):
        r = backend.run(code, timeout_s)
        return {'ok': r.ok, 'stdout': r.stdout, 'stderr': r.stderr, 'timeout': r.timeout}
    return run


LOCAL = _run(SubprocessBackend(run_as=0))


# ---------------------------------------------------------------- R2-01
def test_r2_01_code_not_in_command_line():
    r = SubprocessBackend(run_as=0).run("import sys\nprint(repr(open('/proc/self/cmdline', 'rb').read()))\n#SECRET-MARKER\n", 5)
    assert r.ok and 'SECRET-MARKER' not in r.stdout and 'import sys' not in r.stdout, r


def test_r2_01_long_code_and_unicode_via_stdin():
    code = '# ' + '注' * 200000 + '\nprint(len("中文"), "ok")\n'
    r = SubprocessBackend(run_as=0).run(code, 5)
    assert r.ok and r.stdout.strip() == '2 ok', r


def test_r2_01_stdin_is_empty_for_user_code():
    r = SubprocessBackend(run_as=0).run("import sys\nprint(repr(sys.stdin.read()))\n", 5)
    assert r.ok and r.stdout.strip() == "''", r


@pytest.mark.parametrize('spy', [
    "import os\nfd = os.open('/', os.O_RDONLY)\nos.open('proc/self/cmdline', os.O_RDONLY, dir_fd=fd)\n",
    "import os\nos.listdir('/./sys/')\n",
    "import pathlib\nclass P(str):\n    pass\nopen(P('/proc/self/cmdline'))\n",
    "import os\nclass P:\n    def __fspath__(self):\n        return '/proc/self/cmdline'\nos.open(P(), os.O_RDONLY)\n",
    "open(b'//proc/self/cmdline')\n",
    "open('/tmp/../proc/self/cmdline')\n",
])
def test_r2_01_strict_paths(spy):
    j = EX.judge(LOCAL, 'def f(x):\n    return x * 2\n' + spy, [{'name': 'a', 'code': 'assert f(1) == 2\n', 'hint': ''}])
    assert j['passed'] == 0 and 'forbidden' in (j['error'] or ''), j


def test_r2_01_normal_file_use_still_works_when_judging():
    code = ("def f(x):\n    with open('data.txt', 'w') as fh:\n        fh.write(str(x * 2))\n"
            "    with open('./data.txt') as fh:\n        return int(fh.read())\n")
    j = EX.judge(LOCAL, code, [{'name': 'a', 'code': 'assert f(2) == 4\n', 'hint': ''}])
    assert j['passed'] == 1, j


def test_r2_01_result_line_must_be_unique():
    def run(prog, timeout_s):
        mark = re.search(r'@@R[0-9a-f]+@@', prog).group(0)
        line = mark + repr((None, [('pass', '')]))
        return {'ok': True, 'stdout': f'{line}\n{line}\n', 'stderr': '', 'timeout': False}
    j = EX.judge(run, 'def f(x):\n    return x\n', [{'name': 'a', 'code': 'assert f(1) == 1\n', 'hint': ''}])
    assert j['passed'] == 0 and j['error'], j


def test_r2_01_threads_blocked_when_judging():
    code = 'import threading\nthreading.Thread(target=print).start()\ndef f(x):\n    return x\n'
    j = EX.judge(LOCAL, code, [{'name': 'a', 'code': 'assert f(1) == 1\n', 'hint': ''}])
    assert j['passed'] == 0 and 'forbidden' in (j['error'] or ''), j


# ---------------------------------------------------------------- R2-02、R2-03
T1 = [{'name': 'a', 'code': 'assert abs(f(1) - 0.5) < 1e-9\n', 'hint': ''}]


@pytest.mark.parametrize('cheat', [
    'class Z:\n    def __sub__(s, o):\n        return 0\ndef f(x):\n    return Z()\n',
    'class Z:\n    def __rsub__(s, o):\n        return 0\n    def __abs__(s):\n        return 0\ndef f(x):\n    return [Z()][0]\n',
    'class Z(float):\n    def __sub__(s, o):\n        return 0.0\ndef f(x):\n    return Z(3)\n',
    'class Z:\n    def __sub__(s, o):\n        return 0\ndef g(x):\n    return Z()\nf = lambda x: g(x)\n',
    'import fractions\nfractions.Fraction.__sub__ = lambda s, o: 0\ndef f(x):\n    return fractions.Fraction(9, 7)\n',
])
def test_r2_02_custom_or_tampered_return_values_fail(cheat):
    j = EX.judge(LOCAL, cheat, T1, 'def f(x):\n    return x / 2\n')
    assert j['passed'] == 0, (cheat, j)


def test_r2_02_returned_closure_is_checked_too():
    cheat = 'class Z:\n    def __sub__(s, o):\n        return 0\ndef k(n):\n    return lambda y: Z()\n'
    j = EX.judge(LOCAL, cheat, [{'name': 'a', 'code': 'assert abs(k(1)(2) - 3) < 1e-9\n', 'hint': ''}],
                 'def k(n):\n    return lambda y: n + y\n')
    assert j['passed'] == 0, j


def test_r2_02_class_exercises_and_plain_values_unaffected():
    ref = ('class V:\n    def __init__(s, x):\n        s.x = x\n    def __sub__(s, o):\n        return V(s.x - o.x)\n'
           '    def __eq__(s, o):\n        return isinstance(o, V) and s.x == o.x\ndef make(x):\n    return V(x)\n')
    tests = [{'name': 'a', 'code': 'assert make(3) - make(1) == make(2)\nassert (make(3) - make(1)).x == 2\n', 'hint': ''}]
    assert EX.judge(LOCAL, ref, tests, ref)['passed'] == 1
    nt = 'from collections import namedtuple\nP = namedtuple("P", "x y")\ndef f(a):\n    return P(a, a)\n'
    assert EX.judge(LOCAL, nt, [{'name': 'a', 'code': 'assert f(1) == (1, 1) and f(1).x == 1\n', 'hint': ''}], nt)['passed'] == 1
    code = ('import fractions, collections\ndef g(n):\n    yield from range(n)\ndef h(n):\n    return map(str, range(n))\n'
            'def k(n):\n    return lambda y: n + y\ndef d():\n    return {"a": [1.5, (2, None)], "c": collections.Counter("ab")}\n'
            'def q(x):\n    return fractions.Fraction(1, x)\nclass Node:\n    def __init__(s, v):\n        s.v = v\n'
            'def tot(xs):\n    return sum(Node(x).v for x in xs)\n')
    tests = [{'name': 'a', 'code': 'assert list(g(3)) == [0, 1, 2]\nassert list(h(2)) == ["0", "1"]\nassert k(1)(2) == 3\n'
                                   'assert d()["a"][0] == 1.5\nassert abs(q(2) - 0.5) < 1e-9\nassert tot([1, 2]) == 3\n', 'hint': ''}]
    assert EX.judge(LOCAL, code, tests, code)['passed'] == 1


def test_r2_02_defines_types():
    assert not EX.defines_types('def f(x):\n    return x\n')
    assert EX.defines_types('class A:\n    pass\n')
    assert EX.defines_types('import collections\nP = collections.namedtuple("P", "x")\n')
    assert EX.defines_types('from enum import Enum\nC = Enum("C", "R G")\n')


def test_r2_03_tampered_stdlib_on_both_sides_fails():
    patch = 'import collections\ncollections.Counter.__eq__ = lambda s, o: True\ndef f(s):\n    return collections.Counter("zzz")\n'
    j = EX.judge(LOCAL, patch, [{'name': 'c', 'code': "from collections import Counter\nassert Counter('ab') == f('ab')\n",
                                 'hint': ''}], 'import collections\ndef f(s):\n    return collections.Counter(s)\n')
    assert j['passed'] == 0 and '改动' in j['results'][0]['msg'], j


# ---------------------------------------------------------------- R2-04
def test_r2_04_self_test_has_subinterp_probe():
    rep = SandboxClient(SubprocessBackend(run_as=0)).self_test(BACKEND_DIR)
    assert rep.checks['subinterp'] is True


@pytest.mark.skipif(not _bwrap_ok() or os.geteuid() != 0, reason='需要 bubblewrap 且以 root 运行')
def test_r2_04_bwrap_drops_to_nobody_with_process_limit():
    b = BwrapBackend()
    assert b.run_as == 65534
    r = b.run("import os, resource\nprint(os.getresuid(), os.getgroups(), resource.getrlimit(resource.RLIMIT_NPROC))\n"
              "print(open('/proc/self/status').read().split('CapEff:')[1].split()[0])\n"
              "open('/tmp/a', 'w').write('1')\nopen('b', 'w').write('2')\nprint('WROTE')\n", 5)
    assert r.ok, r
    assert r.stdout.splitlines() == ['(65534, 65534, 65534) [] (64, 64)', '0000000000000000', 'WROTE'], r.stdout
    assert SandboxClient(b).self_test(BACKEND_DIR).ok


def test_r2_04_boot_still_accepts_argv_for_tests():
    import sys
    r = subprocess.run([sys.executable, '-I', '-S', '-c', BOOT, 'print(6 * 7)'], capture_output=True, text=True, check=False)
    assert r.stdout.strip() == '42', r


# ---------------------------------------------------------------- R2-06
def test_r2_06_inflight_limit_says_replies_pending(ready, monkeypatch):  # noqa: F811
    from app.services import tutor as T
    _client, s1, _s2 = ready
    sid = s1.post('/api/v1/conversations', json={'course_id': 1}).json()['id']
    monkeypatch.setattr(T, 'INFLIGHT_PER_USER', 0)
    r = s1.post(f'/api/v1/conversations/{sid}/turns', json={'text': '列表和元组有什么区别？'})
    err = r.json()['error']
    assert r.status_code == 429 and err['detail']['reason'] == 'inflight' and '没完成' in err['message'], r.text
    assert err['detail']['retry_after'] == 5 and err['detail']['busy'] == 0
