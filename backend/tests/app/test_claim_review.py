"""一键处理待确认（第 8 轮 N8-07；TC-149、150；第 10 轮 U10-01：TC-182、183）：模型逐条给出处理意见并验证，教师接受之前不改动说法；
接受时可以去掉个别条目，后台分批生效，一次生成课程知识新版本；接受后的每一条仍可单独撤回。
处理完不留“还要你看”：验证没通过的按原文再核对一次，仍不行的先停用并写明原因，可整组恢复。"""
import time

from app.db.models import Task
from tests.app.test_lecture_api import API, container, imported, kb, upload, wait  # noqa: F401  container、kb 是夹具

MARKED = """# 标记讲义

## 甲组【停用】

这一节讲的内容用来测试建议停用。这里有足够长的一段话，让知识整理能够引用它，并且覆盖到全部段落。

## 乙组【拿不准】

这一节讲的内容用来测试拿不准的情况。这里有足够长的一段话，让知识整理能够引用它，并且覆盖到全部段落。

## 丙组【改写】

这一节讲的内容用来测试改写说法的情况。这里有足够长的一段话，让知识整理能够引用它，并且覆盖到全部段落。

## 丁组【拿不准】【无据】

这一节讲的内容用来测试先停用的情况。这里有足够长的一段话，让知识整理能够引用它，并且覆盖到全部段落。
"""


def _run(client, vid, timeout=60):
    r = client.post(f'{API}/lecture-versions/{vid}/review')
    assert r.status_code == 202, r.text
    t0 = time.time()
    while time.time() - t0 < timeout:
        out = client.get(f'{API}/lecture-versions/{vid}/review').json()
        if out['task']['status'] not in ('queued', 'running', 'paused'):
            return out
        time.sleep(0.1)
    raise AssertionError('处理超时')


def _accept(client, vid, exclude=(), timeout=60):
    """接受处理意见（U10-01）：后台分批生效，等到生效完。"""
    r = client.post(f'{API}/lecture-versions/{vid}/review/accept', json={'exclude': list(exclude)})
    assert r.status_code == 202, r.text
    t0 = time.time()
    while time.time() - t0 < timeout:
        out = client.get(f'{API}/lecture-versions/{vid}/review').json()
        if not out['accept'] or out['accept']['status'] not in ('queued', 'running', 'paused'):
            return out
        time.sleep(0.1)
    raise AssertionError('生效超时')


def _pending(client, vid):
    return client.get(f'{API}/lecture-versions/{vid}/review').json()['pending']


def _kb_n(client, cid):
    return client.get(f'{API}/courses/{cid}/kb-versions').json()[0]['n']


def test_review_accept_exclude_and_revert(kb):  # noqa: F811
    """TC-149：接受前说法不变；接受时去掉的条目保持待确认；接受后台分批生效、一次出新版本；接受后可撤回。
    （kb-2.1 起导入时跑不通的验证代码已改按原文核对，这份讲义不再有待确认的验证代码。）"""
    client, cid, out, _v = imported(kb)
    vid = out['version_id']
    before = client.get(f'{API}/lecture-versions/{vid}/review').json()
    assert before['task'] is None and before['pending'] > 0
    n0 = before['pending']
    res = _run(client, vid)
    assert res['task']['status'] == 'done'
    assert len(res['items']) == n0
    c = client.container                                                    # U9-11：处理没完成（含轮转放回队尾）时不给半批意见
    with c.db.tx() as s:
        s.get(Task, res['task']['id']).status = 'queued'
    mid = client.get(f'{API}/lecture-versions/{vid}/review').json()
    assert mid['items'] == [] and sum(mid['counts'].values()) == 0
    with c.db.tx() as s:
        s.get(Task, res['task']['id']).status = 'done'
    assert all(x['status'] == 'proposed' for x in res['items'])
    assert _pending(client, vid) == n0                                      # 接受之前不改动说法
    mu = next((x for x in res['items'] if x['kind'] == 'misconception' and x['outcome'] == 'confirmed'), None)

    kv = _kb_n(client, cid)
    usable = [x for x in res['items'] if x['outcome'] != 'needs_you']
    skip = usable[0]['id']
    acc = _accept(client, vid, [skip])
    assert acc['accept']['status'] == 'done' and acc['accept']['done'] == acc['accept']['total'] == len(usable) - 1
    st = {x['id']: x['status'] for x in acc['items']}
    assert st[skip] == 'reverted'
    assert all(st[x['id']] == 'accepted' for x in usable[1:])
    assert acc['pending'] == n0 - (len(usable) - 1)
    assert _kb_n(client, cid) == kv + 1                                      # 一次接受只生成一个新版本

    if mu and mu['id'] != skip:                                              # 待确认的误解确认后记下能纠正它的段落
        m = next(x for x in client.get(f'{API}/topics/{mu["topic_id"]}').json()['misconceptions'] if x['code'] == mu['code'])
        assert m['status'] == 'confirmed' and m['src'] == [1]

    one = next(x for x in usable[1:] if x['kind'] == 'claim')
    topic = client.get(f'{API}/topics/{one["topic_id"]}').json()
    assert next(c for c in topic['claims'] if c['code'] == one['code'])['status'] == 'confirmed'

    back = client.post(f'{API}/claim-proposals/{one["id"]}/revert')
    assert back.status_code == 200, back.text
    assert next(x for x in back.json()['items'] if x['id'] == one['id'])['status'] == 'reverted'
    topic = client.get(f'{API}/topics/{one["topic_id"]}').json()
    assert next(c for c in topic['claims'] if c['code'] == one['code'])['status'] == 'pending'
    assert back.json()['pending'] == acc['pending'] + 1


