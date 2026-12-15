"""第 11 轮服务器复查（R11-01～04）的算法层部分：误解单独核对、核对没做成的单条重试与归类、讲义可能写错的单列、理由去重。"""
import json

import pytest

from algorithms.kb_builder import review as RV
from algorithms.kb_builder import verify as V


def _chat(*replies, fail=()):
    """按顺序回复；fail 里的序号（从 0 起）抛异常，模拟调用失败。"""
    calls, it = [], iter(replies)

    def chat(cfg, msgs):
        calls.append(msgs)
        if len(calls) - 1 in fail:
            raise TimeoutError('超时')
        r = next(it)
        return {'choices': [{'message': {'content': r if isinstance(r, str) else json.dumps(r, ensure_ascii=False)}}]}, 0.1
    return chat, calls


def _run(code):
    return ('HOLDS=True\n' if '2 > 1' in code else 'HOLDS=False\n'), '', False


# 服务器复查抽到的 6 条好误解（与讲义恰好相反），旧做法用说法的忠实度复核判成“与原文不符”而先停用
REGRESSIONS = [
    ('M-T593-2', 'HTML5 只是一种新的 HTML 标记语法，不包括 CSS 和 JavaScript',
     '广义论及 HTML5 时，实际指的是包括 HTML、CSS 和 JavaScript 在内的一套技术组合。'),
    ('M-T537-2', 'sys.path.append() 添加的路径每次启动都会保留',
     '用 sys.path.append() 告诉解释器模块的位置，关闭了，再开启，还得重新告知。'),
    ('M-T484-4', 'import mymodule.py 是合法的写法', '导入模块时只写模块名，不要在导入中使用扩展名。'),
    ('M-T474-1', 'os.stat 的 st_ctime 在所有系统上都是文件的创建时间',
     'st_ctime 在 Windows 上是创建时间，在 Unix 上是元数据最后修改的时间。'),
    ('M-T540-5', 'pprint.__doc__ 会打印出模块里所有函数的源代码', '模块的 __doc__ 属性是它的文档字符串，说明模块是做什么的。'),
    ('M-T486-1', '文档字符串和 # 注释一样，运行时取不到', '文档字符串保存在 __doc__ 属性里，运行时可以读到；# 注释会被忽略。'),
]


@pytest.mark.parametrize('code,text,para', REGRESSIONS, ids=[r[0] for r in REGRESSIONS])
def test_misconception_checked_by_correcting_sentence(code, text, para):
    """TC-198（R11-01）：误解的确认只问“讲义里有没有能纠正它的一句话”，提示词说明它本来就是错的、绝对化字眼不算问题；
    不再调用说法的忠实度复核。能纠正的确认并记下段落。"""
    mu = {'code': code, 'text': text, 'mu': True, 'src': ['2']}
    numbered = f'【1】前一段。\n【2】{para}'
    chat, calls = _chat({'items': {'x': {'verdict': 'corrects', 'src': [2], 'quote': para[:20]}}})
    res = RV.verify_proposal(chat, {}, _run, mu, {'action': 'confirm', 'src': ['2']}, numbered, '', {}, '讲义', 'Python')
    assert res == {'outcome': 'confirmed', 'status': 'confirmed', 'src': ['2']}
    sys_, user = calls[0][0]['content'], calls[0][1]['content']
    assert len(calls) == 1 and '## 学生的错误想法' in user and text in user and para in user
    assert '本来就是错的' in user and '总是' in user and 'faithful' not in user and '说法' not in sys_


def test_misconception_not_found_and_out_of_range_src():
    mu = {'code': 'M-1', 'text': '运动需要力来维持', 'mu': True, 'src': []}
    chat, _ = _chat({'items': {'x': {'verdict': 'not_found'}}})
    assert RV.settle(chat, {}, mu, {'action': 'confirm', 'src': []}, {'outcome': 'needs_you'}, '【1】……', '大学物理') == \
        {'outcome': 'disabled', 'fallback': True, 'why': '讲义里没找到能纠正它的原文'}
    # 段落编号超出范围、又没有注明的段落：算没给出结论，再问一次
    chat, calls = _chat({'items': {'x': {'verdict': 'corrects', 'src': [9]}}}, {'items': {'x': {'verdict': 'corrects', 'src': [1]}}})
    out = RV.settle(chat, {}, mu, {'action': 'confirm', 'src': []}, {'outcome': 'needs_you'}, '【1】……', '大学物理')
    assert out['outcome'] == 'confirmed' and out['src'] == ['1'] and len(calls) == 2


