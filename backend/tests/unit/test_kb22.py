"""知识点抽取 kb-2.2（第 10 轮服务器复测 R10S-01、R10S-02；TC-192、TC-193）：
说法里混进核对说明的拒收重写（最多 2 次，仍不行不采用）；讲 Python 2、用第三方库、依赖 help() 输出的说法不跑代码，
改按原文核对，Python 2 的带上“（Python 2）”。"""
import json

from algorithms.kb_builder import pipeline as PL
from algorithms.kb_builder import review as RV
from algorithms.kb_builder import verify as V

# 服务器上那本书里抽到的、混进了核对说明的说法（R10S-01 的例子）
META = [
    "用 '+' 连接两个对象时，两个操作数必须是同一种类型（段落【9】明确说‘用“+”拼接起来的两个对象必须是同一种类型的’…但该说法泛化为…",
    "extend方法将参数对象（必须是可迭代对象）的每个元素逐个追加到列表末尾，但讲义未明确要求参数'必须是可迭代对象'；原文仅展示对列表的调用",
    "段落【29】中提出的问题‘读者能解释一下吗？’指向对表达式 a and b 行为的分析。",
    "讲义中 type('250') 的输出形式是 <type 'str'>，符合 Python 2 风格。",
    "list.extend() 的参数必须是可迭代对象，但段落11仅通过实验展示了 str（可迭代）可行，改正为：从段落11的实验可知",
    "通过赋值语句可以将字符串对象与变量关联起来。（依据段落：3）",
    "图 1-6 展示了字符串格式的参考图示，但该图示未在讲义中给出具体内容。",
    "本节明确说明 pandas.io.data.DataReader 支持 'yahoo' 作为数据源参数。",
]
CLEAN = [
    "表达式 \"study python\"[0] 的值是 's'。",
    "空白行在任何Python上下文中都只是风格问题，不影响语法。",
    "Python 官方文档中内建函数列表可在 https://docs.python.org/2/library/functions.html 查看。",
    "在Python 2.x中，2/5的结果是0。",
    "2/5 的结果是 0（Python 2）。",
    "作者建议初学者在GitHub注册账号。",
    "牛顿第二定律：物体的加速度与合外力成正比，与质量成反比。",
    "二进制、八进制、十六进制在编程中可能用到，但本章不讲解。",
]


def _chat(*replies):
    calls = []

    def chat(cfg, msgs):
        calls.append((cfg, msgs))
        r = replies[len(calls) - 1]
        return {'choices': [{'message': {'content': r if isinstance(r, str) else json.dumps(r, ensure_ascii=False)}}]}, 0.1
    return chat, calls


def test_meta_talk_catches_review_notes_only():
    """TC-192：段落编号、“讲义未…”“改正为”“该说法”之类算核对说明；索引写法、“上下文”“（Python 2）”这类正常说法不算。"""
    assert all(V.meta_talk(t) for t in META), [t for t in META if not V.meta_talk(t)]
    assert not any(V.meta_talk(t) for t in CLEAN), [t for t in CLEAN if V.meta_talk(t)]


def test_clean_texts_retries_twice_then_gives_up():
    """TC-192：干净的不问；带核对说明的请模型重写，第 1 次仍带的再问 1 次；两次都不行的不出现在结果里。"""
    chat, calls = _chat({'items': {'a': '段落【3】说 x 成立', 'b': '列表的 extend 会逐个追加元素'}},
                        {'items': {'a': '讲义未提及 x'}})
    out = V.clean_texts(chat, {}, {'a': META[2], 'b': META[1], 'c': CLEAN[0]}, '大学物理')
    assert out == {'b': '列表的 extend 会逐个追加元素', 'c': CLEAN[0]}
    assert len(calls) == 2 and calls[0][0]['step'] == 'restate' and '大学物理课程的说法改写助手' in calls[0][1][0]['content']
    assert '[c]' not in calls[0][1][1]['content'] and '[b]' not in calls[1][1][1]['content']     # 第 2 次只问还不干净的
    chat, calls = _chat()
    assert V.clean_texts(chat, {}, {'c': CLEAN[1]}) == {'c': CLEAN[1]} and not calls


def test_faithfulness_fix_with_notes_is_restated_or_dropped():
    """TC-192：忠实度复核给的改法带核对说明时重写；重写不成就不采用改法（保留原说法，交给后面的验证）。"""
    rev = {'items': {'a': {'verdict': 'distorted', 'fix': '质量越大惯性越大（段落【1】明确说过）'},
                     'b': {'verdict': 'distorted', 'fix': '改正为：加速度方向与合外力相同'}}}
    chat, _calls = _chat(rev, {'items': {'a': '质量越大惯性越大', 'b': '该说法应为加速度方向与合外力相同'}}, {'items': {}})
    nodes = {'a': {'text': '质量越大惯性越小', 'src': []}, 'b': {'text': '加速度方向与速度相同', 'src': []}}
    out = V.review_faithfulness(chat, {}, nodes, '【1】……', '大学物理')
    assert out == {'a': {'verdict': 'distorted', 'fix': '质量越大惯性越大'}, 'b': {'verdict': 'faithful_unfixed'}}


