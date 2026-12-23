"""第 16 轮 R16-01：先按知识点选题型、判断题、读代码题、出完题的对题检查（TC-223）。"""
import json

from algorithms.agent import domain as D
from algorithms.agent import practice as PR

PY = D.of('Python', True)
PHYS = D.of('物理', False)
FEATURES = ['Python 的特点：简单、开发快、开放。Python 语法接近自然语言，标准库丰富，源代码开放。']

# 用户截图里那道题：把讲义里的三个词写死，用字符串比较“答题”
BAD_REF = '''def is_python_characteristic(s):
    return s in ("简单", "开发快", "开放")
'''
BAD_REF2 = '''def is_python_characteristic(s):
    if s == "简单" or s == "开发快":
        return True
    return s == "开放"
'''


def reply(obj):
    return {'choices': [{'message': {'content': json.dumps(obj, ensure_ascii=False)}}]}, 0.1


def fake_llm(monkeypatch, answers: dict, seen: list | None = None):
    """按调用步骤给出固定回答；没给的步骤当作调用失败。"""
    def chat(cfg, msgs):
        if seen is not None:
            seen.append((cfg['step'], msgs[-1]['content']))
        if cfg['step'] not in answers:
            raise RuntimeError('no answer')
        a = answers[cfg['step']]
        return reply(a(msgs) if callable(a) else a)
    monkeypatch.setattr(PR.llm, 'chat', chat)


# ---------------------------------------------------------------- 选题型
def test_concept_topic_never_gets_code_when_model_is_down(monkeypatch):
    fake_llm(monkeypatch, {})
    got = PR.pick_kinds({}, 'Python 的特点', FEATURES, '', PY)
    assert got['kinds'][0] in ('choice', 'judge') and 'code' not in got['kinds'] and got['source'] == 'guess'


def test_code_topics_get_code_or_reading(monkeypatch):
    fake_llm(monkeypatch, {})
    for name in ('for 循环', '列表切片', '可变默认参数'):
        assert PR.pick_kinds({}, name, ['讲义'], '', PY)['kinds'][:2] == ['code', 'read'], name


def test_model_ranking_is_used_and_filtered(monkeypatch):
    seen = []
    fake_llm(monkeypatch, {'exercise_kind': {'kinds': ['judge', 'choice', 'nonsense']}}, seen)
    got = PR.pick_kinds({}, 'Python 的特点', FEATURES, '', PY)
    assert got['kinds'][:2] == ['judge', 'choice'] and got['source'] == 'model'
    prompt = seen[0][1]
    assert '编程题（code）' in prompt and '读代码题（read）' in prompt and '不出编程题' in prompt


def test_course_without_code_offers_no_code_kinds(monkeypatch):
    seen = []
    fake_llm(monkeypatch, {'exercise_kind': {'kinds': ['code', 'fill']}}, seen)
    got = PR.pick_kinds({}, '自由落体', ['讲义'], '', PHYS)
    assert got['kinds'][0] == 'fill' and not {'code', 'read'} & set(got['kinds'])
    assert '（code）' not in seen[0][1]


def test_student_named_kind_comes_first(monkeypatch):
    fake_llm(monkeypatch, {'exercise_kind': {'kinds': ['code']}})
    for text, kind in (('出道判断题', 'judge'), ('来个选择题吧', 'choice'), ('我想写代码', 'code'), ('出一道读代码题', 'read'),
                       ('给我一道填空', 'fill')):
        got = PR.pick_kinds({}, 'for 循环', ['讲义'], text, PY)
        assert got['kinds'][0] == kind and got['wanted'] == kind and got['source'] == 'student', text


def test_student_wants_code_in_course_without_code(monkeypatch):
    fake_llm(monkeypatch, {})
    got = PR.pick_kinds({}, '自由落体', ['讲义'], '我想写代码练练', PHYS)
    assert got['kinds'][0] == 'short' and got['wanted'] == 'code' and got['note'] == '这门课不写代码，换成了一道简答题'


def test_same_section_does_not_repeat_kind(monkeypatch):
    seen = []
    fake_llm(monkeypatch, {'exercise_kind': {'kinds': ['choice', 'judge']}}, seen)
    got = PR.pick_kinds({}, 'Python 的特点', FEATURES, '', PY, recent=['fill', 'choice'])
    assert got['kinds'][0] == 'judge'
    assert '这一节最近出过：填空题、选择题' in seen[0][1]


