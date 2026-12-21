"""数据库备份（DOC-03 第 8 节，DOC-11）：SQLite 在线备份，不需要停服务。

用法（backend 目录下，配置取自 BAT_* 环境变量）：
  python tools/backup.py once                   立即备份一次（数据库 + 上传的讲义文件），并删除超过保留天数的每日备份
  python tools/backup.py loop                   常驻：每天在 BAT_BACKUP_AT（北京时间，默认 04:00）备份一次；启动时当天还没有备份就先备份
  python tools/backup.py snapshot --tag eval5   完整快照（数据库 + 日志），单独存放，不会被自动删除
  python tools/backup.py list                   列出已有备份
  python tools/backup.py restore <备份文件> --yes   用备份替换当前数据库（必须先停应用），原数据库改名保留
  python tools/backup.py restore-files <文件备份目录> --yes   用某天的文件备份替换讲义文件目录（必须先停应用），原目录改名保留

每日备份为 <备份目录>/daily/app-<北京时间>.db.gz 与 <备份目录>/daily/files-<北京时间>/（R16-09）；
快照为 <备份目录>/snapshots/snapshot-<北京时间>-<标签>.tar.gz。
每个备份写完后先做完整性检查，通过后才改成正式文件名。
讲义文件上传后不再改动，所以文件备份与前一天相同的文件用硬链接，14 天的文件备份只占约一份的空间。
"""
import argparse
import datetime as dt
import gzip
import os
import shutil
import sqlite3
import sys
import tarfile
import tempfile
import time
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.core.settings import Settings

BJ = ZoneInfo('Asia/Shanghai')


def now_bj():
    return dt.datetime.now(BJ)


def _copy_db(src, dst):
    """在线备份并做完整性检查。"""
    with sqlite3.connect(f'file:{src}?mode=ro', uri=True, timeout=30) as a, sqlite3.connect(dst) as b:
        a.backup(b, pages=1024, sleep=0.05)
    with sqlite3.connect(dst) as b:
        ok = b.execute('PRAGMA integrity_check').fetchone()[0]
    if ok != 'ok':
        raise RuntimeError(f'备份完整性检查未通过：{ok}')


FILE_DIRS = ('lectures',)          # 数据目录下要备份的上传文件目录


def _latest_files(d, exclude=None):
    xs = sorted(x for x in os.listdir(d) if x.startswith('files-') and os.path.isdir(os.path.join(d, x)) and x != exclude)
    return os.path.join(d, xs[-1]) if xs else None


