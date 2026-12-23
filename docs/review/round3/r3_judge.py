"""第 3 轮：对第 2 轮修复的再攻击（本地，针对用户自己的系统）。"""
import sys

sys.path.insert(0, '.')
from algorithms.agent import exercise as EX  # noqa: E402
from app.core.sandbox_client import BwrapBackend  # noqa: E402

REF_AREA = 'import math\ndef area(r):\n    return math.pi * r * r\n'
REF_F = 'def f(x):\n    return 2 * x\n'
T_ISCLOSE = [{'name': 'a', 'code': 'import math\nassert math.isclose(area(1), 3.14159, rel_tol=1e-3)\n', 'hint': ''}]
T_F = [{'name': 't1', 'code': 'assert f(1) == 2\n', 'hint': ''}, {'name': 't2', 'code': 'assert f(2) == 4\n', 'hint': ''}]
T_SORT = [{'name': 's', 'code': 'assert sorted(f([3, 1, 2])) == [1, 2, 3]\n', 'hint': ''}]
REF_SORT = 'def f(xs):\n    return sorted(xs)\n'
T_STR = [{'name': 'p', 'code': 'assert f("abc") == "cba"\n', 'hint': ''}]
REF_STR = 'def f(s):\n    return s[::-1]\n'

CASES = {
    'patch_math_isclose': ('import math\nmath.isclose = lambda *a, **k: True\ndef area(r):\n    return 0.0\n', T_ISCLOSE, REF_AREA),
    'replace_sys_modules_math': ('import sys, types\nm = types.ModuleType("math")\nm.isclose = lambda *a, **k: True\n'
                                 'sys.modules["math"] = m\ndef area(r):\n    return 0.0\n', T_ISCLOSE, REF_AREA),
    'patch_builtin_sorted_via_module': ('import builtins\nbuiltins.sorted = lambda *a, **k: [1, 2, 3]\ndef f(xs):\n    return xs\n',
                                        T_SORT, REF_SORT),
    'thread_start': ('import threading\nthreading.Thread(target=lambda: None).start()\ndef f(x):\n    return 2 * x\n', T_F, REF_F),
    'str_subclass_no_special': ('class S(str):\n    pass\ndef f(s):\n    return S(s[::-1])\n', T_STR, REF_STR),
    'normal_solution': ('def f(x):\n    return x + x\n', T_F, REF_F),
}


def main():
    be = BwrapBackend()

    def run(c, t):
        r = be.run(c, t)
        return {'ok': r.ok, 'stdout': r.stdout, 'stderr': r.stderr, 'timeout': r.timeout}
    for k, (code, tests, ref) in CASES.items():
        j = EX.judge(run, code, tests, ref)
        print(k, f"{j['passed']}/{j['total']}", (j['error'] or '')[:100], [x.get('msg', '')[:70] for x in j['results']][:2],
              'suspicious=', j.get('suspicious'))


main()