def test_faithfulness_prompt_judges_by_lecture_only():
    """TC-193：忠实度复核只按讲义判断，旧版本（Python 2）的写法与讲义一致就是 faithful；改法只写说法本身。"""
    chat, calls = _chat({'items': {}})
    V.review_faithfulness(chat, {}, {'a': {'text': 'x', 'src': []}}, '【1】……')
    user = calls[0][1][1]['content']
    assert '不依据你知道的其他版本' in user and 'Python 2' in user and 'fix 只写改正后的那一句说法本身' in user


def test_restate_before_faithfulness_in_pipeline():
    """TC-192：导入时说法、误解里混进核对说明的先重写成独立的一句，重写不成的删掉，记在忠实度复核的结果里。"""
    g = {'nodes': {'T1.1': {'text': '段落【1】指出质量越大惯性越大', 'kind': 'concept'},
                   'T1.2': {'text': '讲义未提及月球', 'kind': 'concept'},
                   'T1.3': {'text': '加速度方向与合外力方向相同', 'kind': 'concept'}},
         'misconceptions': {'M-T1-1': {'text': '段落【2】中说运动需要力来维持', 'implies': {}}}}
    chat, _calls = _chat({'items': {'T1.1': '质量越大惯性越大', 'T1.2': '讲义没讲月球', 'M-T1-1': '运动需要力来维持'}},
                         {'items': {'T1.2': '原文没讲月球'}})
    out = PL._restate({}, g, '大学物理', chat)
    assert g['nodes']['T1.1']['text'] == '质量越大惯性越大' and 'T1.2' not in g['nodes'] and g['nodes']['T1.3']['text'].startswith('加速度')
    assert g['misconceptions']['M-T1-1']['text'] == '运动需要力来维持'
    assert [x['code'] for x in out['restated']] == ['T1.1', 'M-T1-1'] and out['dropped'] == [{'code': 'T1.2', 'text': '讲义未提及月球'}]


def test_env_gap_classification():
    """TC-193：Python 2 写法或行为、第三方库、help()/pydoc 输出都算超出沙箱能力；普通 Python 3 代码不算。"""
    cases = [
        (('在Python 2.x中，2/5的结果是0。', "print('HOLDS=' + str(2/5 == 0))"), 'py2'),
        (('print 会自动加空格', "print 'HOLDS=True'"), 'py2'),
        (('字典可以逐项遍历', "d = {}\nprint('HOLDS=' + str(hasattr(d, 'iteritems')))"), None),
        (('字典可以逐项遍历', "for k, v in {1: 2}.iteritems(): pass\nprint('HOLDS=True')"), 'py2'),
        (('x', "print('HOLDS=' + str(xrange(3)))"), 'py2'),
        (('x', "print('HOLDS=' + str(0512 == 330))"), 'py2'),
        (('x', "d = '2024-01-05'\nprint('HOLDS=True')"), None),
        (('x', "import importlib, functools\nprint('HOLDS=True')"), None),
        (('requests.get() 返回的对象有 cookies 属性', "import requests\nprint('HOLDS=True')"), 'lib'),
        (('help(str.isalpha) 的说明', "help(str.isalpha)\nprint('HOLDS=True')"), 'help'),
        (('x', "s = b'a'.decode('utf-8')\nprint('HOLDS=True')"), None),
    ]
    for (text, probe), want in cases:
        assert V.env_gap(text, probe) == want, (text, probe)
    assert V.env_gap('x', 'y = 1', "AttributeError: 'str' object has no attribute 'decode'") == 'py2'
    assert V.env_gap('x', 'y = 1', "NameError: name 'unicode' is not defined") == 'py2'
    assert V.env_gap('x', 'y = 1', "ModuleNotFoundError: No module named 'tornado'") == 'lib'
    assert V.env_gap('x', 'y = 1', 'ZeroDivisionError: division by zero') is None
    assert V.py2_tag('2/5 的结果是 0。') == '2/5 的结果是 0（Python 2）。' and V.py2_tag('x 是 str') == 'x 是 str（Python 2）'
    assert V.py2_tag('在 Python 2 中 x') == '在 Python 2 中 x'


def _run(code):
    if 'raise' in code or '1 / 0' in code:
        return '', 'ZeroDivisionError', False
    if code.lstrip().startswith('print ') or 'import tornado' in code:
        raise AssertionError('超出沙箱能力的验证代码不该运行')
    return ('HOLDS=True\n', '', False) if 'HOLDS' in code else ('', '', False)


