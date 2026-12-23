"""对抗式审查第 9 轮（以用户视角走查）：U9-01 新课程的学科、U9-07 列出账号批次（TC-174、TC-175）。"""
from tests.app.test_lecture_api import API, container, kb  # noqa: F401  container、kb 是夹具
from tests.app.test_scope import _students


def test_new_course_subject_blank(kb):  # noqa: F811
    """TC-174：新建的课程学科留空、不预设有编程练习，学科待第一份讲义推断。"""
    client, _cid, _ = kb
    nid = client.post(f'{API}/courses', json={'name': '中国近代史纲要'}).json()['id']
    row = next(x for x in client.get(f'{API}/courses').json() if x['id'] == nid)
    assert (row['domain'], row['has_code'], row['domain_auto'], row['archived']) == (None, False, True, False)


def test_invite_batches_listed(kb):  # noqa: F811
    """TC-175：本课程的账号批次列出批次名、角色、账号数与有效数，新的在前；作废后有效数为 0。"""
    client, cid, _ = kb
    _students(client, cid, 'b-一班', '一班', n=2)
    _students(client, cid, 'b-二班', '二班', n=1)
    rows = client.get(f'{API}/courses/{cid}/invite-batches').json()
    mine = {r['batch']: r for r in rows if r['batch'].startswith('b-')}
    assert mine['b-一班']['count'] == 2 and mine['b-一班']['active'] == 2 and mine['b-一班']['role'] == 'student'
    assert [r['batch'] for r in rows if r['batch'].startswith('b-')] == ['b-二班', 'b-一班']
    assert client.post(f'{API}/courses/{cid}/invites/b-一班/revoke').status_code == 200
    rows = {r['batch']: r for r in client.get(f'{API}/courses/{cid}/invite-batches').json()}
    assert rows['b-一班']['active'] == 0


def test_invite_batches_expiry_and_logins(kb):  # noqa: F811
    """TC-219（U13-04）：账号批次带有效期（批内最晚，不限期为空）和登录过的账号数。"""
    client, cid, _ = kb
    r = client.post(f'{API}/invite-batches', json={'role': 'student', 'count': 2, 'batch': 'b-限期', 'group': '限期班',
                                                    'expires_at': '2027-01-31T15:59:59Z'})
    assert r.status_code == 200
    _students(client, cid, 'b-不限', '不限班', n=1)
    rows = {x['batch']: x for x in client.get(f'{API}/invite-batches').json()}
    assert rows['b-限期']['expires_at'] == '2027-01-31T15:59:59Z' and rows['b-限期']['logged_in'] == 0
    assert rows['b-不限']['expires_at'] is None
