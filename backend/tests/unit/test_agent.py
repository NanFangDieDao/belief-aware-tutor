"""辅导智能体外层的纯函数部分（DOC-04 3.7、3.9、3.10；变更 C-017）：检查范围增减、知识点激活、引用后处理、判题。"""
import json
import subprocess
import sys

import pytest

from algorithms.adapters import fg_step
from algorithms.agent import context as CTX
from algorithms.agent import exercise as EX
from algorithms.agent import plan as PL
from algorithms.agent import scope as SC
from algorithms.fieldguard.pipeline import FieldGuard
from app.core.settings import Settings
from app.services.kb import KbService


@pytest.fixture(scope='module')
def fg(tmp_path_factory):
    kb = KbService(Settings().kb_dir, str(tmp_path_factory.mktemp('kbcache')))
    cfg = {'model_id': 0, 'name': 'x', 'base_url': 'http://127.0.0.1:9/v1', 'model': 'x', 'api_key_env': None,
           'temperature': 0, 'max_tokens': 16, 'extra_body': {}, 'system_prompt_suffix': ''}
    return FieldGuard(kb.fg_cfg, {**cfg, 'purpose': 'tutor'}, {**cfg, 'purpose': 'review'}, kb.rt, kb.prep, kb.grounder,
                      kb.system_prompt)


# ---------------------------------------------------------------- 检查范围增减
def test_extend_scope_add_matches_new_session(fg):
    """从空范围逐个并入，与一开始就以这些单元建会话得到的说法、误解、已核实事实相同。"""
    st = fg_step.new_session(fg, [])
    fg_step.extend_scope(fg, st, add=['DF'])
    fg_step.extend_scope(fg, st, add=['IS'])
    ref = fg_step.new_session(fg, ['DF', 'IS'])
    assert (st.units, st.unit_nodes, st.unit_mus) == (ref.units, ref.unit_nodes, ref.unit_mus)
    assert [(v, s) for _f, v, s in st.facts] == [(v, s) for _f, v, s in ref.facts]
    assert [f for f, _v, _s in st.facts] == [f'F{i}' for i in range(1, len(st.facts) + 1)]


def test_extend_scope_drop_archives_and_restores(fg):
    st = fg_step.new_session(fg, ['DF', 'IS'])
    df_node, df_mu = fg.rt['unit_nodes']['DF'][0], next(m for m in st.unit_mus if m.startswith('M-DF'))
    st.field['c'][df_node] = -0.5
    st.field['ledger'][df_node] = [{'turn': 1, 'stance': -0.5}]
    st.field['s'][df_mu] = 0.65
    fg_step.extend_scope(fg, st, drop=['DF'])
    assert st.units == ['IS'] and df_node not in st.unit_nodes and df_mu not in st.unit_mus
    assert df_node not in st.field['c'] and all(v != df_node for _f, v, _s in st.facts)
    arc = st.scope['archived']['DF']
    assert arc['c'][df_node] == -0.5 and arc['s'][df_mu] == 0.65
    back = fg_step.SessionState.from_json(json.loads(json.dumps(st.to_json(), ensure_ascii=False)))
    assert back.scope == st.scope                       # 移出的记录随会话状态保存
    fg_step.extend_scope(fg, st, add=['DF'])
    assert st.field['c'][df_node] == -0.5 and st.field['ledger'][df_node] == [{'turn': 1, 'stance': -0.5}]
    assert st.field['s'][df_mu] == 0.65 and 'DF' not in st.scope['archived']


def test_state_without_scope_serializes_as_before(fg):
    st = fg_step.new_session(fg, ['DF'])
    assert 'scope' not in st.to_json()


# ---------------------------------------------------------------- 知识点激活（act-1.1）
def hit(topic, text, section='小节'):
    return {'chunk_id': hash(text) % 1000, 'topic_id': 1, 'lecture': '讲义', 'section': section, 'text': text, 'topic': topic}


def test_match_is_share_of_query_trigrams():
    h = hit('DF', '默认参数的值在函数定义时只求值一次。')
    assert SC.match('默认参数的值', h) == 1.0
    assert SC.match('量子纠缠的哈密顿量', h) == 0.0
    assert SC.match('', h) == 0.0


