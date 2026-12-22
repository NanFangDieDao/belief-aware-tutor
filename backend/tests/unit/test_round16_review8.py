"""第 16 轮 R16-25：套话检查只删套话那几个字或那一个分句，句子里有讲解时保留讲解（TC-241）。"""
import pytest

from algorithms.agent import style as S


# 复看里的三条原句
def test_praise_then_colon_keeps_the_explanation():
    t = ('很好，你答对了！这说明你已经理解了参数解包的前提：解包对象要可迭代。'
         '如果想进一步巩固，我可以再出一道题，需要吗？')
    assert S.clean(t)[0] == '你答对了！参数解包的前提：解包对象要可迭代。'


def test_tilde_removed_but_sentence_before_offer_kept():
    t = '我没法获取实时天气信息哦。你可以查一下手机天气App～ 想试试吗？'
    assert S.clean(t)[0] == '我没法获取实时天气信息。你可以查一下手机天气App。'


@pytest.mark.parametrize('tail', ['如果后续遇到具体问题，随时可以来问。', '有问题随时可以问我。', '随时问我。',
                                  '之后遇到不会的，随时都可以来问。'])
def test_any_time_ask_me_removed(tail):
    assert S.clean('列表推导式先写表达式，再写 for。' + tail)[0] == '列表推导式先写表达式，再写 for。'


# 套话 + 冒号 + 内容
@pytest.mark.parametrize('src, out', [
    ('这说明你已经掌握了切片的规则：终点不包含在内。', '切片的规则：终点不包含在内。'),
    ('对，这说明你理解了关键：先算右边，再赋值。', '对，关键：先算右边，再赋值。'),
    ('有问题随时问我：比如为什么 range(3) 只到 2。', '比如为什么 range(3) 只到 2。'),
])
def test_boilerplate_colon_content(src, out):
    assert S.clean('先看定义。' + src)[0] == '先看定义。' + out


def test_opener_with_colon():
    assert S.clean('好的：range 不包含终点。')[0] == 'range 不包含终点。'


def test_praise_without_explanation_removed_whole():
    assert S.clean('你答对了。这说明你已经掌握了列表推导式的写法。')[0] == '你答对了。'
    assert S.clean('这说明你已经理解了解包，下一步看看星号表达式怎么收集剩下的元素。')[0] == \
        '下一步看看星号表达式怎么收集剩下的元素。'


def test_content_sentences_untouched():
    for t in ('这一步的关键：先算右边，再赋值。', '如果列表为空，max() 会报错。', '随机数要先导入 random。'):
        assert S.clean(t) == (t, 0)


def test_offer_after_content_cut_only_the_offer():
    assert S.clean('先看缩进。运行之前先检查缩进，需要的话把报错贴出来。')[0] == '先看缩进。运行之前先检查缩进。'
    assert S.clean('想试试吗？')[0] == '想试试吗？'


# ---------------------------------------------------------------- 复看八（R16-27～R16-32，TC-242～TC-245）
from algorithms.agent import guards as G
from algorithms.agent import practice as P


def test_failed_line_says_the_result():
    assert G.failed_line('Python参数收集机制', '默认参数', '选择题', '判断题') == '关于默认参数的选择题暂时出不了，可以换判断题，或者换一节。'
    assert G.failed_line('Python条件语句') == 'Python 条件语句这一节暂时出不了题，可以换一节，或者直接说哪里不明白。'
    out, _ = G.failed_reply('这次没出好题。函数定义时，带默认值的参数必须放在普通参数之后【1】。', '参数', '默认参数', '判断题', '选择题')
    assert out == '关于默认参数的判断题暂时出不了，可以换选择题，或者换一节。函数定义时，带默认值的参数必须放在普通参数之后【1】。'


def test_double_full_stop_and_opener_on_every_paragraph():
    t = '先说清楚一点：「A」这个说法不对，正确的是：列表切片以元素为单位。。\n\n很好，你这次选对了 A。'
    assert S.clean(t)[0] == '先说清楚一点：「A」这个说法不对，正确的是：列表切片以元素为单位。\n\n你这次选对了 A。'
    assert S.clean('切片左闭右开。很好，你这次选对了 A。')[0] == '切片左闭右开。你这次选对了 A。'
    assert S.clean('这个思路不错，可以再看边界。')[0] == '这个思路不错，可以再看边界。'


