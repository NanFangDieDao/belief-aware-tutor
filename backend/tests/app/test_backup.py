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
    left = sorted(f for f in os.listdir(old) if f.endswith('.db.gz'))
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


def test_files_backup_links_unchanged(st, tmp_path):
    """R16-09：讲义文件每天备份；没变的文件用硬链接，超过保留天数的文件备份一起清掉，可以整目录恢复。"""
    lec = tmp_path / 'lectures' / '3'
    lec.mkdir(parents=True)
    (lec / '1.pdf').write_bytes(b'%PDF-1 a')
    B.once(st, stamp='20991230-040000')
    (lec / '2.md').write_text('# 第二版')
    B.once(st, stamp='20991231-040000')
    d = os.path.join(st.backup_dir, 'daily')
    a, b = os.path.join(d, 'files-20991230-040000'), os.path.join(d, 'files-20991231-040000')
    assert os.path.isfile(os.path.join(b, 'lectures', '3', '2.md'))
    assert os.stat(os.path.join(a, 'lectures', '3', '1.pdf')).st_ino == os.stat(os.path.join(b, 'lectures', '3', '1.pdf')).st_ino
    old = os.path.join(d, 'files-20200101-040000')
    os.makedirs(old)
    B.prune(st)
    assert not os.path.exists(old) and os.path.isdir(b)
    (lec / '1.pdf').write_bytes(b'broken')
    with pytest.raises(SystemExit):
        B.restore_files(st, b, yes=False)
    B.restore_files(st, b, yes=True)
    assert (lec / '1.pdf').read_bytes() == b'%PDF-1 a'
    assert any(n.startswith('lectures.before-restore-') for n in os.listdir(st.data_dir))