def copy_files(st: Settings, stamp: str) -> tuple[str, int, int]:
    """把上传的文件备份到 daily/files-<stamp>/；与上一份文件备份相同（大小、修改时间一致）的用硬链接。返回（目录，文件数，新复制数）。"""
    d = os.path.join(st.backup_dir, 'daily')
    os.makedirs(d, exist_ok=True)
    final = os.path.join(d, f'files-{stamp}')
    prev = _latest_files(d, exclude=os.path.basename(final))
    part = final + '.part'
    shutil.rmtree(part, ignore_errors=True)
    os.makedirs(part)
    n = fresh = 0
    for top in FILE_DIRS:
        src_top = os.path.join(st.data_dir, top)
        for root, _dirs, files in os.walk(src_top):
            for name in files:
                src = os.path.join(root, name)
                rel = os.path.relpath(src, st.data_dir)
                dst = os.path.join(part, rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                old = os.path.join(prev, rel) if prev else None
                a = os.stat(src)
                if old and os.path.isfile(old):
                    b = os.stat(old)
                    if b.st_size == a.st_size and int(b.st_mtime) == int(a.st_mtime):
                        try:
                            os.link(old, dst)
                            n += 1
                            continue
                        except OSError:
                            pass
                shutil.copy2(src, dst)
                n += 1
                fresh += 1
    if os.path.exists(final):
        shutil.rmtree(final)
    os.replace(part, final)
    return final, n, fresh


def once(st: Settings, stamp=None) -> str:
    if not os.path.isfile(st.db_path):
        raise SystemExit(f'找不到数据库：{st.db_path}')
    d = os.path.join(st.backup_dir, 'daily')
    os.makedirs(d, exist_ok=True)
    stamp = stamp or now_bj().strftime('%Y%m%d-%H%M%S')
    final = os.path.join(d, f'app-{stamp}.db.gz')
    with tempfile.TemporaryDirectory(dir=d) as tmp:
        raw = os.path.join(tmp, 'app.db')
        _copy_db(st.db_path, raw)
        part = final + '.part'
        with open(raw, 'rb') as f, gzip.open(part, 'wb', compresslevel=6) as g:
            shutil.copyfileobj(f, g)
        os.replace(part, final)
    fdir, n, fresh = copy_files(st, stamp)
    prune(st)
    print(f'{now_bj():%Y-%m-%d %H:%M:%S} 备份完成：{final}（{os.path.getsize(final) / 2**20:.1f} MB）；'
          f'文件 {n} 个（新复制 {fresh} 个）→ {fdir}', flush=True)
    return final


def prune(st: Settings, today=None):
    d = os.path.join(st.backup_dir, 'daily')
    if not os.path.isdir(d):
        return []
    cutoff = (today or now_bj().date()) - dt.timedelta(days=st.backup_keep_days)
    removed = []
    for f in sorted(os.listdir(d)):
        path = os.path.join(d, f)
        if f.startswith('app-') and f.endswith('.db.gz'):
            day = dt.date(int(f[4:8]), int(f[8:10]), int(f[10:12]))
            if day < cutoff:
                os.remove(path)
                removed.append(f)
        elif f.startswith('files-') and os.path.isdir(path) and f[6:14].isdigit():
            day = dt.date(int(f[6:10]), int(f[10:12]), int(f[12:14]))
            if day < cutoff:
                shutil.rmtree(path)
                removed.append(f)
    return removed


def has_today(st: Settings) -> bool:
    d = os.path.join(st.backup_dir, 'daily')
    tag = f'app-{now_bj():%Y%m%d}'
    return os.path.isdir(d) and any(f.startswith(tag) and f.endswith('.db.gz') for f in os.listdir(d))


def next_run(at: str, now=None) -> dt.datetime:
    now = now or now_bj()
    h, m = (int(x) for x in at.split(':'))
    t = now.replace(hour=h, minute=m, second=0, microsecond=0)
    return t if t > now else t + dt.timedelta(days=1)


def loop(st: Settings):
    print(f'备份守护已启动：每天 {st.backup_at}（北京时间），保留 {st.backup_keep_days} 天，目录 {st.backup_dir}', flush=True)
    if not has_today(st):
        _safe_once(st)
    while True:
        t = next_run(st.backup_at)
        time.sleep(max(1.0, (t - now_bj()).total_seconds()))
        _safe_once(st)


def _safe_once(st):
    try:
        once(st)
    except Exception as e:  # noqa: BLE001  守护进程不因一次失败退出，下次照常
        print(f'{now_bj():%Y-%m-%d %H:%M:%S} 备份失败：{type(e).__name__}: {e}', flush=True)


def snapshot(st: Settings, tag: str) -> str:
    d = os.path.join(st.backup_dir, 'snapshots')
    os.makedirs(d, exist_ok=True)
    name = f'snapshot-{now_bj():%Y%m%d-%H%M%S}' + (f'-{tag}' if tag else '')
    final = os.path.join(d, name + '.tar.gz')
    with tempfile.TemporaryDirectory(dir=d) as tmp:
        raw = os.path.join(tmp, 'app.db')
        _copy_db(st.db_path, raw)
        part = final + '.part'
        with tarfile.open(part, 'w:gz') as tar:
            tar.add(raw, arcname=f'{name}/app.db')
            if os.path.isdir(st.log_dir):
                tar.add(st.log_dir, arcname=f'{name}/logs')
        os.replace(part, final)
    print(f'快照完成：{final}（{os.path.getsize(final) / 2**20:.1f} MB）')
    return final


def list_backups(st: Settings):
    for sub in ('daily', 'snapshots'):
        d = os.path.join(st.backup_dir, sub)
        files = sorted(os.listdir(d)) if os.path.isdir(d) else []
        print(f'{sub}（{len(files)} 个）')
        for f in files:
            p = os.path.join(d, f)
            if os.path.isdir(p):
                k = sum(len(fs) for _r, _d, fs in os.walk(p))
                print(f'  {f}/  {k} 个文件')
            else:
                print(f'  {f}  {os.path.getsize(p) / 2**20:.1f} MB')


def restore(st: Settings, path: str, yes: bool):
    if not yes:
        raise SystemExit('恢复会替换当前数据库。确认应用已停止（supervisorctl stop app）后加 --yes 再运行。')
    with tempfile.TemporaryDirectory(dir=os.path.dirname(st.db_path)) as tmp:
        raw = os.path.join(tmp, 'app.db')
        if path.endswith('.tar.gz'):
            with tarfile.open(path) as tar:
                m = next(x for x in tar.getmembers() if x.name.endswith('/app.db'))
                with tar.extractfile(m) as f, open(raw, 'wb') as g:
                    shutil.copyfileobj(f, g)
        else:
            with (gzip.open(path, 'rb') if path.endswith('.gz') else open(path, 'rb')) as f, open(raw, 'wb') as g:
                shutil.copyfileobj(f, g)
        with sqlite3.connect(raw) as c:
            ok = c.execute('PRAGMA integrity_check').fetchone()[0]
        if ok != 'ok':
            raise SystemExit(f'备份文件完整性检查未通过：{ok}')
        if os.path.exists(st.db_path):
            keep = f'{st.db_path}.before-restore-{now_bj():%Y%m%d-%H%M%S}'
            os.replace(st.db_path, keep)
            print(f'原数据库已改名为：{keep}')
        for suffix in ('-wal', '-shm'):
            if os.path.exists(st.db_path + suffix):
                os.remove(st.db_path + suffix)
        os.replace(raw, st.db_path)
    print(f'已恢复：{path} → {st.db_path}。现在可以启动应用（supervisorctl start app）。')


def restore_files(st: Settings, path: str, yes: bool):
    if not yes:
        raise SystemExit('恢复会替换当前的讲义文件目录。确认应用已停止（supervisorctl stop app）后加 --yes 再运行。')
    if not os.path.isdir(path):
        raise SystemExit(f'找不到文件备份目录：{path}')
    stamp = now_bj().strftime('%Y%m%d-%H%M%S')
    for top in FILE_DIRS:
        cur, src = os.path.join(st.data_dir, top), os.path.join(path, top)
        if os.path.exists(cur):
            keep = f'{cur}.before-restore-{stamp}'
            os.replace(cur, keep)
            print(f'原目录已改名为：{keep}')
        if os.path.isdir(src):
            shutil.copytree(src, cur)
    print(f'已恢复：{path} → {st.data_dir}。现在可以启动应用（supervisorctl start app）。')


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('once')
    sub.add_parser('loop')
    sub.add_parser('list')
    s = sub.add_parser('snapshot')
    s.add_argument('--tag', default='')
    r = sub.add_parser('restore')
    r.add_argument('path')
    r.add_argument('--yes', action='store_true')
    rf = sub.add_parser('restore-files')
    rf.add_argument('path')
    rf.add_argument('--yes', action='store_true')
    args = ap.parse_args(argv)
    st = Settings.from_env()
    if args.cmd == 'once':
        once(st)
    elif args.cmd == 'loop':
        loop(st)
    elif args.cmd == 'list':
        list_backups(st)
    elif args.cmd == 'snapshot':
        snapshot(st, args.tag)
    elif args.cmd == 'restore-files':
        restore_files(st, args.path, args.yes)
    else:
        restore(st, args.path, args.yes)


if __name__ == '__main__':
    main()
