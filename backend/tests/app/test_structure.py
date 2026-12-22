"""结构检查：迁移脚本与 ORM 一致、分层依赖（TC-071）、启动恢复（DOC-06 5.3）、定版哈希（TC-027 的启动部分）。"""
import ast
import os

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect

from app.core.clock import utcnow
from app.core.settings import BACKEND
from app.db.models import Base, Course, CourseConfig, Model, Session, Turn, User

APP = os.path.join(BACKEND, 'app')


def test_migration_matches_models(container):
    with container.db.engine.connect() as conn:
        ctx = MigrationContext.configure(conn, opts={'include_name': lambda name, type_, _p: not (type_ == 'table' and name.startswith('chunk_fts'))})
        diff = compare_metadata(ctx, Base.metadata)
    assert diff == []
    with container.db.engine.connect() as conn:
        assert conn.exec_driver_sql('PRAGMA journal_mode').scalar() == 'wal'
        assert conn.exec_driver_sql('PRAGMA foreign_keys').scalar() == 1
    names = inspect(container.db.engine).get_table_names()
    assert len([n for n in names if not n.startswith('chunk_fts')]) == 44   # 43 张表 + alembic_version（迁移 0004 新增 4 张，0007 新增 1 张，0008 新增 3 张，0012 新增 1 张，0013 去掉 1 张）
    assert 'chunk_fts' in names                                             # FTS5 三元组索引（迁移 0003）


def _imports(path):
    with open(path, encoding='utf-8') as f:
        tree = ast.parse(f.read())
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            yield from (a.name for a in n.names)
        elif isinstance(n, ast.ImportFrom) and n.module:
            yield n.module


def _py_files(d):
    for root, _dirs, files in os.walk(d):
        for f in files:
            if f.endswith('.py'):
                yield os.path.join(root, f)


def test_layering():
    bad = []
    for f in _py_files(os.path.join(APP, 'api')):
        for m in _imports(f):
            if m.startswith(('app.db', 'algorithms', 'sqlalchemy')):
                bad.append((os.path.relpath(f, BACKEND), m))
    for f in _py_files(os.path.join(BACKEND, 'algorithms')):
        for m in _imports(f):
            if m.split('.')[0] in ('fastapi', 'starlette', 'sqlalchemy', 'app', 'alembic'):
                bad.append((os.path.relpath(f, BACKEND), m))
    assert bad == []


def test_startup_recovery(container):
    with container.db.tx() as s:
        s.add(User(login_name='S001', display_name='S001', role='student', secret_hash='x', created_at=utcnow()))
        s.add(Course(name='c', unit_ids_json='[]', created_at=utcnow()))
        s.add(Model(name='m', base_url='http://x/v1', model_name='m', endpoint_key='x:80', source='cloud', created_at=utcnow()))
        s.flush()
        s.add(CourseConfig(course_id=1, version=1, tutor_model_id=1, reviewer_model_id=1, guard_level='full', created_by=1,
                           created_at=utcnow()))
        s.flush()
        s.add(Session(user_id=1, course_id=1, unit_id='AL', config_id=1, guard_level='full', tutor_model_id=1,
                      reviewer_model_id=1, busy_turn_id=1, started_at=utcnow(), last_active_at=utcnow()))
        s.flush()
        s.add(Turn(session_id=1, seq=1, status='running', student_text='x', prompt_version='v', created_at=utcnow()))
        s.add(Turn(session_id=1, seq=2, status='done', student_text='y', prompt_version='v', created_at=utcnow()))
    container.recover()
    with container.db.tx() as s:
        assert s.get(Session, 1).busy_turn_id is None
        t1, t2 = s.get(Turn, 1), s.get(Turn, 2)
        assert (t1.status, t1.error_code) == ('failed', 'E_INTERRUPTED') and t2.status == 'done'


