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
