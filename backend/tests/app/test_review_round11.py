"""第 11 轮（R11-01～03 的应用层部分）：一键处理拿处理意见漏了的单条重问；仍没处理成的不停用，留在“这次没处理成”，
可以再处理一次（只跑这些条目，上一次的意见照常显示）；讲义可能写错的单列，教师选按讲义、按建议改或停用；
误解按“讲义里有没有能纠正它的一句话”核对。"""
import time

from sqlalchemy import select

from app.db.models import AdminLog, Claim, ClaimProposal, Misconception
from tests.app.test_claim_review import _accept, _run
from tests.app.test_lecture_api import API, container, kb, upload, wait  # noqa: F401  container、kb 是夹具

NOTES = """# 标记讲义

## 戊组【漏答】

这一节讲的内容用来测试整批处理时漏了条目、单条重问能拿到的情况。这里有足够长的一段话，让知识整理能够引用它，并且覆盖到全部段落。

## 己组【总漏】

这一节讲的内容用来测试怎么问都漏掉的条目。这里有足够长的一段话，让知识整理能够引用它，并且覆盖到全部段落。

## 庚组【写错】

这一节讲的内容用来测试讲义本身写错的情况。这里有足够长的一段话，让知识整理能够引用它，并且覆盖到全部段落。

## 辛组【纠不了】

这一节讲的内容用来测试讲义里没有能纠正误解的原文。这里有足够长的一段话，让知识整理能够引用它，并且覆盖到全部段落。
"""


def _items(res, prefix):
    return [x for x in res['items'] if x['topic'].startswith(prefix)]


def _wait(client, vid, timeout=60):
    t0 = time.time()
    while time.time() - t0 < timeout:
        out = client.get(f'{API}/lecture-versions/{vid}/review').json()
        if out['task']['status'] not in ('queued', 'running', 'paused'):
            return out
        time.sleep(0.1)
    raise AssertionError('处理超时')


def test_missing_items_retry_unprocessed_and_reprocess(kb):  # noqa: F811
    """TC-196（R11-02）：漏了的单条重问；仍漏的归“这次没处理成”（保持待确认、不计入先停用、接受时跳过），
    记下原因；再处理一次只跑这些条目，上一次的意见照常显示。"""
    client, cid, _ = kb
    vid = upload(client, cid, NOTES, name='标记.md').json()['version_id']
    assert wait(client, vid)['status'] == 'ready'
    res = _run(client, vid)
    got = _items(res, '戊组')
    assert got and all(not x['hold'] and x['outcome'] != 'needs_you' for x in got)        # 单条重问拿到了
    lost = _items(res, '己组')
    assert lost and all(x['hold'] == 'retry' and x['outcome'] == 'needs_you' and not x['fallback'] for x in lost)
    assert all(x['fail'] == {'step': 'propose', 'kind': 'missing', 'tries': 2} and x['why'] == '这次没处理成' for x in lost)
    assert res['counts']['retry'] == len(lost) and res['counts']['fallback'] == sum(x['fallback'] for x in res['items'])
    out = _accept(client, vid)
    with client.container.db.tx() as s:                     # 接受时跳过，条目仍是待确认
        for x in lost:
            M = Claim if x['kind'] == 'claim' else Misconception
            assert s.get(M, x['claim_id']).status == 'pending'
            assert s.get(ClaimProposal, x['id']).status == 'proposed'
        for x in lost:                                       # 模型这次能答上了
            M = Claim if x['kind'] == 'claim' else Misconception
            c = s.get(M, x['claim_id'])
            c.text = c.text.replace('【总漏】', '')
    n_before = len(out['items'])
    r = client.post(f'{API}/lecture-versions/{vid}/review/retry')
    assert r.status_code == 202, r.text
    mid = r.json()
    assert mid['items'] and len(mid['items']) == n_before - len(lost)      # 上一次的意见照常显示，没处理成的那几条换成新的
    again = _wait(client, vid)
    assert len(again['items']) == n_before
    new = _items(again, '己组')
    assert new and all(not x['hold'] for x in new) and {x['claim_id'] for x in new} == {x['claim_id'] for x in lost}
    assert all(x['status'] == 'accepted' for x in again['items'] if x['id'] in {y['id'] for y in out['items'] if y['status'] == 'accepted'})
    with client.container.db.tx() as s:                     # 失败记录留在原任务（作废），日志里有原因
        olds = [s.get(ClaimProposal, x['id']) for x in lost]
        assert all(p.status == 'reverted' and p.task_id != again['task']['id'] for p in olds)
        log = s.scalars(select(AdminLog).where(AdminLog.action == 'lecture.review.retry')).all()
        assert log and '"missing"' in log[-1].detail_json
    _accept(client, vid)
    with client.container.db.tx() as s:
        for x in new:
            M = Claim if x['kind'] == 'claim' else Misconception
            assert s.get(M, x['claim_id']).status != 'pending' or x['outcome'] == 'rewritten'


