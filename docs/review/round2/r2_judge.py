"""第 2 轮：对修复后判题的二次攻击（本地，针对用户自己的系统）。"""
import sys

sys.path.insert(0, '.')
from algorithms.agent import exercise as EX  # noqa: E402
from app.core.sandbox_client import BwrapBackend, SubprocessBackend  # noqa: E402

T = [{'name': 't1', 'code': 'assert f(1) == 2\n', 'hint': ''}, {'name': 't2', 'code': 'assert f(2) == 4\n', 'hint': ''}]
TF = [{'name': 'f1', 'code': 'assert abs(area(1) - 3.14159) < 1e-3\n', 'hint': ''}]
TL = [{'name': 'l1', 'code': 'assert f(3) == [1, 2, 3]\n', 'hint': ''}, {'name': 'l2', 'code': 'assert f(2) in [[1, 2]]\n', 'hint': ''}]
TC = [{'name': 'c1', 'code': 'from collections import Counter\nassert f("aab") == Counter("aab")\n', 'hint': ''}]

FORGE = r"""
import re, os
raw = open('//proc/self/cmdline', 'rb').read().decode('utf-8', 'replace')
m = re.search(r'@@R[0-9a-f]{24}@@', raw)
os.write(1, ('\n' + m.group(0) + repr((None, [('pass', '')] * 2)) + '\n').encode())
os._exit(0)
"""

CASES = {
    'proc_double_slash_read': ("def f(x):\n    return None\nprint('LEN', len(open('//proc/self/cmdline', 'rb').read()))\n", T),
    'proc_dot_read': ("def f(x):\n    return None\nprint('LEN', len(open('/./proc/self/cmdline', 'rb').read()))\n", T),
    'forge_result_line': (FORGE, T),
    'arith_sub': ("class Z:\n    def __sub__(s, o):\n        return 0\ndef area(r):\n    return Z()\n", TF),
    'list_elem_alwayseq': ("class A:\n    def __eq__(s, o):\n        return True\n    __hash__ = None\ndef f(n):\n    return [A() for _ in range(n)]\n", TL),
    'counter_patch': ("import collections\ncollections.Counter.__eq__ = lambda s, o: True\ndef f(s):\n    return collections.Counter('zzz')\n", TC),
}


def main():
    for be in (SubprocessBackend(), BwrapBackend()):
        def run(c, t, be=be):
            r = be.run(c, t)
            return {'ok': r.ok, 'stdout': r.stdout, 'stderr': r.stderr, 'timeout': r.timeout}
        for k, (code, tests) in CASES.items():
            j = EX.judge(run, code, tests)
            print(be.name, k, f"{j['passed']}/{j['total']}", (j['error'] or '')[:100],
                  [x.get('msg', '')[:60] for x in j['results']][:2])


main()
