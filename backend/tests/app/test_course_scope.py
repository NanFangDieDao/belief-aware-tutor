"""课程作为独立的一层（第 11 轮 U11-03）：迁移 0012 前后逐人可见讲义一致（TC-206），课程开放范围与讲义随课程（TC-207），
已结束的课程只读（TC-208），班级、账号与协作教师不再按课程（TC-209），学生名单与学情（TC-210）。"""
import sqlite3

from fastapi.testclient import TestClient
from sqlalchemy import inspect, select

from app.db.models import CourseScope, Session, StudentGroup
from tests.app.test_lecture_api import API, container, kb, upload, wait  # noqa: F401  container、kb 是夹具
from tests.app.test_scope import _students

T = '2026-12-01T00:00:00Z'


def _seed(path):
    """多课程、重名班级、自定范围（全体 / 班级 / 个人）、多课程学生、不在班级里的学生、测评账号、停用账号、归档课程、停用讲义。"""
    db = sqlite3.connect(path)
    db.executescript(f"""
        INSERT INTO course (id, name, unit_ids_json, created_at, archived) VALUES
            (1, 'Python', '[]', '{T}', 0), (2, '物理', '[]', '{T}', 0), (3, '旧课', '[]', '{T}', 1), (4, '空课', '[]', '{T}', 0);
        INSERT INTO user (id, login_name, display_name, role, secret_hash, disabled, created_at) VALUES
            (1, 'T01', 'T01', 'teacher', 'x', 0, '{T}'),
            (11, 'S011', 'S011', 'student', 'x', 0, '{T}'), (12, 'S012', 'S012', 'student', 'x', 0, '{T}'),
            (13, 'S013', 'S013', 'student', 'x', 0, '{T}'), (14, 'S014', 'S014', 'student', 'x', 0, '{T}'),
            (15, 'S015', 'S015', 'student', 'x', 1, '{T}'), (16, 'S016', 'S016', 'student', 'x', 0, '{T}'),
            (17, 'S017', 'S017', 'student', 'x', 0, '{T}'), (18, 'S018', 'S018', 'student', 'x', 1, '{T}');
        INSERT INTO course_member (course_id, user_id, role, created_at) VALUES
            (1, 1, 'teacher', '{T}'), (2, 1, 'teacher', '{T}'), (3, 1, 'teacher', '{T}'), (4, 1, 'teacher', '{T}'),
            (1, 11, 'student', '{T}'), (1, 12, 'student', '{T}'), (1, 13, 'student', '{T}'), (1, 15, 'student', '{T}'),
            (2, 12, 'student', '{T}'), (2, 14, 'student', '{T}'), (2, 16, 'student', '{T}'),
            (3, 11, 'student', '{T}'), (1, 17, 'student', '{T}'), (1, 18, 'student', '{T}');
        INSERT INTO invite (user_id, course_id, batch, created_by, created_at) VALUES
            (11, 1, '一班', 1, '{T}'), (12, 1, '一班', 1, '{T}'), (13, 1, '散户', 1, '{T}'), (14, 2, '一班物理', 1, '{T}'),
            (15, 1, '一班', 1, '{T}'), (16, 2, '物理二', 1, '{T}'), (17, 1, 'eval:3', 1, '{T}');
        INSERT INTO course_group (id, course_id, name, created_at) VALUES
            (1, 1, '一班', '{T}'), (2, 2, '一班', '{T}'), (3, 2, '二班', '{T}'), (4, 3, '一班', '{T}'), (5, 1, '空班', '{T}');
        INSERT INTO course_group_member (group_id, user_id) VALUES (1, 11), (1, 12), (1, 15), (2, 12), (2, 14), (3, 14), (4, 11);
        INSERT INTO lecture (id, course_id, title, is_sample, status, created_by, created_at) VALUES
            (1, 1, '全体', 0, 'active', 1, '{T}'), (2, 1, '一班的', 0, 'active', 1, '{T}'), (3, 1, '个人', 0, 'active', 1, '{T}'),
            (4, 1, '不开放', 0, 'active', 1, '{T}'), (5, 1, '停用', 0, 'disabled', 1, '{T}'),
            (6, 2, '物理一班', 0, 'active', 1, '{T}'), (7, 2, '物理全体', 0, 'active', 1, '{T}'), (8, 3, '旧', 0, 'active', 1, '{T}');
        INSERT INTO lecture_scope (lecture_id, target, target_id) VALUES
            (1, 'all', NULL), (2, 'group', 1), (3, 'user', 13), (3, 'user', 12), (5, 'all', NULL),
            (6, 'group', 2), (7, 'all', NULL), (8, 'all', NULL);
    """)
    db.commit()
    db.close()