def test_refuses_to_start_when_frozen_code_changed(settings, monkeypatch):
    import app.container as C
    monkeypatch.setattr(C, 'require_frozen', lambda: (_ for _ in ()).throw(RuntimeError('研究点二定版文件与冻结清单不一致')))
    with pytest.raises(RuntimeError):
        C.Container(settings)


def test_migration_0002_admin_to_teacher(tmp_path):
    """TC-115：1.x 数据库升级后管理员转为教师、所在课程不变、学生成员保留；可回退。"""
    from app.db.database import make_engine, migrate
    eng = make_engine(str(tmp_path / 'old.db'))

    def to(rev, down=False):
        migrate(eng, rev, down)

    to('0001')
    now = utcnow()
    with eng.begin() as c:
        c.exec_driver_sql("INSERT INTO course (id, name, unit_ids_json, created_at) VALUES (1, 'A', '[]', ?), (2, 'B', '[]', ?)", (now, now))
        for uid, login, role in ((1, 'A01', 'admin'), (2, 'T01', 'teacher'), (3, 'S001', 'student')):
            c.exec_driver_sql('INSERT INTO user (id, login_name, display_name, role, secret_hash, created_at) VALUES (?, ?, ?, ?, ?, ?)',
                              (uid, login, login, role, 'x', now))
        c.exec_driver_sql('INSERT INTO enrollment (user_id, course_id, created_at) VALUES (1, 1, ?), (2, 1, ?), (3, 1, ?)', (now, now, now))
    to('0002')
    with eng.connect() as c:
        assert c.exec_driver_sql("SELECT role FROM user WHERE login_name = 'A01'").scalar() == 'teacher'
        rows = c.exec_driver_sql('SELECT course_id, user_id, role FROM course_member ORDER BY course_id, user_id').fetchall()
        assert [tuple(r) for r in rows] == [(1, 1, 'teacher'), (1, 2, 'teacher'), (1, 3, 'student'), (2, 1, 'teacher')]
    to('0001', down=True)
    with eng.connect() as c:
        assert c.exec_driver_sql("SELECT role FROM user WHERE login_name = 'A01'").scalar() == 'admin'
        assert 'course_member' not in inspect(eng).get_table_names()
        assert c.exec_driver_sql("SELECT count(*) FROM admin_log").scalar() == 0
    to('head')                                                         # 再升到最新（含重建表的 0003）后外键核对通过
    eng.dispose()


def test_migration_0004_conversations(tmp_path):
    """TC-115（迁移 0004 部分）：2.0 对话（无单元、提交回合、练习）写入后可回退到 0003（单元置空串、新表清空）再升回。"""
    from sqlalchemy.orm import Session as OrmSession

    from app.db.database import make_engine, migrate
    from app.db.models import Exercise
    eng = make_engine(str(tmp_path / 'c.db'))
    migrate(eng, 'head')
    now = utcnow()
    with OrmSession(eng) as s, s.begin():
        s.add(User(login_name='S001', display_name='S001', role='student', secret_hash='x', created_at=now))
        s.add(Course(name='c', unit_ids_json='[]', created_at=now))
        s.add(Model(name='m', base_url='http://x/v1', model_name='m', endpoint_key='x:80', source='cloud', created_at=now))
        s.flush()
        s.add(CourseConfig(course_id=1, version=1, tutor_model_id=1, reviewer_model_id=1, guard_level='full', created_by=1,
                           created_at=now))
        s.flush()
        s.add(Session(user_id=1, course_id=1, unit_id=None, title='默认参数', config_id=1, guard_level='full', tutor_model_id=1,
                      reviewer_model_id=1, started_at=now, last_active_at=now))
        s.flush()
        s.add(Turn(session_id=1, seq=1, kind='submission', status='done', student_text='x', prompt_version='v', created_at=now))
        s.flush()
        s.add(Exercise(session_id=1, turn_id=1, title='t', statement='s', starter_code='pass', tests_json='[]', reference='r',
                       difficulty='基础', attempts=1, status='ready', prompt_version='v', created_at=now))
    migrate(eng, '0003', True)
    with eng.connect() as c:
        assert c.exec_driver_sql('SELECT unit_id FROM session').scalar() == ''
        assert 'exercise' not in inspect(eng).get_table_names()
        assert 'kind' not in {col['name'] for col in inspect(eng).get_columns('turn')}
    migrate(eng, 'head')
    with eng.connect() as c:
        assert c.exec_driver_sql('SELECT kind FROM turn').scalar() == 'message'
        assert c.exec_driver_sql('PRAGMA foreign_key_check').fetchall() == []
    eng.dispose()


