"""第 16 轮复看七（R16-20～R16-23）：对话里点名出题、导师话术、清理时不丢换行和标点、出题质量（TC-236～TC-239）。"""
import subprocess
import sys

from algorithms.agent import guards as G
from algorithms.agent import practice as P
from algorithms.agent import style as S


# ---------------------------------------------------------------- R16-22 清理不丢换行和标点（TC-238）
def test_scrub_keeps_newlines_and_lone_full_stops():
    t = ('列表：**可变**。这意味着：\n- 列表支持 `append()`；\n- 元组不行【3】。\n\n会引发 `TypeError`。\n例如：\n'
         '```\n0\n1\n```\n用 `is`。')
    assert G.scrub_internal(t) == (t, 0)
    assert G.drop_fake_citations(t, []) == (t, 0)
    assert S.clean(t) == (t, 0)
    assert G.scrub_internal('根据讲义片段，答案是A。\n下一步看代码。') == ('\n下一步看代码。', 1)


def test_boilerplate_keeps_closing_quote_with_sentence():
    out = S.clean('你判的是“错”。你写的理由是：“我觉得讲义不是这么说的。”我们来看讲义。')[0]
    assert out == '你判的是“错”。我们来看讲义。'


# ---------------------------------------------------------------- R16-21 话术（TC-237）
def test_endings_offers_and_fillers_removed():
    cases = {
        '列表可变。需要我用小例子演示它们的操作差异吗？': '列表可变。',
        '你可以试着写出来。需要我帮你检查某一步，或者解释其中某部分。': '你可以试着写出来。',
        '讲清楚了。你愿意再试一次吗？或者告诉我卡在哪个步骤，我帮你拆解。': '讲清楚了。',
        '先看例子。你想先试试哪一种？我可以帮你解释其中某一种的细节。': '先看例子。',
        '换个说法。还想看哪个角度的例子？比如和必选参数混用？': '换个说法。',
        '准备好了。有什么想开始的吗？': '准备好了。',
        '很好，你答对了！这说明你已经理解了参数解包。如果想进一步巩固，我可以帮你出一道小练习。需要吗？': '你答对了！',
        '可以哦～这样写就对了。': '可以这样写就对了。',
    }
    for src, want in cases.items():
        assert S.clean(src)[0] == want, src
    keep = ['你能说出 lst[1] 和 lst[2] 分别是什么吗？', '把代码贴出来我看看。', '需要我帮忙吗？']   # 要学生给出东西的提问保留；只剩一句时不删
    for t in keep:
        assert S.clean(t)[0] == t


def test_rule_has_no_example_sentence_and_no_ask_to_continue():
    from algorithms.agent import context as CTX
    assert '很多人都会卡住' not in S.RULE and '贴合他眼下处境' in S.RULE
    assert '要不要继续' not in CTX.RULES and '自己出题' in CTX.EXERCISE_FAILED


def test_repeated_opener_dropped():
    assert G.repeated_opener('这一步很多人都会卡住。我们换个思路。', ['这一步很多人都会卡住。先看例子。']) == ('我们换个思路。', True)
    assert G.repeated_opener('换个思路。', ['换个思路。先看例子。'])[1] is False          # 只有一句时不动


# ---------------------------------------------------------------- R16-20 对话里点名出题（TC-236）
def test_asks_exercise_by_words():
    yes = ['出一道练习', '出道判断题', '来一道选择题', '出一道写代码的题', '出一道读代码的题', '出一道关于默认参数的选择题',
           '再练一道', '我想做个练习', '给我出个题']
    no = ['不要出题了，讲讲切片', '列表和元组有什么区别？', '这道题出得好吗']
    assert all(G.asks_exercise(t) for t in yes) and not any(G.asks_exercise(t) for t in no)


def test_exercise_reply_keeps_only_a_line_about_the_card():
    code = {'kind': 'code', 'title': '判断数字正负零', 'statement': "写函数 sign(x)，返回 '正'、'负' 或 '零'。"}
    assert G.exercise_reply('写一个函数 `is_even(n)`，返回 `True` 当 `n` 是偶数', code, '条件判断')[0] == '这道题看的是条件判断。'
    ch = {'kind': 'choice', 'title': 'Python的特点是什么？', 'statement': '根据讲义，Python被强调的最核心特点是什么？',
          'tests': {'options': [{'key': 'A', 'text': '语法严格'}]}}
    assert G.exercise_reply('《Python的特点是什么？》根据讲义，Python被强调的最核心特点是什么？【1】', ch, 'Python 的特点')[1] >= 1
    good = '这一节主要介绍了Python的创始人、命名由来、发展动因【3】。'
    assert G.exercise_reply(good, ch, 'x') == (good, 0)
    opts = G.exercise_reply('来一道选择题：\nA. 甲\nB. 乙\n这道题看的是作用域。', ch, '作用域')[0]
    assert 'A.' not in opts and '甲' not in opts and '作用域' in opts
    noted = {**ch, 'kind_note': '这一节不太适合出判断题，出了一道选择题'}
    assert G.exercise_reply(good, noted, 'x')[0].startswith('这一节不太适合出判断题，出了一道选择题。')