def test_migration_0012_keeps_every_students_lectures(tmp_path):
    """TC-206：重名班级加课程名；只开放给全体的讲义改为随课程（W11-04），其余记为自定；
    课程开放范围按班级与散户推出，已停用的散户不写（W11-05）；可回退再升回。（逐人核对工具在 0013 后退役）"""
    from app.db.database import make_engine, migrate
    path = str(tmp_path / 'd.db')
    eng = make_engine(path)
    migrate(eng, '0011')
    eng.dispose()
    _seed(path)
    eng = make_engine(path)
    migrate(eng, '0012')
    with eng.connect() as c:
        x = c.exec_driver_sql
        assert x('SELECT id, name FROM student_group ORDER BY id').all() == [
            (1, '一班'), (2, '物理 · 一班'), (3, '二班'), (4, '旧课 · 一班'), (5, '空班')]
        assert x('SELECT id, scope_mode FROM lecture ORDER BY id').all() == [
            (1, 'course'), (2, 'custom'), (3, 'custom'), (4, 'custom'), (5, 'course'), (6, 'custom'), (7, 'course'), (8, 'course')]
        assert x('SELECT DISTINCT lecture_id FROM lecture_scope ORDER BY lecture_id').all() == [(2,), (3,), (6,)]
        assert x('SELECT course_id, target, target_id FROM course_scope ORDER BY course_id, target, target_id').all() == [
            (1, 'group', 1), (1, 'group', 5), (1, 'user', 13), (2, 'group', 2), (2, 'group', 3), (2, 'user', 16), (3, 'group', 4)]
    assert 'course_group' not in inspect(eng).get_table_names()
    migrate(eng, '0011', True)
    with eng.connect() as c:
        x = c.exec_driver_sql
        assert x('SELECT id, course_id FROM course_group ORDER BY id').all() == [(1, 1), (2, 2), (3, 2), (4, 3), (5, 1)]
        assert 'scope_mode' not in {col['name'] for col in inspect(eng).get_columns('lecture')}
    migrate(eng, 'head')
    eng.dispose()


def test_migration_0013_lectures_follow_course(tmp_path):
    """TC-250（U17-01）：讲义不再单独设开放范围。原来“不开放”的讲义改为停用，其余随课程；表和列删掉；可回退再升回。"""
    from app.db.database import make_engine, migrate
    path = str(tmp_path / 'd.db')
    eng = make_engine(path)
    migrate(eng, '0011')
    eng.dispose()
    _seed(path)
    eng = make_engine(path)
    migrate(eng, 'head')
    with eng.connect() as c:
        x = c.exec_driver_sql
        assert x('SELECT id, status FROM lecture ORDER BY id').all() == [
            (1, 'active'), (2, 'active'), (3, 'active'), (4, 'disabled'), (5, 'disabled'), (6, 'active'), (7, 'active'), (8, 'active')]
        # 迁移 0014（R17-01）：每门课从 1 起按原顺序编号
        assert x('SELECT id, position FROM lecture ORDER BY id').all() == [(1, 1), (2, 2), (3, 3), (4, 4), (5, 5), (6, 1), (7, 2), (8, 1)]
    assert 'lecture_scope' not in inspect(eng).get_table_names()
    assert 'scope_mode' not in {col['name'] for col in inspect(eng).get_columns('lecture')}
    from sqlalchemy.orm import Session as OrmSession

    from app.services.scope import allowed_lectures
    with OrmSession(eng) as s:
        assert allowed_lectures(s, 13, 1) == {1, 2, 3}                    # 启用中的讲义都随课程
    migrate(eng, '0012', True)
    with eng.connect() as c:
        assert c.exec_driver_sql('SELECT DISTINCT scope_mode FROM lecture').all() == [('course',)]
    migrate(eng, 'head')
    eng.dispose()