def test_migration_0005_config_auto(tmp_path):
    """TC-110（迁移部分）：课程设置可写入“自动”强度；回退到 0004 时改为完整强度，再升回。"""
    from sqlalchemy.orm import Session as OrmSession

    from app.db.database import make_engine, migrate
    eng = make_engine(str(tmp_path / 'd.db'))
    migrate(eng, 'head')
    now = utcnow()
    with OrmSession(eng) as s, s.begin():
        s.add(User(login_name='T01', display_name='T01', role='teacher', secret_hash='x', created_at=now))
        s.add(Course(name='c', unit_ids_json='[]', created_at=now))
        s.add(Model(name='m', base_url='http://x/v1', model_name='m', endpoint_key='x:80', source='cloud', created_at=now))
        s.flush()
        s.add(CourseConfig(course_id=1, version=1, tutor_model_id=1, reviewer_model_id=1, guard_level='auto', created_by=1,
                           created_at=now))
    migrate(eng, '0004', True)
    with eng.connect() as c:
        assert c.exec_driver_sql('SELECT guard_level FROM course_config').scalar() == 'full'
    migrate(eng, 'head')
    with eng.connect() as c:
        c.exec_driver_sql("UPDATE course_config SET guard_level = 'auto'")
        assert c.exec_driver_sql('SELECT guard_level FROM course_config').scalar() == 'auto'
    eng.dispose()


def test_migration_0006_section_injection_ok(tmp_path):
    """TC-130（迁移部分）：章节记录教师标为正常内容的句子；回退到 0005 时去掉该列，再升回。"""
    from app.db.database import make_engine, migrate
    eng = make_engine(str(tmp_path / 'd.db'))
    migrate(eng, 'head')
    assert 'injection_ok_json' in {col['name'] for col in inspect(eng).get_columns('section')}
    migrate(eng, '0005', True)
    assert 'injection_ok_json' not in {col['name'] for col in inspect(eng).get_columns('section')}
    migrate(eng, 'head')
    assert 'injection_ok_json' in {col['name'] for col in inspect(eng).get_columns('section')}
    eng.dispose()