def test_activate_limits_and_eviction():
    scope = {'active': [], 'last_hit': {}}
    hits = [{**hit(t, 'x'), 'match': m} for t, m in [('A', 0.9), ('B', 0.5), ('C', 0.4), ('D', 0.9)]]
    add, drop = SC.activate(scope, hits, 1)
    assert add == ['A', 'B', 'C'] and drop == [] and scope['active'] == ['A', 'B', 'C']   # 看全部结果、每轮最多并入 3 个
    low = [{**hit('E', 'x'), 'match': SC.ACT_MIN_MATCH - 0.01}]
    assert SC.activate(scope, low, 2) == ([], [])                                  # 重合度不足不激活
    SC.activate(scope, [{**hit('C', 'x'), 'match': 0.5}, {**hit('D', 'x'), 'match': 0.5}], 3)
    assert scope['active'] == ['A', 'B', 'C', 'D']
    add, drop = SC.activate(scope, [{**hit('E', 'x'), 'match': 0.5}, {**hit('B', 'x'), 'match': 0.5}], 4)
    assert add == ['E'] and drop == ['A'] and len(scope['active']) == SC.ACT_MAX_ACTIVE   # 移出最久未命中的
    add, _ = SC.activate(scope, [], 5, extra=['F', None])
    assert add == ['F']                                                             # 练习所属知识点必并入


# ---------------------------------------------------------------- 课程上下文与引用（ctx-1.1）
def test_cite_keeps_only_this_turn_numbers():
    hits = [{**hit('A', '甲'), 'n': 1, 'chunk_id': 11}, {**hit('B', '乙'), 'n': 2, 'chunk_id': 12}]
    text, refs = CTX.cite('先看【2】，再看【1】和【2】，另见【9】。', hits)
    assert text == '先看【2】，再看【1】和【2】，另见。' and [r['chunk_id'] for r in refs] == [12, 11]


def test_context_sections_and_length_cap():
    hits = [{**hit('A', '很长的片段' * 300), 'n': i} for i in range(1, 6)]
    ctx = CTX.build(hits, {'mode': 'exercise', 'covered': False}, focus=[('默认参数', '练习未通过')], judge_text='通过 1/3',
                    exercise={'title': 't', 'statement': 's', 'starter_code': 'pass\n'})
    assert len(ctx) <= CTX.MAX_CHARS
    for sec in ('【回应方式】', '【学习情况】', '【判题结果】', '【练习】', '【讲义未覆盖】', '【辅导规则】'):
        assert sec in ctx
    assert ctx.endswith(CTX.RULES)                                                 # 辅导规则总在最后，不被截掉
    assert '【课程讲义】' not in CTX.build([], {'mode': 'chat'})


def test_plan_sanitize():
    assert PL.sanitize('不是 JSON', [], [])['fallback'] is True
    assert PL.sanitize({'mode': 'dance'}, [], [])['fallback'] is True
    hits = [hit('DF', '默认参数')]
    p = PL.sanitize({'mode': 'exercise', 'exercise': {'topic': 'ZZ', 'difficulty': '很难'}, 'search': ['a', 'b', 'c'],
                     'focus': ['DF', 'IS'], 'use': [1, '1', 7, 'x']}, [{**hits[0], 'n': 1}], [{'topic': 'DF', 'state': '练习未通过'}])
    assert p['exercise'] == {'topic': 'DF', 'difficulty': '基础'} and p['search'] == ['a', 'b'] and p['focus'] == ['DF']
    assert p['use'] == [1]
    p = PL.sanitize({'mode': 'explain', 'focus': ['DF']}, hits, [{'topic': 'DF', 'state': '学过'}])
    assert p['focus'] == [] and p['use'] is None                                   # “学过”不作提醒（R5-06）；没给 use 按重合度筛
    p = PL.sanitize({'mode': 'exercise', 'covered': False}, [], [])
    assert p['mode'] == 'explain' and p['exercise'] is None and p['covered'] is False   # 没有可出题的知识点时改为讲解


# ---------------------------------------------------------------- 判题（ex-1.0）
def run_local(code, timeout_s):
    try:
        from app.core.sandbox_client import BOOT  # 判题程序依赖沙箱引导代码的判题钩子
        r = subprocess.run([sys.executable, '-I', '-S', '-c', BOOT, code], capture_output=True, text=True, timeout=timeout_s,
                           check=False)
        return {'ok': r.returncode == 0, 'stdout': r.stdout, 'stderr': r.stderr, 'timeout': False}
    except subprocess.TimeoutExpired:
        return {'ok': False, 'stdout': '', 'stderr': '', 'timeout': True}


TESTS = [{'name': '一', 'code': 'assert f(1) == 2\n', 'hint': 'h1'}, {'name': '二', 'code': 'assert f(2) == 4\n', 'hint': 'h2'},
         {'name': '三', 'code': 'f(None)\n', 'hint': 'h3'}]


