"""讲义页调整切分与重新切分（第 8 轮 N8-04；TC-142、143）：生成新版本，原文没变的章节连同知识点与教师的确认沿用，
受影响的章节重新整理，说法一致时教师原来的确认照样保留；示例讲义、非当前版本、导入中不能调整。"""
from sqlalchemy import select

from app.db.models import AdminLog, LectureVersion
from tests.app.test_lecture_api import API, container, imported, kb, wait  # noqa: F401  container、kb 是夹具（验证代码真实运行）


def _detail(client, lid):
    return client.get(f'{API}/lectures/{lid}').json()


def _claims(client, tid):
    return {x['text']: x for x in client.get(f'{API}/topics/{tid}').json()['claims']}


def test_relayout_split_rename_skip_keeps_decisions(kb):  # noqa: F811
    """TC-142：拆开、改名、略过、恢复、合并；原文没变的章节沿用（知识点换新编码），拆开后重新整理的章节里一致的说法保留教师的确认。"""
    client, _cid, out, _v = imported(kb)
    lid, vid = out['lecture_id'], out['version_id']
    d = _detail(client, lid)
    s1 = d['sections'][0]
    t1 = s1['topic']['id']
    pend = next(x for x in _claims(client, t1).values() if x['status'] == 'pending')
    assert client.patch(f'{API}/claims/{pend["id"]}', json={'action': 'confirm'}).status_code == 200
    kept_tid = d['sections'][1]['topic']['id']

    r = client.post(f'{API}/lecture-versions/{vid}/layout', json={'ops': [
        {'op': 'split', 'n': 1, 'at': 2},
        {'op': 'rename', 'n': 3, 'title': '关键字参数怎么用'},
        {'op': 'skip', 'n': 4},
    ]})
    assert r.status_code == 202, r.text
    v2 = wait(client, r.json()['version_id'])
    assert v2['status'] == 'ready'
    d = _detail(client, lid)
    assert d['current']['version_no'] == 2
    got = [(s['title'], s['kind']) for s in d['sections']]
    assert got == [('函数的默认参数', 'body'), ('函数的默认参数（续）', 'body'), ('关键字参数怎么用', 'body'),
                   ('课堂说明【空】', 'skipped')]
    assert d['sections'][3]['skip_reason'] == '手动略过'
    # 改名的章节原文没变：沿用，不重新整理（知识点是复制来的，换了新编码）
    new_tid = d['sections'][2]['topic']['id']
    assert new_tid != kept_tid
    assert {x['status'] for x in _claims(client, new_tid).values()} == {x['status'] for x in _claims(client, kept_tid).values()}
    # 拆开后重新整理的章节：同一句说法，教师原来的确认保留
    c1 = _claims(client, d['sections'][0]['topic']['id'])
    assert c1[pend['text']]['status'] == 'confirmed'
    with client.container.db.tx() as s:
        log = s.scalars(select(AdminLog).where(AdminLog.action == 'lecture.relayout')).one()
        assert '"kept": 1' in log.detail_json

    v3 = d['current']['id']
    r = client.post(f'{API}/lecture-versions/{v3}/layout', json={'ops': [{'op': 'restore', 'n': 4}, {'op': 'merge', 'n': 1}]})
    assert r.status_code == 202, r.text
    wait(client, r.json()['version_id'])
    d = _detail(client, lid)
    assert [(s['title'], s['kind']) for s in d['sections']] == [
        ('函数的默认参数', 'body'), ('关键字参数怎么用', 'body'), ('课堂说明【空】', 'body')]


def test_layout_rejections(kb):  # noqa: F811
    """非当前版本、导入中、示例讲义、超出范围的序号都不能调整。"""
    client, _cid, out, _v = imported(kb)
    lid, vid = out['lecture_id'], out['version_id']
    assert client.post(f'{API}/lecture-versions/{vid}/layout', json={'ops': [{'op': 'merge', 'n': 9}]}).status_code == 422
    assert client.post(f'{API}/lecture-versions/{vid}/layout', json={'ops': [{'op': 'split', 'n': 2, 'at': 9}]}).status_code == 422
    assert client.post(f'{API}/lecture-versions/{vid}/layout', json={'ops': [{'op': 'merge', 'n': 4}]}).status_code == 422
    r = client.post(f'{API}/lecture-versions/{vid}/layout', json={'ops': [{'op': 'rename', 'n': 1, 'title': '默认参数'}]})
    assert r.status_code == 202
    busy = client.post(f'{API}/lectures/{lid}/resplit')
    assert busy.status_code in (202, 409)
    wait(client, r.json()['version_id'])
    if busy.status_code == 202:
        wait(client, busy.json()['version_id'])
    assert client.post(f'{API}/lecture-versions/{vid}/layout', json={'ops': [{'op': 'skip', 'n': 1}]}).status_code == 409
    cid2 = client.post(f'{API}/courses', json={'name': '第二门课', 'with_sample': True}).json()['id']
    sample = client.get(f'{API}/courses/{cid2}/lectures').json()[0]
    assert sample['is_sample'] and client.post(f'{API}/lectures/{sample["id"]}/resplit').status_code == 422
    sv = sample['current']['id']
    assert client.post(f'{API}/lecture-versions/{sv}/layout', json={'ops': [{'op': 'skip', 'n': 1}]}).status_code == 422


def test_resplit_in_background_keeps_unchanged(kb):  # noqa: F811
    """TC-143：重新切分在后台解析、切分；原文没变的章节全部沿用，不再调用模型整理。"""
    client, _cid, out, _v = imported(kb)
    lid = out['lecture_id']
    r = client.post(f'{API}/lectures/{lid}/resplit')
    assert r.status_code == 202, r.text
    v = wait(client, r.json()['version_id'])
    assert v['status'] == 'ready'
    d = _detail(client, lid)
    assert d['current']['version_no'] == 2
    with client.container.db.tx() as s:
        nv = s.get(LectureVersion, r.json()['version_id'])
        assert nv.base_version_id == out['version_id'] and nv.note == '重新切分'
        log = s.scalars(select(AdminLog).where(AdminLog.action == 'lecture.resplit')).one()
        assert log.target == f'lecture:{lid}'
    assert [s['title'] for s in d['sections']] == ['函数的默认参数', '关键字参数', '课堂说明【空】']
    assert all(s['status'] == 'built' for s in d['sections'])