def test_lecture_claims_without_source_removed():
    t = '先别慌。翻到第 3 节（变量与输入输出）和第 5 节（条件语句）再看一遍。今晚早点睡。'
    assert G.drop_lecture_claims(t, [], False) == ('先别慌。今晚早点睡。', 1)
    t2 = '第 2 节（列表）讲了切片【1】。第 9 节（网络编程）也有类似写法。'
    assert G.drop_lecture_claims(t2, ['2.1 列表'], True) == ('第 2 节（列表）讲了切片【1】。', 1)


def test_disclaimers_trimmed():
    assert G.trim_disclaimers('集合是无序的（注意：讲义里没讲集合是否有序，但这是 Python 的确定行为。）。')[0] == '集合是无序的。'
    assert G.trim_disclaimers('讲义里没讲这部分，但它是 Python 函数定义中很常用的基础特性。默认参数让调用更灵活。')[0] == '默认参数让调用更灵活。'
    assert G.trim_disclaimers('讲义里没讲变量引用这部分，但 a is b 比较的是对象身份。')[0] == '讲义没讲到这里，a is b 比较的是对象身份。'
    assert G.scrub_internal('列表可变（注意：讲义写的是 Python 2）。')[0] == '列表可变。'


def test_exercise_turn_does_not_tell_the_point():
    ch = {'kind': 'choice', 'title': '列表切片结果判断', 'statement': '执行后输出是什么？', 'tests': {'options': []}}
    out = G.exercise_reply('这道题考察列表切片中负索引与范围方向的理解，重点是左边界必须小于右边界【1】。', ch, 'Python列表')[0]
    assert out == '这道题出自「Python 列表」。'
    assert G.exercise_reply('（该题考查对讲义中原始动机表述的理解【3】）', ch, '')[0] == '这道题在下面的卡片里。'


def test_system_judged_and_keep_asking_words():
    assert S.clean('你判的是“对”，但系统判错了。关键在“只”字。')[0] == '关键在“只”字。'
    assert S.clean('列表可变。之后还有疑问，随时可以继续问。')[0] == '列表可变。'


def test_spaced_names():
    assert S.spaced('Python条件语句') == 'Python 条件语句'
    assert S.spaced('第3节range用法') == '第 3 节 range 用法'


def test_third_party_code_puts_read_last():
    assert P.outside_modules(['```python\nimport tornado.web\nimport os\nfrom pymongo import MongoClient\n```']) == ['tornado', 'pymongo']
    assert P.outside_modules(['import os, sys\nfrom collections import deque']) == []
    assert '不用否定问法' in P.MAKE


def test_fit_check_and_option_check_run_together(monkeypatch):
    import threading
    import time

    from algorithms import llm_shim as llm
    seen = []

    def chat(cfg, messages):
        seen.append((cfg.get('step'), threading.get_ident(), time.time()))
        if cfg.get('step') == 'exercise':
            body = {'kind': 'choice', 'title': '切片', 'statement': '输出是什么？', 'answer': 'A', 'src': [1],
                    'options': [{'key': 'A', 'text': '[1, 2]'}, {'key': 'B', 'text': '[2, 3]'}, {'key': 'C', 'text': '[]'}],
                    'explain': '左闭右开。'}
        else:
            time.sleep(0.2)
            body = {'correct': ['A']}
        import json
        return {'choices': [{'message': {'content': json.dumps(body, ensure_ascii=False)}}]}, 0.1

    def fit(e):
        seen.append(('fit', threading.get_ident(), time.time()))
        time.sleep(0.2)
    with llm.use(chat):
        t0 = time.time()
        ex, meta = P.make({}, '切片', '基础', ['列表切片左闭右开。'], kind='choice', fit=fit)
        took = time.time() - t0
    assert ex is not None and took < 0.38, took
    with llm.use(chat):
        ex, meta = P.make({}, '切片', '基础', ['列表切片左闭右开。'], kind='choice', fit=lambda e: '没考到切片')
    assert ex is None and meta['unfit'] == '没考到切片' and meta['attempts'] == 1