def test_migration_0008_scope_seed(tmp_path):
    """TC-155（迁移部分）：已有课程记为 Python、已有讲义开放给全体、已有学生邀请批次各成一个班级（测评批次除外）；可回退再升回。"""
    from app.db.database import make_engine, migrate
    eng = make_engine(str(tmp_path / 'd.db'))
    migrate(eng, '0007')
    t = '2026-12-01T00:00:00Z'
    with eng.begin() as c:
        x = c.exec_driver_sql
        x(f"INSERT INTO course (id, name, unit_ids_json, created_at) VALUES (1, 'c', '[]', '{t}')")
        x(f"INSERT INTO user (id, login_name, display_name, role, secret_hash, disabled, created_at) VALUES "
          f"(1, 'T01', 'T01', 'teacher', 'x', 0, '{t}'), (2, 'S01', 'S01', 'student', 'x', 0, '{t}'), "
          f"(3, 'S02', 'S02', 'student', 'x', 0, '{t}'), (4, 'S03', 'S03', 'student', 'x', 0, '{t}')")
        x(f"INSERT INTO course_member (course_id, user_id, role, created_at) VALUES (1, 1, 'teacher', '{t}'), "
          f"(1, 2, 'student', '{t}'), (1, 3, 'student', '{t}'), (1, 4, 'student', '{t}')")
        x(f"INSERT INTO invite (user_id, course_id, batch, created_by, created_at) VALUES (2, 1, '秋季一班', 1, '{t}'), "
          f"(3, 1, '秋季一班', 1, '{t}'), (4, 1, 'eval-1', 1, '{t}')")
        x(f"INSERT INTO lecture (id, course_id, title, is_sample, status, created_by, created_at) VALUES "
          f"(1, 1, 'L', 0, 'active', 1, '{t}')")
    migrate(eng, '0011')
    with eng.connect() as c:
        x = c.exec_driver_sql
        assert x('SELECT domain, has_code, domain_auto FROM course').one() == ('Python', 1, 0)
        assert x('SELECT lecture_id, target, target_id FROM lecture_scope').all() == [(1, 'all', None)]
        assert x('SELECT name FROM course_group').all() == [('秋季一班',)]
        assert sorted(r[0] for r in x('SELECT user_id FROM course_group_member')) == [2, 3]
    migrate(eng, 'head')
    migrate(eng, '0007', True)
    assert 'domain' not in {col['name'] for col in inspect(eng).get_columns('course')}
    assert 'lecture_scope' not in inspect(eng).get_table_names()
    migrate(eng, 'head')
    eng.dispose()


def test_migration_0011_turn_versions(tmp_path):
    """TC-181（迁移部分）：已有轮次补上所在对话的知识版本与设置版本；没改过名的默认课程名记为系统起的；可回退再升回。"""
    from app.db.database import make_engine, migrate
    eng = make_engine(str(tmp_path / 'd.db'))
    migrate(eng, '0010')
    t = '2026-12-01T00:00:00Z'
    import sqlite3
    db = sqlite3.connect(str(tmp_path / 'd.db'))
    db.executescript(f"""
        INSERT INTO course (id, name, unit_ids_json, created_at) VALUES (1, 'Python 程序设计', '[]', '{t}'), (2, '大学物理', '[]', '{t}');
        INSERT INTO user (id, login_name, display_name, role, secret_hash, disabled, created_at) VALUES (1, 'S01', 'S01', 'student', 'x', 0, '{t}');
        INSERT INTO model (id, name, base_url, model_name, endpoint_key, source, created_at) VALUES (1, 'm', 'http://x', 'm', 'k', 'cloud', '{t}');
        INSERT INTO course_config (id, course_id, version, tutor_model_id, reviewer_model_id, guard_level, created_by, created_at)
               VALUES (7, 1, 1, 1, 1, 'full', 1, '{t}');
        INSERT INTO kb_version (id, course_id, n, reason, runtime_json, sha256, created_at) VALUES (5, 1, 1, 'r', '{{}}', 'h', '{t}');
        INSERT INTO session (id, user_id, course_id, config_id, guard_level, tutor_model_id, reviewer_model_id, origin, kb_version_id,
                             started_at, last_active_at) VALUES (1, 1, 1, 7, 'full', 1, 1, 'live', 5, '{t}', '{t}');
        INSERT INTO turn (id, session_id, seq, status, kind, student_text, prompt_version, created_at)
               VALUES (1, 1, 1, 'done', 'message', 'hi', 'v', '{t}');
    """)
    db.commit()
    db.close()
    migrate(eng, 'head')
    with eng.connect() as c:
        x = c.exec_driver_sql
        assert x('SELECT kb_version_id, config_id FROM turn').one() == (5, 7)
        assert x('SELECT id, name_auto FROM course ORDER BY id').all() == [(1, 1), (2, 0)]
    migrate(eng, '0010', True)
    assert 'kb_version_id' not in {col['name'] for col in inspect(eng).get_columns('turn')}
    assert 'accept_task_id' not in {col['name'] for col in inspect(eng).get_columns('lecture_version')}
    migrate(eng, 'head')
    eng.dispose()