def test_env_gap_probes_skip_run_and_repair():
    """TC-193：导入时超出沙箱能力的说法不跑代码、不请模型修，原因记为“验证代码超出运行环境”；跑了才发现缺库的同样处理。"""
    nodes = {'a': {'text': '2/5 的结果是 0', 'kind': 'exec', 'probe': "print 'HOLDS=' + str(2/5 == 0)"},
             'b': {'text': 'tornado 有 web 模块', 'kind': 'exec', 'probe': "import tornado.web\nprint('HOLDS=True')"},
             'c': {'text': '1+1 等于 2', 'kind': 'exec', 'probe': "print('HOLDS=True')"}}

    def run(code):
        if 'missing_mod' in code:
            return '', "ModuleNotFoundError: No module named 'missing_mod'", False
        return _run(code)
    nodes['d'] = {'text': '某个库的说法', 'kind': 'exec', 'probe': "import json\nimport missing_mod\nprint('HOLDS=True')"}
    chat, calls = _chat()
    _cache, values, reasons, _rep, gaps = PL._run_probes({}, run, nodes, chat)
    assert values == {'c': 1} and not calls                                     # 没有请模型修
    assert reasons == {'a': V.ENV_WHY, 'b': V.ENV_WHY, 'd': V.ENV_WHY} and gaps == {'a': 'py2', 'b': 'lib', 'd': 'lib'}


def test_review_rewrite_with_notes_is_restated_or_kept():
    """TC-192：一键处理的改写带核对说明时重写；重写两次仍不行就不采用改写（留给后面的二次处理）。"""
    prop = {'items': {'a': {'action': 'rewrite', 'text': '惯性只与质量有关（段落【1】明确说过）', 'reason': '范围不对'},
                      'b': {'action': 'rewrite', 'text': '讲义未提及摩擦，改正为：摩擦力与正压力成正比', 'reason': '说法含糊'},
                      'c': {'action': 'rewrite', 'text': '加速度方向与合外力方向相同', 'reason': '说法含糊'}}}
    chat, calls = _chat(prop, {'items': {'a': '惯性只与质量有关', 'b': '该说法改为摩擦力与正压力成正比'}},
                        {'items': {'b': '原文未说明摩擦'}})
    claims = {k: {'text': k} for k in 'abc'}
    out = RV.propose(chat, {}, claims, '【1】……', 1, '大学物理', has_code=False)
    assert out['a']['text'] == '惯性只与质量有关' and out['c']['text'] == '加速度方向与合外力方向相同'
    assert out['b']['action'] == 'keep' and 'text' not in out['b']
    assert '不写段落编号，不提讲义、原文或这条说法' in calls[0][1][1]['content']


FAITHFUL = {'items': {'x': {'verdict': 'faithful'}}}


def test_verify_proposal_env_gap_goes_to_text_check():
    """TC-193：一键处理中，讲 Python 2 的可执行说法不靠代码，按原文核对；通过时带上“（Python 2）”改为概念说法；
    新验证代码要用第三方库的同样按原文核对。"""
    chat, calls = _chat(FAITHFUL)
    claim = {'code': 'T1.1', 'text': '2/5 的结果是 0', 'kind': 'exec', 'probe': "print 'HOLDS=' + str(2/5 == 0)"}
    res = RV.verify_proposal(chat, {}, _run, claim, {'action': 'fix_probe', 'probe': "print('HOLDS=' + str(2/5 == 0))", 'src': ['1']},
                             '【1】>>> 2/5\n0', '', {}, '讲义', 'Python')
    assert res == {'outcome': 'rewritten', 'status': 'confirmed', 'text': '2/5 的结果是 0（Python 2）', 'settled': 'env',
                   'why': '讲义按 Python 2 写的，改为按原文核对'}
    assert '2/5 的结果是 0（Python 2）' in calls[0][1][1]['content']
    chat, _calls = _chat(FAITHFUL)
    claim = {'code': 'T1.2', 'text': 'tornado 的 web 模块提供 RequestHandler', 'kind': 'exec', 'probe': None}
    res = RV.verify_proposal(chat, {}, _run, claim, {'action': 'fix_probe', 'probe': "import tornado.web\nprint('HOLDS=True')", 'src': []},
                             '【1】……', '', {}, '讲义', 'Python')
    assert res['outcome'] == 'rewritten' and res['text'] == claim['text'] and res['why'] == '用到第三方库，改为按原文核对'


def test_settle_restates_or_disables_notes_and_confirm_rejects_them():
    """TC-192：带核对说明的说法不能直接确认；二次处理先重写成独立的一句再核对，重写不成就先停用并写明原因。"""
    claim = {'code': 'T1.1', 'text': '段落【2】指出加速度方向与合外力方向相同', 'kind': 'concept', 'src': ['2']}
    chat, _calls = _chat()
    res = RV.verify_proposal(chat, {}, _run, claim, {'action': 'confirm', 'src': ['2']}, '【1】……', '', {}, '讲义', '大学物理')
    assert res == {'outcome': 'needs_you', 'why': RV.META_WHY}
    chat, _calls = _chat({'items': {'x': '加速度方向与合外力方向相同'}}, FAITHFUL)
    out = RV.settle(chat, {}, claim, {'action': 'confirm', 'src': ['2']}, res, '【1】……', '大学物理')
    assert out == {'outcome': 'rewritten', 'status': 'confirmed', 'text': '加速度方向与合外力方向相同', 'settled': 'text'}
    chat, _calls = _chat({'items': {}}, {'items': {}})
    out = RV.settle(chat, {}, claim, {'action': 'confirm', 'src': ['2']}, res, '【1】……', '大学物理')
    assert out == {'outcome': 'disabled', 'fallback': True, 'why': RV.META_WHY}
