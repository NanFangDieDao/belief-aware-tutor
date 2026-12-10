"""练题入口（第 8 轮 N8-00；TC-166、TC-167）。

- TC-166 规划的 practice 只取检索到的知识点，出题、点评提交、闲聊的轮次不给；系统按轮次间隔把关：
  上一轮有入口或练习时不给，同一知识点 4 轮内给过入口或出过练习不再给，提交轮、出题请求轮、讲义未覆盖的轮次不给；
  知识点须是这一轮或上一轮回复引用过的（R8-14）。
- TC-167 模拟模型下一段对话：学生说“懂了”后回复下面有“练一道：节名”，节属于学生能学的讲义；连续两轮不重复出现；
  点入口与学习进度的“练一练”一样就这一节出题（出题轮不再给入口）；闲聊与提交轮没有入口。
"""
import json

from algorithms.agent import plan as PL
from app.db.models import Section, Turn
from app.services.tutor import offer_topic
from tests.app.test_tutor_api import API, container, new_conv, read_stream, ready, turn  # noqa: F401


def test_plan_practice_sanitize():
    """TC-166（一）"""
    hits = [{'n': 1, 'topic': 'DF', 'lecture': 'L', 'section': 's', 'text': 'x'}]
    ok = PL.sanitize({'kind': 'study', 'mode': 'explain', 'practice': 'DF'}, hits, [])
    assert ok['practice'] == 'DF'
    assert PL.sanitize({'kind': 'study', 'mode': 'explain', 'practice': 'ZZ'}, hits, [])['practice'] is None
    assert PL.sanitize({'kind': 'study', 'mode': 'review_code', 'practice': 'DF'}, hits, [])['practice'] is None
    assert PL.sanitize({'kind': 'study', 'mode': 'exercise', 'exercise': {'topic': 'DF'}, 'practice': 'DF'}, hits, [])['practice'] is None
    assert PL.sanitize({'kind': 'talk', 'mode': 'chat', 'practice': 'DF'}, hits, [])['practice'] is None
    assert PL.sanitize('坏', hits, [])['practice'] is None


def test_offer_gate():
    """TC-166（二）"""
    plan = {'practice': 'DF'}
    base = {'kind': 'message', 'origin': 'live', 'seq': 10, 'agent0': {}, 'recent': {}, 'prev_cited': {'DF'}}
    assert offer_topic(plan, base, {}, {}) == 'DF'
    # R8-14：入口知识点须是这一轮或上一轮回复引用过的
    cited = {'hits': [{'n': 1, 'topic': 'DF'}, {'n': 2, 'topic': 'RP'}], 'cited': [1]}
    assert offer_topic(plan, {**base, 'prev_cited': set()}, cited, {}) == 'DF'
    assert offer_topic({'practice': 'RP'}, {**base, 'prev_cited': set()}, cited, {}) is None       # 只检索到、没引用
    assert offer_topic(plan, {**base, 'prev_cited': set()}, {}, {}) is None
    assert offer_topic({'practice': None}, base, {}, {}) is None
    assert offer_topic(plan, {**base, 'kind': 'submission'}, {}, {}) is None
    assert offer_topic(plan, {**base, 'origin': 'eval'}, {}, {}) is None
    assert offer_topic(plan, {**base, 'agent0': {'request': {'exercise': {'topic': 'DF'}}}}, {}, {}) is None
    assert offer_topic(plan, base, {'exercise': {'topic': 'DF'}}, {}) is None
    assert offer_topic(plan, base, {}, {'uncovered': True}) is None
    assert offer_topic(plan, {**base, 'recent': {9: {'XX'}}}, {}, {}) is None          # 上一轮有入口或练习
    assert offer_topic(plan, {**base, 'recent': {7: {'DF'}, 9: set()}}, {}, {}) is None  # 同一知识点 4 轮内给过
    assert offer_topic(plan, {**base, 'recent': {7: {'XX'}, 9: set()}}, {}, {}) == 'DF'


def _offer(sc, cid, text):
    tid, ev = turn(sc, cid, text)
    return tid, ev[-1]['data'].get('offer')


def test_offer_in_conversation(ready):  # noqa: F811
    """TC-167"""
    client, s1, _s2 = ready
    c = client.container
    cid = new_conv(s1)['id']
    _t, off = _offer(s1, cid, '默认列表每次调用都会重新创建吧？')
    assert off is None
    t2, off = _offer(s1, cid, '懂了，默认列表只在定义函数时创建一次')
    assert off and off['title'] and set(off) == {'section_id', 'title'}
    with c.db.tx() as s:
        sec = s.get(Section, off['section_id'])
        assert sec is not None and sec.topic_id is not None
        assert json.loads(s.get(Turn, t2).agent_json)['offer']['section_id'] == sec.id
    _t, again = _offer(s1, cid, '懂了，默认列表只在定义函数时创建一次')
    assert again is None                                              # 上一轮刚给过，不连续出现
    # 点入口：就这一节出题，出题这一轮不再给入口
    r = s1.post(f'{API}/conversations/{cid}/exercises', json={'section_id': off['section_id']})
    assert r.status_code == 202, r.text
    ev = read_stream(s1, r.json()['turn_id'])
    assert ev[-1]['data']['exercise'] and ev[-1]['data'].get('offer') is None
    _t, off3 = _offer(s1, cid, '你好呀')
    assert off3 is None                                               # 闲聊
    # 重新打开对话时入口仍在原来那一轮（前端只在最新一轮显示）
    v = s1.get(f'{API}/conversations/{cid}').json()
    assert [x['seq'] for x in v['turns'] if x.get('offer')] == [2]