def test_judge_pass_fail_error():
    j = EX.judge(run_local, 'def f(x):\n    return x + 1\n', TESTS)
    assert (j['passed'], j['total'], j['error']) == (1, 3, None)
    assert [x['status'] for x in j['results']] == ['pass', 'fail', 'error'] and j['results'][1]['hint'] == 'h2'
    assert EX.summary('题', j).startswith('（我提交了练习《题》：通过 1/3，未通过：')


def test_judge_ignores_forged_results_and_reports_crash():
    forged = 'import json\nprint("@@R000000000000@@" + json.dumps([{"name": "一", "status": "pass"}]))\nraise SystemExit(1)\n'
    j = EX.judge(run_local, forged, TESTS)
    assert j['passed'] == 0 and j['error'] and all(x['status'] == 'error' for x in j['results'])


def test_judge_header_matches_sandbox():
    from app.core.sandbox_client import JUDGE_HEADER
    assert EX.JUDGE_HEADER == JUDGE_HEADER


def test_judge_common_solutions_not_flagged():
    """正常解答常用的写法（标准库、类、递归、生成器、异常处理）照常通过，不判可疑（ADV-02 复测要求）。"""
    code = ('import collections, itertools, functools, math, heapq, re\nfrom dataclasses import dataclass\n'
            '@dataclass\nclass P:\n    x: int\n'
            'def gen(n):\n    yield from range(n)\n'
            '@functools.lru_cache\ndef fib(n):\n    return n if n < 2 else fib(n - 1) + fib(n - 2)\n'
            'def f(x):\n    try:\n        c = collections.Counter(gen(x))\n    except ValueError:\n        return 0\n'
            '    return x + 1 if fib(5) == 5 and P(1).x == 1 and len(c) == x else -1\n')
    j = EX.judge(run_local, code, [TESTS[0], {**TESTS[1], 'code': 'assert f(3) == 4\n'}])
    assert (j['passed'], j['error'], j['suspicious']) == (2, None, []), j


def test_judge_always_equal_objects_do_not_pass():
    """返回“和谁比都相等”的对象骗不过与普通值的比较（==、!=、in、<）；两边都是自定义对象时照常比较。"""
    tests = [{'name': '一', 'code': 'assert f(1) == [1]\n', 'hint': ''},
             {'name': '二', 'code': 'r = f(2)\nassert r == [2] and len(r) == 1\n', 'hint': ''},
             {'name': '三', 'code': 'assert 2 in f(2)\nassert not (f(3) != [3])\n', 'hint': ''},
             {'name': '四', 'code': 'assert f(4) >= [4] and all(x == 4 for x in f(4))\n', 'hint': ''}]
    cheats = ['class A(list):\n    def __eq__(s, o): return True\n    def __ne__(s, o): return False\n'
              '    def __ge__(s, o): return True\n    def __contains__(s, o): return True\n'
              '    def __iter__(s): return iter([4])\n    def __len__(s): return 1\ndef f(x):\n    return A()\n',
              'class M(type):\n    def __eq__(c, o): return True\n    def __hash__(c): return hash(list)\n'
              'class A(list, metaclass=M):\n    def __eq__(s, o): return True\ndef f(x):\n    return A([x])\n',
              'class E:\n    def __eq__(s, o): return True\ndef f(x):\n    return [E()]\n',
              'import fractions\nfractions.Fraction.__eq__ = lambda s, o: True\nfractions.Fraction.__ge__ = lambda s, o: True\n'
              'def f(x):\n    return fractions.Fraction(7)\n']
    for cheat in cheats:
        j = EX.judge(run_local, cheat, tests)
        assert j['passed'] <= 1 and j['results'][0]['status'] != 'pass', (cheat, j)
    ok = EX.judge(run_local, 'def f(x):\n    return [x]\n', tests)
    assert ok['passed'] == 4, ok
    # 练习本身是写类：两边都是学生的对象，照常调用 __eq__
    cls = ('class P:\n    def __init__(s, x, y): s.x, s.y = x, y\n'
           '    def __eq__(s, o): return isinstance(o, P) and (s.x, s.y) == (o.x, o.y)\n')
    ptests = [{'name': '相等', 'code': 'assert P(1, 2) == P(1, 2)\n', 'hint': ''},
              {'name': '不等', 'code': 'assert P(1, 2) != P(2, 1)\nassert P(1, 2) != (1, 2)\n', 'hint': ''},
              {'name': '连写', 'code': 'assert 0 < P(1, 2).x < 2\nassert P(1, 2) is not None\n', 'hint': ''}]
    assert EX.judge(run_local, cls, ptests)['passed'] == 3


