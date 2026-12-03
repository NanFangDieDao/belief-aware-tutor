"""备份脚本（DOC-11 第 6 节）：在线备份、完整性检查、按天清理、快照与恢复。"""
import datetime as dt
import gzip
import os
import sqlite3
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'tools'))
import backup as B

from app.core.settings import Settings


@pytest.fixture
def st(tmp_path):
    s = Settings(data_dir=str(tmp_path), log_dir=str(tmp_path / 'logs'))
    os.makedirs(s.log_dir)
    (tmp_path / 'logs' / 'app.log').write_text('{}\n')
    with sqlite3.connect(s.db_path) as c:
        c.execute('PRAGMA journal_mode=WAL')
        c.execute('CREATE TABLE t (x INTEGER)')
        c.executemany('INSERT INTO t VALUES (?)', [(i,) for i in range(1000)])
    return s


def rows(path):
    with sqlite3.connect(path) as c:
        return c.execute('SELECT count(*) FROM t').fetchone()[0]


def test_once_prune_restore(st, tmp_path):
    old = os.path.join(st.backup_dir, 'daily')
    os.makedirs(old)
    for day in (20, 14, 13):
        d = B.now_bj().date() - dt.timedelta(days=day)
        open(os.path.join(old, f'app-{d:%Y%m%d}-040000.db.gz'), 'wb').close()
    f = B.once(st)
    with gzip.open(f) as g, open(tmp_path / 'x.db', 'wb') as h:
        h.write(g.read())
    assert rows(tmp_path / 'x.db') == 1000
    left = sorted(os.listdir(old))
    assert len(left) == 3 and B.has_today(st)          # 20 天与 14 天前的被删，13 天前的保留
    with sqlite3.connect(st.db_path) as c:
        c.execute('DELETE FROM t')
    with pytest.raises(SystemExit):
        B.restore(st, f, yes=False)
    B.restore(st, f, yes=True)
    assert rows(st.db_path) == 1000
    assert any(n.startswith('app.db.before-restore-') for n in os.listdir(st.data_dir))


def test_snapshot_and_restore(st):
    f = B.snapshot(st, 'eval5')
    assert f.endswith('-eval5.tar.gz')
    with sqlite3.connect(st.db_path) as c:
        c.execute('DELETE FROM t')
    B.restore(st, f, yes=True)
    assert rows(st.db_path) == 1000


def test_next_run():
    now = dt.datetime(2026, 12, 3, 3, 0, tzinfo=B.BJ)
    assert B.next_run('04:00', now) == dt.datetime(2026, 12, 3, 4, 0, tzinfo=B.BJ)
    assert B.next_run('04:00', now.replace(hour=5)) == dt.datetime(2026, 12, 4, 4, 0, tzinfo=B.BJ)