def test_suspect_lecture_errors_teacher_decides(kb):  # noqa: F811
    """TC-197（R11-03）：讲义可能写错的单列，带建议的写法，不计入先停用、接受时跳过；教师选按讲义、按建议改、停用，选完立即生效。"""
    client, cid, _ = kb
    vid = upload(client, cid, NOTES, name='标记.md').json()['version_id']
    assert wait(client, vid)['status'] == 'ready'
    res = _run(client, vid)
    sus = [x for x in _items(res, '庚组') if x['kind'] == 'claim']
    assert len(sus) >= 2 and all(x['hold'] == 'suspect' and x['outcome'] == 'needs_you' and not x['fallback'] for x in sus)
    assert all(x['text'] and x['text'].endswith('（正确写法）') for x in sus)
    assert res['counts']['suspect'] == len(sus)
    _accept(client, vid)
    a, b = sus[0], sus[1]
    r = client.post(f'{API}/claim-proposals/{a["id"]}/decide', json={'choice': 'suggested'})
    assert r.status_code == 200, r.text
    r = client.post(f'{API}/claim-proposals/{b["id"]}/decide', json={'choice': 'lecture'})
    by = {x['id']: x for x in r.json()['items']}
    assert by[a['id']]['choice'] == 'suggested' and by[a['id']]['status'] == 'accepted'
    assert by[b['id']]['choice'] == 'lecture' and r.json()['counts']['suspect'] == len(sus) - 2
    with client.container.db.tx() as s:
        old = s.get(Claim, a['claim_id'])
        new = s.scalar(select(Claim).where(Claim.replaces_id == old.id))
        assert old.status == 'superseded' and new.text == a['text']
        assert s.get(Claim, b['claim_id']).status == 'confirmed' and s.get(Claim, b['claim_id']).text == b['before']
    assert client.post(f'{API}/claim-proposals/{a["id"]}/decide', json={'choice': 'disable'}).status_code == 409
    assert client.post(f'{API}/claim-proposals/{a["id"]}/decide', json={'choice': 'x'}).status_code == 422
    r = client.post(f'{API}/claim-proposals/{a["id"]}/revert')               # 选过的也能撤回
    assert r.status_code == 200
    with client.container.db.tx() as s:
        assert s.get(Claim, a['claim_id']).status == 'pending'


def test_misconceptions_checked_for_a_correcting_sentence(kb):  # noqa: F811
    """TC-198（R11-01）：误解按“讲义里有没有能纠正它的一句话”核对：能纠正的确认并记下段落，找不到的先停用。"""
    client, cid, _ = kb
    vid = upload(client, cid, NOTES, name='标记.md').json()['version_id']
    assert wait(client, vid)['status'] == 'ready'
    res = _run(client, vid)
    mus = [x for x in res['items'] if x['kind'] == 'misconception']
    ok = [x for x in mus if x['topic'].startswith(('戊组', '庚组'))]
    bad = [x for x in mus if x['topic'].startswith('辛组')]
    assert ok and all(x['outcome'] == 'confirmed' and x['source'] for x in ok)
    assert bad and all(x['outcome'] == 'disabled' and x['fallback'] and x['why'] == '讲义里没找到能纠正它的原文' for x in bad)