def _setup(kb):  # noqa: F811
    """一份已整理好的讲义、一名学生（老接口生成，所在班级开放了这门课）。返回 (教师客户端, 课程, 学生客户端, 学生编号, 讲义)。"""
    client, cid, _ = kb
    r = upload(client, cid)
    lid = r.json()['lecture_id']
    assert wait(client, r.json()['version_id'])['status'] == 'ready'
    (sc,) = _students(client, cid, 'b-scope', '丙班')
    uid = sc.get(f'{API}/me').json()['user']['id']
    return client, cid, sc, uid, lid


def test_course_scope_and_lecture_follows_course(kb):  # noqa: F811
    """TC-207：课程不开放时学生看不到这门课；开放给班级后班级里的学生能进；讲义随课程（U17-01 起讲义不单独设开放范围），
    课程停用一份讲义后学生就不再用它。"""
    t, cid, s, uid, lid = _setup(kb)
    c = t.container
    assert t.get(f'{API}/lectures/{lid}/scope').status_code in (404, 405)            # 讲义一级的开放范围接口已去掉
    assert 'scope' not in t.get(f'{API}/lectures/{lid}').json()
    r = t.put(f'{API}/courses/{cid}/scope', json={'all': False, 'groups': [], 'users': []})
    assert r.status_code == 200 and r.json()['closed'] is True
    assert cid not in [x['id'] for x in s.get(f'{API}/me').json()['courses']]
    g = t.post(f'{API}/groups', json={'name': '甲班'}).json()['groups']
    gid = next(x['id'] for x in g if x['name'] == '甲班')
    t.patch(f'{API}/groups/{gid}', json={'add': [uid]})
    r = t.put(f'{API}/courses/{cid}/scope', json={'groups': [gid]}).json()
    assert r['students'] == 1 and r['groups'] == [{'id': gid, 'name': '甲班'}]
    me = s.get(f'{API}/me').json()
    assert [x['ended'] for x in me['courses'] if x['id'] == cid] == [False]
    groups = t.get(f'{API}/groups').json()['groups']
    assert [[y['id'] for y in x['courses']] for x in groups if x['id'] == gid] == [[cid]]
    from app.services.scope import allowed_lectures
    with c.db.tx() as sx:
        assert lid in allowed_lectures(sx, uid, cid)
    assert t.patch(f'{API}/lectures/{lid}', json={'status': 'disabled'}).status_code == 200
    with c.db.tx() as sx:
        assert lid not in allowed_lectures(sx, uid, cid)
    t.patch(f'{API}/lectures/{lid}', json={'status': 'active'})
    with c.db.tx() as sx:
        assert lid in allowed_lectures(sx, uid, cid)
    cards = t.get(f'{API}/courses').json()
    assert [(x['scope'], x['students'], x['lectures']) for x in cards if x['id'] == cid] == [('甲班', 1, 1)]


def test_ended_course_is_read_only(kb):  # noqa: F811
    """TC-208：学过的学生在课程关闭后仍看得到这门课（ended），能读旧对话，不能发消息、开新对话；没学过的看不到。"""
    t, cid, s, uid, _lid = _setup(kb)
    c = t.container
    conv = s.post(f'{API}/conversations', json={'course_id': cid}).json()
    with c.db.tx() as sx:                                         # 当作已经学过一轮
        sx.get(Session, conv['id']).n_turns = 1
    t.put(f'{API}/courses/{cid}/scope', json={'all': False})
    me = s.get(f'{API}/me').json()
    assert [x['ended'] for x in me['courses'] if x['id'] == cid] == [True]
    assert s.get(f"{API}/conversations/{conv['id']}").status_code == 200
    r = s.post(f"{API}/conversations/{conv['id']}/turns", json={'text': '你好'})
    assert r.status_code == 403 and r.json()['error']['message'] == '这门课已经结束。'
    assert s.post(f'{API}/conversations', json={'course_id': cid}).status_code == 403
    rows = s.get(f'{API}/conversations', params={'mine': 1, 'course': cid}).json()['items']
    assert [x['id'] for x in rows] == [conv['id']]
    with c.db.tx() as sx:
        sx.get(Session, conv['id']).n_turns = 0                    # 没学过：这门课从列表里消失
    assert cid not in [x['id'] for x in s.get(f'{API}/me').json()['courses']]
    assert s.get(f"{API}/conversations/{conv['id']}").status_code == 404
    assert uid not in [x['id'] for x in t.get(f'{API}/courses/{cid}/students').json()]


