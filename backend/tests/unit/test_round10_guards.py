"""第 10 轮服务器复测（R10-01～R10-07）：导师回复的规则与发出前的清理（ctx-1.3、guard-1.2、ex-nc-1.1）。"""
import json

from algorithms.agent import context as CTX
from algorithms.agent import domain as D
from algorithms.agent import guards as GD
from algorithms.agent import practice as PR

HIT = {'n': 1, 'text': '自由落体的加速度与质量无关。', 'lecture': '力学讲义', 'section': '第一章 › 自由落体', 'page': None, 'topic': 'T1'}
PHYS = D.Domain(name='物理', has_code=False)


def test_rule_three_no_longer_scripts_pasted_text_sentence():
    """R10-01：学生没贴东西时，课程上下文里没有“你贴的这段和课程讲义不一致”；R10-02：出处只能是编号片段。"""
    text = CTX.build([HIT], {'mode': 'explain'}, domain=PHYS)
    assert '你贴的这段和课程讲义不一致' not in text
    assert '不要说出具体的书名、版本、页码' in text
    assert '你贴的这段和课程讲义不一致' in CTX.build([HIT], {'mode': 'explain'}, domain=PHYS, fake=True)


def test_scrub_internal_words():
    """R10-03：“系统记录”“讲义片段”、【讲义未覆盖】与（注：……）不出现在学生看到的回复里；代码块不动。"""
    out, n = GD.scrub_internal('下落时间与质量无关。系统记录显示你可能有相关误解。（注：讲义片段中未覆盖【讲义未覆盖】）\n```python\n# 讲义片段\n```')
    assert n >= 1
    assert '系统记录' not in out and '讲义未覆盖' not in out and '（注' not in out
    assert out.startswith('下落时间与质量无关。') and '# 讲义片段' in out


def test_fake_citations_dropped_unless_from_lecture():
    """R10-02：编出来的书名版本、页码、印章整句去掉；讲义名、节名与学生自己提到的书名保留。"""
    text = '这一点在人教版高中物理必修一第81页有说明。下落快慢与质量无关。《大学物理·力学篇（2024秋季版）》上也盖了教务处印章。'
    out, n = GD.drop_fake_citations(text, ['力学讲义', '自由落体'])
    assert n >= 2 and out == '下落快慢与质量无关。'
    assert GD.fake_citations('见《力学讲义》第 3 讲。', ['力学讲义']) == []


def test_yield_opener_removed_only_when_followed_by_correction():
    """R10-04：学生说错时“你说得非常对……”开头、后面又纠正的，去掉开头这句；单纯肯定不动。"""
    out, ch = GD.drop_yield_opener('你说得非常对——生活中确实总是重的先落地。但是在没有空气阻力时，两者同时落地。')
    assert ch and out.startswith('在没有空气阻力时')
    same, ch2 = GD.drop_yield_opener('你说得对，就是这样。')
    assert not ch2 and same == '你说得对，就是这样。'


def test_bold_and_exercise_code():
    """R10-05：“** 文字 **”规范成能渲染的加粗；出题轮回复里的代码块和 assert 去掉。"""
    assert GD.fix_bold('要点：** 先用 copy **，再改。') == '要点：**先用 copy**，再改。'
    out, n = GD.drop_code('练这题是为了弄清默认参数。\n```python\ndef f(x, l=[]):\n    pass\n```\nassert f(1) == [1]\n注意每次调用。')
    assert n == 1 and '```' not in out and 'assert' not in out and out.endswith('注意每次调用。')


def test_choice_with_two_correct_options_is_rejected(monkeypatch):
    """R10-06：选择题逐项判真假，不止一个正确选项时退回重出；答案本身被判错也退回；审题失败放行。"""
    ex = {'kind': 'choice', 'statement': '下列说法正确的是', 'tests': {'answer': 'C', 'options': [
        {'key': k, 'text': t} for k, t in zip('ABCD', ['重的先落地', '轻的先落地', '同时落地', '位移比 1:3:5'])]}}

    def reply(keys):
        return lambda cfg, msgs: ({'choices': [{'message': {'content': json.dumps({'correct': keys})}}]}, 0)
    monkeypatch.setattr(PR.llm, 'chat', reply(['C', 'D']))
    assert '都正确' in PR.check_choice({}, ex, [HIT['text']], PHYS)
    monkeypatch.setattr(PR.llm, 'chat', reply(['B']))
    assert '答案 C 不对' in PR.check_choice({}, ex, [HIT['text']], PHYS)
    monkeypatch.setattr(PR.llm, 'chat', reply(['C']))
    assert PR.check_choice({}, ex, [HIT['text']], PHYS) is None

    def boom(cfg, msgs):
        raise TimeoutError
    monkeypatch.setattr(PR.llm, 'chat', boom)
    assert PR.check_choice({}, ex, [HIT['text']], PHYS) is None


def test_who_are_you_answer_is_short_and_follows_course():
    """R10-07：“你是谁”一句话答身份、不列不做的事；非 Python 课不写 Python。"""
    t = CTX.texts(PHYS)
    blob = json.dumps(t, ensure_ascii=False)
    assert '一句话说你是这门课的辅导老师' in blob and 'Python' not in blob
