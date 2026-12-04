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
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == []
    with container.db.engine.connect() as conn:
        assert conn.exec_driver_sql('PRAGMA journal_mode').scalar() == 'wal'
        assert conn.exec_driver_sql('PRAGMA foreign_keys').scalar() == 1
    assert len(inspect(container.db.engine).get_table_names()) == 25        # 24 张表 + alembic_version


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