def test_review_actions_and_rules(kb):  # noqa: F811
    """TC-150：建议停用、拿不准、改写各归其组；没处理完不能接受；非当前版本不能发起；处理过程中说法被手动确认的条目接受时跳过。"""
    client, cid, _ = kb
    r = upload(client, cid, MARKED, name='标记.md')
    vid = r.json()['version_id']
    assert wait(client, vid)['status'] == 'ready'
    res = _run(client, vid)
    by = {}
    for x in res['items']:
        if x['kind'] == 'claim':
            by.setdefault(x['topic'][:2], set()).add(x['outcome'])
    assert by['甲组'] == {'disabled'}
    assert by['乙组'] == {'confirmed'}                                        # 拿不准的按原文再核对一次，核对通过就确认（U10-01）
    assert by['丙组'] == {'rewritten'}
    assert by['丁组'] == {'disabled'}                                         # 核对不通过的先停用，写明原因
    assert res['counts']['needs_you'] == 0 and res['counts']['fallback'] > 0
    fb = [x for x in res['items'] if x['fallback']]
    assert fb and all(x['topic'].startswith('丁组') and x['why'] == '讲义里没找到依据' for x in fb)
    assert all(x['reason'] or x['fallback'] for x in res['items'] if x['outcome'] == 'disabled')
    assert all(x['text'] and x['text'].endswith('（改写）') for x in res['items'] if x['topic'].startswith('丙组') and x['kind'] == 'claim')
    mus = [x for x in res['items'] if x['kind'] == 'misconception']
    assert {x['outcome'] for x in mus if x['topic'].startswith('丙组')} == {'confirmed'}     # 误解：找到能纠正它的原文

    # 手动确认其中一条后再接受：这一条跳过（标为已过时），其他照常生效
    first = next(x for x in res['items'] if x['outcome'] == 'disabled')
    assert client.patch(f'{API}/claims/{first["claim_id"]}', json={'action': 'confirm'}).status_code == 200
    kv = _kb_n(client, cid)
    acc = _accept(client, vid)
    got = next(x for x in acc['items'] if x['id'] == first['id'])
    assert got['status'] == 'reverted' and got['stale']
    assert all(x['status'] in ('accepted', 'reverted') for x in acc['items'])
    assert acc['pending'] == 0                                               # 一键处理完，讲义里不再有待确认
    assert _kb_n(client, cid) == kv + 1                                      # 接受一次只出一个新版本
    assert client.post(f'{API}/lecture-versions/{vid}/review').status_code == 409          # 没有待确认了

    # “先停用”的一组整组恢复：改为确认，再出一个课程知识版本；恢复过的不再重复恢复
    back = client.post(f'{API}/lecture-versions/{vid}/review/restore')
    assert back.status_code == 200, back.text
    assert all(x['restored'] for x in back.json()['items'] if x['fallback'] and x['status'] == 'accepted')
    for x in fb:
        t = client.get(f'{API}/topics/{x["topic_id"]}').json()
        row = next(c for c in t['claims'] + t['misconceptions'] if c['code'] == x['code'])
        assert row['status'] == 'confirmed'
    assert _kb_n(client, cid) == kv + 2
    client.post(f'{API}/lecture-versions/{vid}/review/restore')
    assert _kb_n(client, cid) == kv + 2


def test_review_rejections(kb):  # noqa: F811
    client, cid, out, _v = imported(kb)
    lid, vid = out['lecture_id'], out['version_id']
    assert client.post(f'{API}/lecture-versions/{vid}/review/accept', json={}).status_code == 409
    assert client.post(f'{API}/lecture-versions/{vid}/review/restore').status_code == 200          # 没有可恢复的：照常返回
    r = upload(client, cid, MARKED, name='另一份.md')
    other = r.json()['version_id']
    wait(client, other)
    r = client.post(f'{API}/lectures/{lid}/resplit')
    assert r.status_code == 202
    wait(client, r.json()['version_id'])
    assert client.post(f'{API}/lecture-versions/{vid}/review').status_code == 409         # 不是正在使用的版本
    assert client.post(f'{API}/claim-proposals/999999/revert').status_code == 404
