"""第 16 轮复看九（R16-33～R16-36）的单元测试（TC-246～TC-249）。"""
import json

from algorithms import llm_shim as llm
from algorithms.agent import context as CTX
from algorithms.agent import domain as D
from algorithms.agent import guards as G
from algorithms.agent import practice as P
from algorithms.agent import style as S

CH = {'kind': 'choice', 'title': 'Python火起来的原因', 'statement': 'Python 近年流行的主要原因是哪一项？',
      'tests': {'options': [{'key': 'A', 'text': '社区生态'}]}}


# ---------------------------------------------------------------- R16-33 出题轮回复里的另一道题（TC-246）
def test_exercise_reply_drops_another_question():
    said = '《Python名字的由来》根据讲义，吉多·范罗苏姆选择‘Python’作为语言名称的主要原因是什么？'
    out, n = G.exercise_reply(said, CH, '0.1.1 Python 的昨天、今天和明天')
    assert out == '这道题出自「0.1.1 Python 的昨天、今天和明天」。' and n == 1


def test_ask_sentence():
    assert G.ask_sentence('吉多选择这个名字的主要原因是什么？')
    assert G.ask_sentence('《Python名字的由来》讲的是命名。')
    assert not G.ask_sentence('Python 的名字来自一个喜剧团体。')


def test_failed_reply_drops_question_sentences():
    out, _ = G.failed_reply('循环可以重复执行一段代码。那么它什么时候停下来？', 'while 循环')
    assert '？' not in out and out.startswith('while 循环这一节暂时出不了题')


# ---------------------------------------------------------------- R16-34 第一句固定格式（TC-247）
def test_section_line_uses_the_real_title():
    assert G.section_line('第0章预备 › 0.1.1 Python 的昨天、今天和明天') == '这道题出自「0.1.1 Python 的昨天、今天和明天」。'
    assert G.section_line('2.3条件语句【1】') == '这道题出自「2.3 条件语句」。'
    ex = {**CH, 'section': 'while 循环', 'kind_note': '这一节不太适合出读代码题，出了一道选择题'}
    assert G.exercise_reply('这道题出自 Python 的历史现状未来这一节【2】。', ex, '别的名字')[0] == \
        '这一节不太适合出读代码题，出了一道选择题。这道题出自「while 循环」。'


# ---------------------------------------------------------------- R16-35 只说了要题；换题型（TC-248）
def test_generic_request():
    for q in ['出一道读代码的题', '出道判断题', '再出一道题', '给我出个练习吧', '出一道这一节的题']:
        assert P.generic_request(q), q
    for q in ['来一道关于默认参数的选择题', '出一道 while 循环的题', '出一道列表切片的判断题']:
        assert not P.generic_request(q), q


def test_fallback_kind_does_not_carry_the_named_kind():
    seen = []

    def chat(cfg, messages):
        seen.append(messages[-1]['content'])
        body = {'kind': 'choice', 'title': '循环', 'statement': 'while 循环什么时候结束？', 'answer': 'A', 'src': [1],
                'options': [{'key': 'A', 'text': '条件为假'}, {'key': 'B', 'text': '执行一次后'}, {'key': 'C', 'text': '永不'}],
                'explain': '条件为假时结束。'}
        if cfg.get('step') != 'exercise':
            body = {'correct': ['A']}
        return {'choices': [{'message': {'content': json.dumps(body, ensure_ascii=False)}}]}, 0.1
    with llm.use(chat):
        ex, _meta = P.make({}, 'while 循环', '基础', ['while 条件为假时结束。'], request='出一道读代码的题', kind='choice')
    assert ex is not None and '（这次请出选择题）' in seen[0] and '出一道读代码的题' not in seen[0]
    with llm.use(chat):
        P.make({}, '参数', '基础', ['默认参数在定义时求值。'], request='出一道关于默认参数的判断题', kind='choice')
    assert any('（这次请出选择题）关于默认参数的题' in x for x in seen)


def test_failed_line_without_kind_after_all_kinds_tried():
    assert G.failed_line('while 循环', '', '', '') == 'while 循环这一节暂时出不了题，可以换一节，或者直接说哪里不明白。'


# ---------------------------------------------------------------- R16-36 规则与话术（TC-249）
def test_rule_5_no_submittable_function():
    assert '哪怕只有一两行也不给' in CTX.RULES and '说了不能给，后面就不要再给' in CTX.RULES
    phys = CTX.texts(D.Domain(name='物理', has_code=False))['rules']
    assert '函数' not in phys and '代码' not in phys and '说了不能给，后面就不要再给' in phys


def test_offer_and_praise_words():
    assert S.clean('这说明你已经理解：`lst[-3:-1]` 中，-3 是开始位置。')[0] == '`lst[-3:-1]` 中，-3 是开始位置。'
    assert S.clean('我查不了实时天气。需要帮忙写个天气查询的小程序也可以告诉我。')[0] == '我查不了实时天气。'
    assert S.clean('命名空间是名字到对象的映射。如果后续在命名空间、类有不清楚的地方，我会帮你理清楚。')[0] == '命名空间是名字到对象的映射。'
    keep = '如果切片的结束位置写成 -1，最后一个元素不会取到。'
    assert S.clean(keep)[0] == keep


def test_coded_topic_for_read_questions():
    from algorithms.agent.orchestrator import AgentDeps, _coded_topic
    d = AgentDeps(fg=None, review_cfg={}, search=None, run_code=None, sandbox=None, code_of={}, names={},
                  order=['u1', 'u2', 'u3', 'u4'], coded=['u3', 'u4'])
    assert _coded_topic(d, 'u3') == 'u3'                 # 这一节就有代码
    assert _coded_topic(d, 'u1') == 'u3'                 # 往后第一个带代码的
    d.progress = [{'topic': 'u4', 'at': None}]
    assert _coded_topic(d, 'u1') == 'u4'                 # 学生学过的带代码的节优先
    d.coded = []
    assert _coded_topic(d, 'u1') == 'u1'
