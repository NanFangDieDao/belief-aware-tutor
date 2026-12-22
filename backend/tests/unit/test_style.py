"""第 16 轮 R16-02、R16-04：说话方式规则进提示词，发出前删套话（TC-225）。"""
import re

from algorithms.agent import context as CTX
from algorithms.agent import domain as D
from algorithms.agent import exercise as EX
from algorithms.agent import practice as PR
from algorithms.agent import style as S

SCREENSHOT = ('好的，这道题紧扣讲义中明确列出的三个特点……这是检验你是否抓住关键信息的好机会。'
              '试试看，动手写一写，遇到卡点可以随时问我！')


def test_word_list_loads_and_compiles():
    r = S.rules()
    assert len(r['opener']) >= 1 and len(r['sentence']) >= 8 and len(r['ending']) >= 1
    assert all(isinstance(p, re.Pattern) for v in r.values() for p in v)


def test_screenshot_reply_is_cleaned():
    out, n = S.clean(SCREENSHOT)
    assert out == '这道题紧扣讲义中明确列出的三个特点。' and n == 3


def test_banned_phrases_removed_content_kept():
    cases = {
        '当然可以！for 循环依次取出列表里的元素，所以 i 先是 1。希望对你有帮助！还有其他问题吗？':
            'for 循环依次取出列表里的元素，所以 i 先是 1。',
        '这节讲了三个特点，挑一个最符合的。有问题随时问我。': '这节讲了三个特点，挑一个最符合的。',
        '好问题，切片不包含右端。': '切片不包含右端。',
        '别担心，这一步很多人都会卡住。先看看 i 的值。': '这一步很多人都会卡住。先看看 i 的值。',
        '我先看一下讲义再回答。讲义第 2 段说列表是可变的。': '讲义第 2 段说列表是可变的。',
        '这道题能帮你巩固切片的用法。注意右端不包含。': '注意右端不包含。',
    }
    for src, want in cases.items():
        assert S.clean(src)[0] == want, src


def test_code_untouched_and_plain_reply_unchanged():
    t = '先看这段：\n\n```python\nprint("好的，随时问我！")\n```\n\n输出是一行字。'
    assert S.clean(t) == (t, 0)
    plain = '闭包记住的是外层变量本身，不是创建时的值。所以三个函数都返回 2。'
    assert S.clean(plain) == (plain, 0)
    assert S.clean('`好的` 是一个字符串。')[0] == '`好的` 是一个字符串。'


def test_all_boilerplate_keeps_original():
    assert S.clean('好问题！')[0] == '好问题！'


def test_exclamations_toned_down():
    assert S.tone_down('对！就是这样！') == '对。就是这样。'
    assert S.tone_down('对！') == '对！'


def test_rule_in_tutor_and_exercise_prompts():
    for d in (D.DEFAULT, D.of('物理', False)):
        t = CTX.texts(d)
        assert S.RULE in t['rules']
        ex = t['mode']['exercise']
        assert '不讲为什么要练' in ex and '不加鼓励' in ex and '随时问我' in ex and '好的' in ex
        assert '鼓励学生' not in ex and '为什么练这道题' not in ex
    assert '{style_rule}' in PR.MAKE and '{style_rule}' in EX.MAKE


def test_exercise_hints_cleaned():
    obj = {'kind': 'short', 'title': '切片', 'statement': '说说切片为什么不包含右端。',
           'points': [{'text': '右端是开区间', 'hint': '好的，想想 a[0:2] 有几个元素。加油！', 'src': [1]},
                      {'text': '长度等于两端之差', 'hint': '算算长度。', 'src': [1]}],
           'explain': '切片左闭右开，长度等于两端之差。希望对你有帮助！'}
    ex, problem = PR.sanitize(obj, 1, 'short')
    assert problem is None, problem
    assert ex['tests']['points'][0]['hint'] == '想想 a[0:2] 有几个元素。'
    assert ex['tests']['explain'] == '切片左闭右开，长度等于两端之差。'