def test_check_retried_once_then_unprocessed_with_reason():
    """TC-196（R11-02）：核对第一次没做成再做一次；仍不成抛 CheckFailed，带上是哪一步、哪种失败。"""
    claim = {'code': 'T1.1', 'text': '列表是可变的', 'kind': 'concept', 'src': ['1']}
    chat, calls = _chat({'items': {'x': {'verdict': 'faithful'}}}, fail=(0,))
    assert RV.verify_proposal(chat, {}, _run, claim, {'action': 'confirm', 'src': ['1']}, '【1】……', '', {}, '讲义') == \
        {'outcome': 'confirmed', 'status': 'confirmed'}
    assert len(calls) == 2
    chat, _ = _chat(fail=(0, 1))
    with pytest.raises(RV.CheckFailed) as e:
        RV.verify_proposal(chat, {}, _run, claim, {'action': 'confirm', 'src': ['1']}, '【1】……', '', {}, '讲义')
    assert (e.value.step, e.value.kind) == ('faithful', 'call')
    chat, _ = _chat('不是 JSON', {'items': {}})
    with pytest.raises(RV.CheckFailed) as e:
        RV.verify_proposal(chat, {}, _run, claim, {'action': 'confirm', 'src': ['1']}, '【1】……', '', {}, '讲义')
    assert e.value.kind == 'missing'                      # 最后一次是“漏了这一条”
    chat, _ = _chat({'items': {}}, '不是 JSON')
    with pytest.raises(RV.CheckFailed) as e:
        RV.verify_proposal(chat, {}, _run, claim, {'action': 'confirm', 'src': ['1']}, '【1】……', '', {}, '讲义')
    assert e.value.kind == 'format'
    assert RV.unprocessed('faithful', 'format') == {'outcome': 'needs_you', 'hold': 'retry', 'why': '这次没处理成',
                                                    'fail': {'step': 'faithful', 'kind': 'format', 'tries': 2}}
    # settle 不处理“这次没处理成”、“讲义可能写错了”，原样交给教师
    held = {'outcome': 'needs_you', 'hold': 'retry', 'why': '这次没处理成'}
    assert RV.settle(chat, {}, claim, {}, held, '【1】……') is held


def test_propose_reports_call_and_format_errors():
    claims = {'T1.1': {'text': '列表是可变的'}}
    d = {}
    chat, _ = _chat(fail=(0,))
    assert RV.propose(chat, {}, claims, '【1】……', 1, diag=d) == {} and d == {'error': 'call'}
    d = {}
    chat, _ = _chat('处理不了')
    assert RV.propose(chat, {}, claims, '【1】……', 1, diag=d) == {} and d == {'error': 'format'}
    d = {}
    chat, _ = _chat({'items': {}})
    assert RV.propose(chat, {}, claims, '【1】……', 1, diag=d) == {} and d == {}       # 漏了这一条由调用方记


def test_faithful_unfixed_kept_like_import():
    """TC-196（R11-02）：说有出入却没给改法（faithful_unfixed）与导入时一致：保留原说法，按一致处理，不先停用。"""
    claim = {'code': 'T1.1', 'text': '列表是可变的', 'kind': 'concept', 'src': ['1']}
    chat, _ = _chat({'items': {'x': {'verdict': 'distorted'}}})
    assert RV.verify_proposal(chat, {}, _run, claim, {'action': 'confirm', 'src': ['1']}, '【1】……', '', {}, '讲义') == \
        {'outcome': 'confirmed', 'status': 'confirmed'}