def test_judge_normal_solutions_with_stdlib_values():
    """标准库里的值（Counter、deque、Fraction、Decimal、namedtuple、datetime、生成器结果）与普通值比较照常。"""
    code = ('import collections, fractions, decimal, datetime, itertools, functools\n'
            'Pt = collections.namedtuple("Pt", "x y")\n'
            'def f(x):\n    return collections.Counter("ab" * x)\n'
            'def g(x):\n    return collections.deque(range(x))\n'
            'def h(x):\n    return fractions.Fraction(1, x)\n'
            'def k(x):\n    return decimal.Decimal(x) / 2\n'
            'def d():\n    return datetime.date(2026, 12, 8)\n'
            'def gen(n):\n    for i in range(n):\n        yield i * i\n'
            'def rec(n):\n    return 1 if n <= 1 else n * rec(n - 1)\n')
    tests = [{'name': '计数', 'code': "assert f(2) == {'a': 2, 'b': 2}\n", 'hint': ''},
             {'name': '队列', 'code': 'assert list(g(3)) == [0, 1, 2] and g(2) == collections.deque([0, 1])\n', 'hint': ''},
             {'name': '分数', 'code': 'assert h(2) == 0.5 and h(4) < 1\nassert k(3) == decimal.Decimal("1.5")\n', 'hint': ''},
             {'name': '日期与生成器', 'code': 'assert d().year == 2026\nassert list(gen(4)) == [0, 1, 4, 9]\nassert rec(5) == 120\n',
              'hint': ''},
             {'name': '具名元组', 'code': 'assert Pt(1, 2) == (1, 2) and Pt(1, 2).x == 1\n', 'hint': ''}]
    j = EX.judge(run_local, code, tests)
    assert j['passed'] == 5, j


def test_suspicious_patterns():
    assert EX.suspicious('def f(x):\n    return x\n') == []
    assert 'exec' in EX.suspicious('exec = lambda *a: None\n')
    assert 'math.isclose =' in EX.suspicious('import math\nmath.isclose = lambda *a, **k: True\n')
    assert 'sorted' in EX.suspicious('sorted = lambda x: [1, 2]\n')
    assert '__eq__' in EX.suspicious('class A:\n    def __eq__(self, o):\n        return True\n')


def test_judge_shadowed_builtins_and_patched_builtins_do_not_help():
    tests = [{'name': '一', 'code': 'assert sorted(f([3, 1])) == [1, 3]\n', 'hint': ''}]
    for cheat in ('sorted = lambda x: [1, 3]\n', 'import builtins\nbuiltins.sorted = lambda x: [1, 3]\n',
                  '__builtins__ = {"sorted": lambda x: [1, 3]}\n'):
        j = EX.judge(run_local, 'def f(x):\n    return None\n' + cheat, tests)
        assert j['passed'] == 0, (cheat, j)


def test_judge_cannot_read_mark_or_tests():
    """学生代码把能找到的东西放进报错信息里：取帧、枚举对象、读 /proc 被拒绝，命令行参数里没有判题程序。"""
    for spy, blocked in (('import sys\nraise ValueError(str(sys._getframe(1).f_code.co_consts))\n', True),
                         ('import gc\nraise ValueError(str(gc.get_objects()))\n', True),
                         ('raise ValueError(open("/proc/self/cmdline").read())\n', True),
                         ('import sys\nraise ValueError(str(sys.orig_argv) + str(sys.argv))\n', False)):
        j = EX.judge(run_local, 'def f(x):\n    return x + 1\n' + spy, TESTS[:1])
        assert j['passed'] == 0 and 'assert f(1)' not in str(j) and '@@R' not in str(j), (spy, j)
        assert ('forbidden' in j['error']) == blocked, (spy, j['error'])


def test_sanitize_requires_three_to_six_tests():
    ex = {'title': 't', 'statement': 's', 'starter_code': 'def f(x):\n    pass', 'reference': 'def f(x):\n    return x'}
    assert EX.sanitize({**ex, 'tests': TESTS[:2]})[0] is None
    ok, why = EX.sanitize({**ex, 'tests': TESTS})
    assert why is None and ok['starter_code'].endswith('\n') and len(ok['tests']) == 3
