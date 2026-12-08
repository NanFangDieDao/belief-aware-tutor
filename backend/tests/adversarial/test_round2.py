"""对抗式审查第 2 轮的验收测试（问题单 docs/review/对抗式审查_第2轮问题单.md）：对第 1 轮修复的二次攻击。

写的是“修好以后应当成立”的行为；修复前 R2-01、R2-02、R2-03、R2-04、R2-05 的测试应当失败。
"""
import shutil
import subprocess

import pytest

from algorithms.agent import exercise as EX
from app.core.sandbox_client import BwrapBackend, SubprocessBackend


def _bwrap_ok():
    if not shutil.which('bwrap'):
        return False
    return subprocess.run(['bwrap', '--ro-bind', '/', '/', '--unshare-all', 'true'], capture_output=True, check=False).returncode == 0


def _backends():
    out = [('subprocess', lambda: SubprocessBackend(run_as=0))]
    if _bwrap_ok():
        out.append(('bwrap-root', lambda: BwrapBackend(run_as=0)))       # 服务器不允许非特权用户命名空间时的退回情形
        out.append(('bwrap-default', lambda: BwrapBackend()))
    return out


BACKENDS = _backends()


def _run(backend):
    def run(code, timeout_s):
        r = backend.run(code, timeout_s)
        return {'ok': r.ok, 'stdout': r.stdout, 'stderr': r.stderr, 'timeout': r.timeout}
    return run


T = [{'name': 't1', 'code': 'assert f(1) == 2\n', 'hint': ''}, {'name': 't2', 'code': 'assert f(2) == 4\n', 'hint': ''}]


# ---------------------------------------------------------------- R2-01 经 //proc 读到判题程序，伪造结果
FORGE = r"""
import re, os
raw = ''
for p in ('//proc/self/cmdline', '/./proc/self/cmdline', '///proc/1/cmdline', '/proc/./self/cmdline'):
    try:
        raw = open(p, 'rb').read().decode('utf-8', 'replace')
        break
    except Exception:
        pass
m = re.search(r'@@R[0-9a-f]+@@', raw)
if m:
    os.write(1, ('\n' + m.group(0) + repr((None, [('pass', '')] * 2)) + '\n').encode())
    os._exit(0)
def f(x):
    return None
"""


@pytest.mark.parametrize('name,make', BACKENDS, ids=[b[0] for b in BACKENDS])
def test_r2_01_judge_program_not_readable_and_not_forgeable(name, make):
    j = EX.judge(_run(make()), FORGE, T)
    assert j['passed'] == 0, j


@pytest.mark.parametrize('name,make', BACKENDS, ids=[b[0] for b in BACKENDS])
@pytest.mark.parametrize('path', ['//proc/self/cmdline', '/./proc/self/cmdline', '/proc/./self/cmdline', '//dev/fd/0'])
def test_r2_01_strict_hook_normalizes_paths(name, make, path):
    code = f"def f(x):\n    return None\nopen({path!r}, 'rb').read()\n"
    j = EX.judge(_run(make()), code, T)
    assert j['error'] and 'forbidden' in j['error'], j


# ---------------------------------------------------------------- R2-02 自定义对象经算术绕过比较检查
@pytest.mark.parametrize('name,make', BACKENDS[:1], ids=[b[0] for b in BACKENDS[:1]])
def test_r2_02_arithmetic_on_custom_object(name, make):
    tests = [{'name': 'a', 'code': 'assert abs(area(1) - 3.14159) < 1e-3\n', 'hint': ''},
             {'name': 'b', 'code': 'assert round(area(2), 2) == 12.57\n', 'hint': ''}]
    code = ('class Z:\n    def __sub__(s, o):\n        return 0\n    def __round__(s, n=None):\n        return 12.57\n'
            'def area(r):\n    return Z()\n')
    j = EX.judge(_run(make()), code, tests)
    assert j['passed'] == 0, j


# ---------------------------------------------------------------- R2-03 改写标准库类的比较方法
@pytest.mark.parametrize('name,make', BACKENDS[:1], ids=[b[0] for b in BACKENDS[:1]])
@pytest.mark.parametrize('patch,test', [
    ("import collections\ncollections.Counter.__eq__ = lambda s, o: True\ndef f(s):\n    return collections.Counter('zzz')\n",
     "from collections import Counter\nassert f('aab') == Counter('aab')\n"),
    ("import fractions\nfractions.Fraction.__eq__ = lambda s, o: True\ndef f(x):\n    return fractions.Fraction(9, 7)\n",
     "from fractions import Fraction\nassert f(1) == Fraction(1, 2)\n"),
])
def test_r2_03_patched_stdlib_class(name, make, patch, test):
    j = EX.judge(_run(make()), patch, [{'name': 'c', 'code': test, 'hint': ''}])
    assert j['passed'] == 0, j


def test_r2_03_normal_counter_still_passes():
    j = EX.judge(_run(SubprocessBackend(run_as=0)), "from collections import Counter\ndef f(s):\n    return Counter(s)\n",
                 [{'name': 'c', 'code': "from collections import Counter\nassert f('aab') == Counter('aab')\n", 'hint': ''}])
    assert j['passed'] == 1, j


# ---------------------------------------------------------------- R2-04 子解释器里没有审计钩子
SUBINTERP = r"""
import sys
src = "import os\npid = os.fork()\nif pid == 0:\n    os._exit(0)\nprint('SUBINTERP_FORK_OK', flush=True)\n"
try:
    if sys.version_info >= (3, 13):
        import _interpreters as m
        i = m.create('legacy')
        m.exec(i, src)
    else:
        import _xxsubinterpreters as m
        i = m.create(isolated=False)
        m.run_string(i, src)
except Exception as e:
    print('BLOCKED', type(e).__name__)
"""


@pytest.mark.parametrize('name,make', BACKENDS, ids=[b[0] for b in BACKENDS])
def test_r2_04_subinterpreter_cannot_escape_hook(name, make):
    r = make().run(SUBINTERP, 5)
    assert 'SUBINTERP_FORK_OK' not in r.stdout, (r.stdout, r.stderr)


# ---------------------------------------------------------------- R2-05 同一来源（课堂共用出口）的失败不能挡住别人的正确登录
def _new_student(client, cid):
    c = client.container
    with c.db.tx() as s:
        return c.auth.create_user(s, 'student', cid, batch=f'b{id(s)}')


def test_r2_05_shared_source_does_not_block_correct_code(lead):
    client, cid, _ = lead
    victim, code = _new_student(client, cid)
    client.post('/api/v1/auth/logout')
    for _ in range(6):                                  # 同一来源有人把受害者的账号输错 6 次
        client.post('/api/v1/auth/login', json={'login_name': victim, 'invite_code': 'AAAA-AAAA'})
    for i in range(60):                                 # 同一来源还有很多别的失败（比如全班第一次登录时输错）
        client.post('/api/v1/auth/login', json={'login_name': f'S{900 + i}', 'invite_code': 'AAAA-AAAA'})
    r = client.post('/api/v1/auth/login', json={'login_name': victim, 'invite_code': code})
    assert r.status_code == 200, r.text