def test_groups_accounts_and_teachers_without_course(kb):  # noqa: F811
    """TC-209：班级全局（重名拒绝）；生成学生账号只选班级，所在班级开放了课程就能进；教师账号不挂课程，在课程里加为协作教师，首位教师不能移出。"""
    t, cid, _ = kb
    t.post(f'{API}/groups', json={'name': '乙班'})
    assert t.post(f'{API}/groups', json={'name': '乙班'}).status_code == 422
    r = t.post(f'{API}/invite-batches', json={'role': 'student', 'count': 2, 'batch': 'b-yi', 'group': '乙班'})
    assert r.status_code == 200, r.text
    new = TestClient(t.app, headers={'X-Requested-With': 'fetch'})
    assert new.post(f'{API}/auth/login', json=r.json()['items'][0]).status_code == 200
    assert new.get(f'{API}/me').json()['courses'] == []                     # 班级还没开放任何课程
    gid = next(g['id'] for g in t.get(f'{API}/groups').json()['groups'] if g['name'] == '乙班')
    sc = t.get(f'{API}/courses/{cid}/scope').json()
    t.put(f'{API}/courses/{cid}/scope', json={'all': sc['all'], 'groups': [x['id'] for x in sc['groups']] + [gid],
                                             'users': [x['id'] for x in sc['users']]})
    assert [x['id'] for x in new.get(f'{API}/me').json()['courses']] == [cid]
    rows = t.get(f'{API}/invite-batches').json()
    assert rows[0]['batch'] == 'b-yi' and rows[0]['group'] == '乙班'
    r = t.post(f'{API}/invite-batches', json={'role': 'teacher', 'count': 1, 'batch': 'b-t'}).json()
    acc = {x['login_name']: x for x in t.get(f'{API}/teachers').json()}
    tid = acc[r['items'][0]['login_name']]['id']
    assert acc[r['items'][0]['login_name']]['courses'] == []
    out = t.post(f'{API}/courses/{cid}/teachers', json={'user_id': tid}).json()
    assert tid in [x['id'] for x in out]
    assert t.delete(f"{API}/courses/{cid}/teachers/{out[0]['id']}").status_code == 403
    assert t.delete(f'{API}/courses/{cid}/teachers/{tid}').status_code == 200
    with t.container.db.tx() as sx:
        assert sx.scalar(select(StudentGroup.id).where(StudentGroup.name == '乙班')) == gid
        assert sx.scalar(select(CourseScope.id).where(CourseScope.course_id == cid, CourseScope.target_id == gid)) is not None


def test_roster_marks_students_outside_scope(kb):  # noqa: F811
    """TC-210：名单是“开放给他或在本课学过”；学过但已不在开放范围的标 in_scope=False；停用的默认不列，disabled=1 时列出。"""
    t, cid, s, uid, _lid = _setup(kb)
    c = t.container
    conv = s.post(f'{API}/conversations', json={'course_id': cid}).json()
    rows = t.get(f'{API}/courses/{cid}/students').json()
    assert [x['in_scope'] for x in rows if x['id'] == uid] == [True]
    with c.db.tx() as sx:
        sx.get(Session, conv['id']).n_turns = 1
    t.put(f'{API}/courses/{cid}/scope', json={'all': False})
    rows = t.get(f'{API}/courses/{cid}/students').json()
    assert [x['in_scope'] for x in rows if x['id'] == uid] == [False]
    assert t.get(f'{API}/courses/{cid}/students/{uid}').status_code == 200
    from app.db.models import User
    with c.db.tx() as sx:
        sx.get(User, uid).disabled = 1
    assert uid not in [x['id'] for x in t.get(f'{API}/courses/{cid}/students').json()]
    assert uid in [x['id'] for x in t.get(f'{API}/courses/{cid}/students', params={'disabled': 1}).json()]