def test_failed_reply_never_carries_a_question():
    out, ch = G.failed_reply('这里是一道读代码题：\n```python\nn = 5\n```\n1. 循环开始前 n 是多少？', '循环')
    assert ch and '```' not in out and out.startswith('这次没出好题')
    assert G.failed_reply('这次没出好题，可以再点一次。', '循环') == ('这次没出好题，可以再点一次。', False)


def test_card_text_and_judge_wording():
    t = {'options': [{'key': 'A', 'text': "['c', 'python']"}, {'key': 'B', 'text': "['python', 'java']"}], 'answer': 'B'}
    s = P.card_text('choice', '列表切片结果判断', "已知 lst = ['c', 'python', 'java', 'go']，lst[-3:-1] 是？", t)
    assert s.startswith('这道题以练习卡片为准，点评只讲这一道') and "B. ['python', 'java']" in s
    j = P.judge(None, 'judge', '陈述', {'answer': 'T', 'src': [1]}, 'F')
    assert '学生选的是“错”' in j['detail'] and '判为' not in j['detail']


# ---------------------------------------------------------------- R16-23 出题质量（TC-239）
def test_strip_tags_outside_code():
    assert P.strip_tags('（填具体含义）[src: 1]') == '（填具体含义）'
    assert P.strip_tags('讲义说[4][5][6]这样【2】') == '讲义说这样'
    assert P.strip_tags('写出 [____] 的值') == '写出 ____ 的值'
    assert P.strip_tags('执行 lst[1] 后，`a[1]` 是') == '执行 lst[1] 后，`a[1]` 是'


def test_focus_third_kind_and_literal_problems():
    assert P.focus_of('出一道关于默认参数的判断题') == '默认参数' and P.focus_of('出一道练习') == ''
    assert P.try_kinds(['read', 'choice', 'fill']) == ['read', 'choice', 'judge']
    assert P.try_kinds(['judge', 'choice', 'fill']) == ['judge', 'choice', 'fill']
    assert '拼写' in P.literal_problem({'kind': 'judge', 'statement': '字典的 popitem() 方法名称中不包含字母‘s’', 'tests': {'answer': 'T'}})
    assert '唯一' in P.literal_problem({'kind': 'judge', 'statement': '列表是唯一可变的序列', 'tests': {'answer': 'F'}})
    assert P.literal_problem({'kind': 'judge', 'statement': '列表是可变的', 'tests': {'answer': 'T'}}) is None


def _run(code, timeout):
    r = subprocess.run([sys.executable, '-I', '-c', code], capture_output=True, text=True, timeout=timeout, check=False)
    return {'ok': r.returncode == 0, 'stdout': r.stdout, 'stderr': r.stderr, 'timeout': False}


def test_read_code_question_is_run():
    st = '下面代码输出什么？\n```python\ns = "hello world"\nprint("lo wo" in s)\nprint("" in s)\n```'
    opts = [{'key': 'A', 'text': '`True True`'}, {'key': 'B', 'text': 'True False'}]
    assert '和答案 B 不符' in P.check_read(_run, {'kind': 'choice', 'statement': st, 'tests': {'answer': 'B', 'options': opts}})
    assert P.check_read(_run, {'kind': 'choice', 'statement': st, 'tests': {'answer': 'A', 'options': opts}}) is None
    undefined = {'kind': 'choice', 'statement': '```python\nprint(quadratic_equation(1, 2, 1))\n```', 'tests': {}}
    assert '不能单独运行' in P.check_read(_run, undefined)
    assert P.check_read(_run, {'kind': 'choice', 'statement': '```python\nprint "hi"\n```', 'tests': {}}) is None   # Python 2 写法不运行
    assert P.check_read(None, undefined) is None                                                                 # 没有沙箱时放行
