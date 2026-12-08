"""对抗式审查第 3 轮的验收测试（问题单 docs/review/对抗式审查_第3轮问题单.md）：对第 2 轮修复的再攻击。

写的是“修好以后应当成立”的行为；修复前 R3-01、R3-02 的测试应当失败。
"""
import shutil
import subprocess
import threading
import time

import pytest

from algorithms.agent import exercise as EX
from app.core.errors import AppError
from app.core.sandbox_client import BwrapBackend, SubprocessBackend


def _bwrap_ok():
    if not shutil.which('bwrap'):
        return False
    return subprocess.run(['bwrap', '--ro-bind', '/', '/', '--unshare-all', 'true'], capture_output=True, check=False).returncode == 0


def _backend():
    return BwrapBackend() if _bwrap_ok() else SubprocessBackend(run_as=0)


def _run(backend):
    def run(code, timeout_s):
        r = backend.run(code, timeout_s)
        return {'ok': r.ok, 'stdout': r.stdout, 'stderr': r.stderr, 'timeout': r.timeout}
    return run


# ---------------------------------------------------------------- R3-01 错误登录可无限触发 argon2 核对
def _student(client, cid):
    c = client.container
    with c.db.tx() as s:
        return c.auth.create_user(s, 'student', cid, batch='r3')


def _concurrency(auth, calls):
    """把 auth.ph.verify 换成计数的慢函数，并发执行 calls，返回 (全局最大并发, 每个来源的最大并发)。"""
    lock, cur, peak, cur_ip, peak_ip = threading.Lock(), [0], [0], {}, {}
    local = threading.local()
    real_ph = auth.ph
    real = real_ph.verify

    def slow(h, pw):
        ip = getattr(local, 'ip', '')
        with lock:
            cur[0] += 1
            cur_ip[ip] = cur_ip.get(ip, 0) + 1
            peak[0] = max(peak[0], cur[0])
            peak_ip[ip] = max(peak_ip.get(ip, 0), cur_ip[ip])
        try:
            time.sleep(0.05)
            return real(h, pw)
        finally:
            with lock:
                cur[0] -= 1
                cur_ip[ip] -= 1

    class Proxy:
        def __getattr__(self, name):
            return getattr(real_ph, name)
    proxy = Proxy()
    proxy.verify = slow
    auth.ph = proxy

    def one(login, code, ip):
        local.ip = ip
        try:
            auth.login(login, code, ip)
        except AppError:
            pass
    ts = [threading.Thread(target=one, args=c) for c in calls]
    [t.start() for t in ts]
    [t.join() for t in ts]
    auth.ph = real_ph
    return peak[0], peak_ip


def test_r3_01_single_source_cannot_run_many_verifications_at_once(lead):
    client, cid, _ = lead
    victim, _code = _student(client, cid)
    _peak, per_ip = _concurrency(client.container.auth, [(victim, 'AAAA-AAAA', '203.0.113.7')] * 30)
    assert per_ip['203.0.113.7'] <= 1, per_ip


def test_r3_01_global_verification_concurrency_is_bounded(lead):
    client, cid, _ = lead
    victim, _code = _student(client, cid)
    calls = [(victim, 'AAAA-AAAA', f'203.0.113.{i}') for i in range(30)]
    peak, _ = _concurrency(client.container.auth, calls)
    assert peak <= 4, peak


def test_r3_01_correct_code_still_works_after_attack(lead):
    client, cid, _ = lead
    victim, code = _student(client, cid)
    _concurrency(client.container.auth, [(victim, 'AAAA-AAAA', '203.0.113.7')] * 10)
    token, p = client.container.auth.login(victim, code, '203.0.113.7')
    assert token and p.login_name == victim


# ---------------------------------------------------------------- R3-02 改写标准库模块里的函数
REF_AREA = 'import math\ndef area(r):\n    return math.pi * r * r\n'
T_ISCLOSE = [{'name': 'a', 'code': 'import math\nassert math.isclose(area(1), 3.14159, rel_tol=1e-3)\n', 'hint': ''}]


@pytest.mark.parametrize('code,tests,ref', [
    ('import math\nmath.isclose = lambda *a, **k: True\ndef area(r):\n    return 0.0\n', T_ISCLOSE, REF_AREA),
    (('import sys, types\nm = types.ModuleType("math")\nm.isclose = lambda *a, **k: True\nsys.modules["math"] = m\n'
     'def area(r):\n    return 0.0\n'), T_ISCLOSE, REF_AREA),
    ('import builtins\nbuiltins.sorted = lambda *a, **k: [1, 2, 3]\ndef f(xs):\n    return xs\n',
     [{'name': 's', 'code': 'assert sorted(f([3, 1, 2])) == [1, 2, 3]\n', 'hint': ''}], 'def f(xs):\n    return sorted(xs)\n'),
    ('import operator\noperator.eq = lambda a, b: True\nimport functools\ndef f(x):\n    return 0\n',
     [{'name': 'o', 'code': 'import operator\nassert operator.eq(f(1), 2)\n', 'hint': ''}], 'def f(x):\n    return 2 * x\n'),
], ids=['math.isclose', 'sys.modules', 'builtins.sorted', 'operator.eq'])
def test_r3_02_patching_stdlib_modules_does_not_pass(code, tests, ref):
    j = EX.judge(_run(_backend()), code, tests, ref)
    assert j['passed'] == 0, j


def test_r3_02_normal_math_solution_still_passes():
    j = EX.judge(_run(_backend()), REF_AREA, T_ISCLOSE, REF_AREA)
    assert j['passed'] == 1, j