def test_scope_skips_disabled_accounts(kb):  # noqa: F811
    """TC-212（W11-05、W11-04）：开放范围里有已停用的账号时照常保存，停用的悄悄略过、不再列出；班级或学生真的不存在时说清是哪一项。"""
    client, cid, _sc, uid, _lid = _setup(kb)
    (off,) = _students(client, cid, 'b-off', '戊班')
    off_id = off.get(f'{API}/me').json()['user']['id']
    assert client.post(f'{API}/invite-batches/b-off/revoke').json()['revoked'] == 1
    r = client.put(f'{API}/courses/{cid}/scope', json={'users': [uid, off_id]})
    assert r.status_code == 200, r.text
    assert [u['id'] for u in r.json()['users']] == [uid] and r.json()['students'] == 1
    r = client.put(f'{API}/courses/{cid}/scope', json={'groups': [99999]})
    assert r.status_code == 422 and r.json()['error']['message'] == '所选的班级已经删除，请重新选择。'
    r = client.put(f'{API}/courses/{cid}/scope', json={'users': [99999]})
    assert r.status_code == 422 and r.json()['error']['message'] == '所选的学生账号不存在，请重新选择。'


def test_group_filter_lists_only_this_courses_groups(kb):  # noqa: F811
    """TC-213（W11-08）：班级筛选只列这门课开放了的班级与本课学生所在的班级。"""
    client, cid, _sc, _uid, _lid = _setup(kb)
    client.post(f'{API}/groups', json={'name': '别的课的班'})
    names = {g['name'] for g in client.get(f'{API}/groups', params={'course': cid}).json()['groups']}
    assert names == {'丙班'}
    assert '别的课的班' in {g['name'] for g in client.get(f'{API}/groups').json()['groups']}


def test_models_all_courses_and_teacher_archived(kb):  # noqa: F811
    """TC-215：模型“全部课程”按全部未归档课程判定（W12-03）；教师账号的任教课程标出已归档的，放在最后（W12-04）。"""
    t, cid, _ = kb
    rows = t.get(f'{API}/models').json()
    tutor = next(m for m in rows if any(u['role'] == 'tutor' for u in m['used_by']))
    assert tutor['courses_total'] == 1 and len([u for u in tutor['used_by'] if u['role'] == 'tutor']) == 1
    new = t.post(f'{API}/courses', json={'name': '第二门课'}).json()['id']             # 新课程按默认设置（R16-17），总数是全部未归档课程
    tutor = next(m for m in t.get(f'{API}/models').json() if m['id'] == tutor['id'])
    assert tutor['courses_total'] == 2 and cid in [u['course_id'] for u in tutor['used_by'] if u['role'] == 'tutor']
    assert t.patch(f'{API}/courses/{cid}', json={'archived': True}).status_code == 200
    me = next(x for x in t.get(f'{API}/teachers').json() if cid in [c['id'] for c in x['courses']])
    assert [(c['id'], c['archived']) for c in me['courses']] == [(new, False), (cid, True)]
    assert next(m for m in t.get(f'{API}/models').json() if m['id'] == tutor['id'])['courses_total'] == 1


def test_migration_0015_keeps_order(tmp_path):
    """TC-257（R18-01）：排序键去掉“示例在后”之前，按旧顺序重新编号；0014 之后新建、position 为 0 的示例讲义不会跳到最前。"""
    from app.db.database import make_engine, migrate
    path = str(tmp_path / 'd.db')
    eng = make_engine(path)
    migrate(eng, '0011')
    eng.dispose()
    _seed(path)
    eng = make_engine(path)
    migrate(eng, '0014')
    with eng.begin() as c:
        c.exec_driver_sql('UPDATE lecture SET is_sample = 1, position = 0 WHERE id = 1')   # 0014 之后新建的示例讲义
    migrate(eng, 'head')
    with eng.connect() as c:
        x = c.exec_driver_sql
        assert x('SELECT id FROM lecture WHERE course_id = 1 ORDER BY position, id').all() == [(2,), (3,), (4,), (5,), (1,)]
        assert x('SELECT id, position FROM lecture WHERE course_id = 1 ORDER BY id').all() == [(1, 5), (2, 1), (3, 2), (4, 3), (5, 4)]
    eng.dispose()