def test_suspect_lecture_error():
    """TC-197（R11-03）：讲义可能写错的单列（needs_you + suspect），带建议的写法；建议的写法有验证代码时要成立；
    意见是确认、理由却说讲义写错的同样单列；Python 2、第三方库这类环境差异不算，照常按原文核对。"""
    claim = {'code': 'T413.6', 'text': '转义符 \\o12 表示换行', 'kind': 'exec', 'probe': "print('HOLDS=' + str(1 > 2))", 'src': ['1']}
    chat, _ = _chat({'direction': 'same', 'in_text': True, 'items': {'x': {'direction': 'same', 'in_text': True}}})
    prop = {'action': 'suspect', 'text': '转义符 \\012 或 \\n 表示换行', 'probe': "print('HOLDS=' + str(2 > 1))", 'src': ['1'],
            'reason': '讲义写的 \\o12 不是转义'}
    res = RV.verify_proposal(chat, {}, _run, claim, prop, '【1】……', '……', {}, '讲义')
    assert res['outcome'] == 'needs_you' and res['hold'] == 'suspect' and res['text'] == prop['text'] and res['value'] == 1
    assert RV.settle(chat, {}, claim, prop, res, '【1】……') is res
    # 建议的写法验证不成立：仍单列，只是不给建议
    bad = {**prop, 'probe': "print('HOLDS=' + str(1 > 2))"}
    chat, _ = _chat()
    res = RV.verify_proposal(chat, {}, _run, claim, bad, '【1】……', '……', {}, '讲义')
    assert res['hold'] == 'suspect' and 'text' not in res
    # 确认，但理由说讲义写错了
    chat, calls = _chat()
    res = RV.verify_proposal(chat, {}, _run, claim, {'action': 'confirm', 'src': ['1'],
                                                    'reason': '错误八进制写法 \\o12（Python 中正确写法是 \\012）'},
                             '【1】……', '', {}, '讲义')
    assert res['hold'] == 'suspect' and not calls
    # 环境差异（Python 2）不算写错：按原文核对
    py2 = {'code': 'T1.2', 'text': 'print "hi" 输出 hi', 'kind': 'exec', 'probe': 'print "hi"', 'src': ['1']}
    chat, _ = _chat({'items': {'x': {'verdict': 'faithful'}}})
    res = RV.verify_proposal(chat, {}, _run, py2, {'action': 'suspect', 'text': 'print("hi") 输出 hi', 'src': ['1'],
                                                  'reason': '讲义的写法有误'}, '【1】……', '', {}, '讲义')
    assert res['outcome'] in ('confirmed', 'rewritten') and not res.get('hold')
    # 误解没有 suspect
    assert RV._suspect(chat, {}, _run, {'mu': True, 'text': 'x'}, prop, '', None) is None


def test_suspect_in_prompt_only_mentions_python_for_python_courses():
    chat, calls = _chat({'items': {}})
    RV.propose(chat, {}, {'T1.1': {'text': '牛顿第一定律'}}, '【1】……', 1, '大学物理', has_code=False)
    user = calls[0][1]['content']
    assert '- suspect：' in user and 'Python' not in user and '代码' not in user
    chat, calls = _chat({'items': {}})
    RV.propose(chat, {}, {'T1.1': {'text': 'x'}}, '【1】……', 1, 'Python', has_code=True)
    assert '（如 Python 2）' in calls[0][1]['content']


def test_reasons_have_no_repeated_words():
    """R11-04：去掉段落编号后不留“原文原文”，连着重复的词只留一个。"""
    assert RV._plain('原文第 3 段明确写出不要用扩展名') == '原文明确写出不要用扩展名'
    assert RV._plain('原文原文明确写出') == '原文明确写出'
    assert RV._plain('讲义原文原文写着') == '原文写着'
    assert RV._plain('第 3、4 段说了') == '原文说了'
    assert RV._plain('段落【2】指出明确明确') == '原文指出明确'
    assert RV._plain('HOLDS 1111') == 'HOLDS 1111'


def test_corrections_prompt_has_no_python_for_other_courses():
    chat, calls = _chat({'items': {}})
    V.review_corrections(chat, {}, {'x': {'text': '运动需要力来维持'}}, '【1】……', 1, '大学物理')
    text = calls[0][0]['content'] + calls[0][1]['content']
    assert 'Python' not in text and '编程' not in text and '代码' not in text