# ---------------------------------------------------------------- 判断题
def test_judge_exercise_made_checked_and_graded(monkeypatch):
    made = {'kind': 'judge', 'title': 'Python 是编译型语言吗', 'statement': 'Python 程序要先编译成机器码才能运行。',
            'answer': False, 'src': [1], 'explain': 'Python 是解释执行的。'}
    seen = []
    fake_llm(monkeypatch, {'exercise': made, 'exercise_check': {'verdict': 'false'}}, seen)
    ex, meta = PR.make({}, 'Python 的特点', '基础', FEATURES, '出道判断题', PY, kind='judge')
    assert ex is not None and ex['kind'] == 'judge' and ex['tests']['answer'] == 'F' and meta['attempts'] == 1
    assert '（这次请出判断题）' in seen[0][1]
    assert PR.view('judge', ex['tests']) == {'options': [{'key': 'T', 'text': '对'}, {'key': 'F', 'text': '错'}]}
    assert PR.items('judge', ex['tests']) == ['正确答案：错']
    right = PR.judge(None, 'judge', ex['statement'], ex['tests'], {'pick': 'F', 'reason': '它是解释执行的'})
    wrong = PR.judge(None, 'judge', ex['statement'], ex['tests'], 'T')
    assert right['passed'] == 1 and '学生写的理由：它是解释执行的' in right['detail']
    assert wrong['passed'] == 0 and '这题答案是“错”，学生选的是“对”' in wrong['detail']
    assert PR.result_text('judge', 1, 1) == '判对了' and PR.result_text('judge', 0, 1) == '判错了'


def test_judge_with_wrong_answer_or_unclear_statement_is_redone(monkeypatch):
    made = {'kind': 'judge', 'title': '判一判', 'statement': 'Python 是开源的。', 'answer': False, 'src': [1]}
    fake_llm(monkeypatch, {'exercise': made, 'exercise_check': {'verdict': 'true'}})
    ex, meta = PR.make({}, 'Python 的特点', '基础', FEATURES, kind='judge')
    assert ex is None and meta['attempts'] == 2 and '按讲义这句话是对的' in meta['problems'][0]
    fake_llm(monkeypatch, {'exercise': {**made, 'answer': True}, 'exercise_check': {'verdict': 'unclear'}})
    ex, meta = PR.make({}, 'Python 的特点', '基础', FEATURES, kind='judge')
    assert ex is None and '对错说不清' in meta['problems'][0]


def test_reading_exercise_needs_code_in_statement(monkeypatch):
    no_code = {'kind': 'choice', 'title': '读一读', 'statement': '下面哪种说法对？', 'src': [1], 'answer': 'A',
               'options': [{'key': 'A', 'text': '2'}, {'key': 'B', 'text': '3'}, {'key': 'C', 'text': '4'}]}
    fake_llm(monkeypatch, {'exercise': no_code, 'exercise_check': {'correct': ['A']}})
    ex, meta = PR.make({}, 'for 循环', '基础', ['讲义'], kind='read')
    assert ex is None and '题干里要有一小段代码' in meta['problems'][0]
    ok = {**no_code, 'statement': '下面的代码输出什么？\n```python\nfor i in range(2):\n    print(i)\n```'}
    fake_llm(monkeypatch, {'exercise': ok, 'exercise_check': {'correct': ['A']}})
    ex, _ = PR.make({}, 'for 循环', '基础', ['讲义'], kind='read')
    assert ex is not None and ex['kind'] == 'choice'


# ---------------------------------------------------------------- 对题检查
def test_hardcoded_lecture_words_fail_fit_without_asking_model(monkeypatch):
    calls = []
    fake_llm(monkeypatch, {'exercise_fit': {'fits': True}}, calls)
    for ref in (BAD_REF, BAD_REF2):
        assert sorted(PR.hardcoded_text(ref, FEATURES)) == sorted(['简单', '开发快', '开放'])
        why = PR.check_fit({}, {'kind': 'code', 'title': '判断特点', 'statement': '写 is_python_characteristic(s)', 'reference': ref,
                                'tests': []}, 'Python 的特点', FEATURES, PY)
        assert why and '写死在代码里' in why
    assert calls == []


def test_real_code_exercise_is_not_flagged():
    ref = 'def evens(xs):\n    return [x for x in xs if x % 2 == 0]\n'
    assert PR.hardcoded_text(ref, ['列表推导式可以按条件筛选元素']) == []
    msg = 'def greet(name):\n    return "你好，" + name\n'          # 字符串只是输出，不参与比较
    assert PR.hardcoded_text(msg, ['你好，世界']) == []


def test_model_fit_verdict(monkeypatch):
    ex = {'kind': 'choice', 'title': '选一选', 'statement': '讲义第一句是什么？', 'reference': 'A',
          'tests': {'options': [{'key': 'A', 'text': 'x'}], 'answer': 'A'}}
    seen = []
    fake_llm(monkeypatch, {'exercise_fit': {'fits': False, 'why': '只考背原句'}}, seen)
    assert PR.check_fit({}, ex, 'Python 的特点', FEATURES, PY) == '只考背原句'
    assert '讲义第一句是什么？' in seen[0][1] and 'Python 的特点' in seen[0][1]
    fake_llm(monkeypatch, {'exercise_fit': {'fits': True, 'why': ''}})
    assert PR.check_fit({}, ex, 'Python 的特点', FEATURES, PY) is None
    fake_llm(monkeypatch, {})                                        # 审题调用失败：放行
    assert PR.check_fit({}, ex, 'Python 的特点', FEATURES, PY) is None
