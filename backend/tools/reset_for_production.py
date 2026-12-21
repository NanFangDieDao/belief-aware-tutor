"""投产前清空（第 16 轮 R16-06）：去掉测试阶段留下的全部数据，只留一个教师账号，再建一个新的测试学生。

默认只列出会删什么、会留什么，不改任何东西；加 --apply 才执行。执行前先把数据库和数据目录里的
讲义文件、导出、评估账号、缓存、日志整份备份到 <数据目录>/backup-<北京时间>/，校验通过后才动数据。

清空范围（项目负责人 12-21 选定“全部清空，包括模型”）：
  - 账号：只留一个教师账号（默认 A01；没有 A01 时留编号最小的教师，可用 --keep 指定），其余教师和学生全部删除；
    再新建一个测试学生（编号从 S001 起），邀请码只打印在终端，不写日志、不写文件。
  - 模型登记、体检、课程与课程设置、讲义与知识条目、班级、邀请批次、对话、练习与提交、误解、评估批次、
    任务、调用记录、操作记录、登录会话：全部删除。
  - 编号计数器清零，最后 VACUUM。
  - 数据目录：lectures/、exports/、eval/、cache/ 清空，logs/ 下的日志移入备份；backups/ 下已有的每日备份不动。
  - .env 里的密钥不动。

用法（服务器上；先停应用，执行完再启动）：
  /root/bat-venv/bin/supervisorctl -c /root/bat/deploy/supervisord.conf stop app      # 程序名是 app（R16-18）
  /root/bat/deploy/cli.sh tools/reset_for_production.py            # 只列清单
  /root/bat/deploy/cli.sh tools/reset_for_production.py --apply    # 备份、清空、建测试学生
  /root/bat-venv/bin/supervisorctl -c /root/bat/deploy/supervisord.conf start app
"""
import argparse
import datetime as dt
import os
import shutil
import sqlite3
import sys
import urllib.request
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.settings import Settings  # noqa: E402

BJ = ZoneInfo('Asia/Shanghai')
FOLDERS = ('lectures', 'exports', 'eval', 'cache')          # 清空
KEEP_TABLES = {'user', 'invite', 'alembic_version', 'sqlite_sequence'}
TABLE_NAMES = {
    'user': '账号', 'invite': '邀请码', 'auth_session': '登录会话', 'course': '课程', 'course_config': '课程设置',
    'course_member': '课程教师与成员', 'course_scope': '课程开放范围', 'lecture_scope': '讲义开放范围',
    'student_group': '班级', 'student_group_member': '班级成员', 'enrollment': '选课记录', 'model': '模型登记',
    'checkup': '体检', 'checkup_sample': '体检样本', 'eval_run': '评估批次', 'session': '对话', 'turn': '对话轮次',
    'turn_version': '轮次版本', 'session_state': '对话状态', 'stance_entry': '导师立场记录', 'student_mu': '学生误解记录',
    'student_mu_current': '学生当前误解', 'event': '事件', 'llm_call': '模型调用记录', 'admin_log': '操作记录',
    'task': '后台任务', 'audit': '核对', 'audit_sample': '核对样本', 'kb_draft': '知识条目草稿', 'lecture': '讲义',
    'lecture_version': '讲义版本', 'section': '讲义章节', 'chunk': '讲义片段', 'topic': '知识点', 'claim': '知识条目',
    'claim_proposal': '待确认条目', 'misconception': '误解条目', 'excerpt': '讲义摘录', 'kb_version': '知识库版本',
    'kb_version_lecture': '知识库版本与讲义', 'turn_retrieval': '检索记录', 'exercise': '练习', 'submission': '练习提交',
    'progress_topic': '学习进度',
}


def now_bj():
    return dt.datetime.now(BJ)


def fts(con):
    return [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND sql LIKE 'CREATE VIRTUAL TABLE%'")]


def tables(con):
    """普通表（全文索引表和它的影子表除外：它们随内容表重建）。"""
    v = fts(con)
    return [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")
            if r[0] not in v and not any(r[0].startswith(x + '_') for x in v)]


def count(con, t, where='', args=()):
    return con.execute(f'SELECT COUNT(*) FROM "{t}" {where}', args).fetchone()[0]


def keep_teacher(con, login=None):
    if login:
        row = con.execute("SELECT id, login_name FROM user WHERE login_name=? AND role='teacher'", (login,)).fetchone()
        if row is None:
            sys.exit(f'找不到教师账号 {login}')
        return row
    row = con.execute("SELECT id, login_name FROM user WHERE login_name='A01' AND role='teacher'").fetchone()
    return row or con.execute("SELECT id, login_name FROM user WHERE role='teacher' ORDER BY id LIMIT 1").fetchone()


def folder_size(path):
    n, size = 0, 0
    for root, _dirs, files in os.walk(path):
        for f in files:
            n += 1
            try:
                size += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return n, size


def listing(con, st, keep):
    """当前数据库与数据目录的清单（执行前后各打印一次）。"""
    out = ['数据库：' + st.db_path]
    users = con.execute('SELECT role, COUNT(*) FROM user GROUP BY role').fetchall()
    out.append('账号：' + ('，'.join(f"{'教师' if r == 'teacher' else '学生'} {n} 个" for r, n in users) or '无'))
    if keep:
        out.append(f'保留的教师账号：{keep[1]}')
    for t in tables(con):
        if t in ('user', 'alembic_version'):
            continue
        n = count(con, t)
        if n:
            out.append(f'  {TABLE_NAMES.get(t, t)}（{t}）：{n} 行')
    for name in FOLDERS + ('logs',):
        p = logs_dir(st) if name == 'logs' else os.path.join(st.data_dir, name)
        if p and os.path.isdir(p):
            n, size = folder_size(p)
            if n:
                out.append(f'  数据目录 {name}/：{n} 个文件，{size / 2**20:.1f} MB')
    return out


def logs_dir(st):
    return st.log_dir if st.log_dir and st.log_dir != '-' else None


def server_running(st):
    try:
        with urllib.request.urlopen(f'http://127.0.0.1:{st.port}/api/v1/health', timeout=2) as r:
            return r.status == 200
    except Exception:  # noqa: BLE001
        return False


def backup(st, stamp):
    """数据库在线备份并做完整性检查；数据目录下的文件夹整份复制并核对文件数。返回备份目录。"""
    dst = os.path.join(st.data_dir, f'backup-{stamp}')
    os.makedirs(dst)
    db_copy = os.path.join(dst, 'app.db')
    with sqlite3.connect(f'file:{st.db_path}?mode=ro', uri=True, timeout=30) as a, sqlite3.connect(db_copy) as b:
        a.backup(b)
    with sqlite3.connect(db_copy) as b:
        ok = b.execute('PRAGMA integrity_check').fetchone()[0]
        n_users = b.execute('SELECT COUNT(*) FROM user').fetchone()[0]
    with sqlite3.connect(f'file:{st.db_path}?mode=ro', uri=True) as a:
        if ok != 'ok' or n_users != a.execute('SELECT COUNT(*) FROM user').fetchone()[0]:
            sys.exit(f'数据库备份校验没通过（{ok}），没有做任何修改。备份在 {dst}')
    for name in FOLDERS + ('logs',):
        src = logs_dir(st) if name == 'logs' else os.path.join(st.data_dir, name)
        if src and os.path.isdir(src):
            shutil.copytree(src, os.path.join(dst, name))
            if folder_size(src)[0] != folder_size(os.path.join(dst, name))[0]:
                sys.exit(f'{name}/ 备份的文件数对不上，没有做任何修改。备份在 {dst}')
    return dst


def wipe(con, keep_id):
    con.execute('PRAGMA foreign_keys=OFF')
    with con:
        for t in tables(con):
            if t not in KEEP_TABLES:
                con.execute(f'DELETE FROM "{t}"')
        con.execute('DELETE FROM invite WHERE user_id != ?', (keep_id,))
        con.execute('UPDATE invite SET course_id = NULL, expires_at = NULL WHERE user_id = ?', (keep_id,))
        con.execute('DELETE FROM user WHERE id != ?', (keep_id,))
        for v in fts(con):                         # 讲义全文索引按（已清空的）内容表重建
            con.execute(f"INSERT INTO \"{v}\"(\"{v}\") VALUES ('rebuild')")
        if con.execute("SELECT 1 FROM sqlite_master WHERE name='sqlite_sequence'").fetchone():
            con.execute("DELETE FROM sqlite_sequence WHERE name NOT IN ('user', 'invite')")
            con.execute("UPDATE sqlite_sequence SET seq = (SELECT MAX(id) FROM user) WHERE name = 'user'")
            con.execute("UPDATE sqlite_sequence SET seq = (SELECT MAX(id) FROM invite) WHERE name = 'invite'")
    con.execute('PRAGMA foreign_keys=ON')
    bad = con.execute('PRAGMA foreign_key_check').fetchall()
    if bad:
        sys.exit(f'清空后外键检查没通过：{bad[:5]}')


def clear_folders(st):
    for name in FOLDERS:
        p = os.path.join(st.data_dir, name)
        if os.path.isdir(p):
            shutil.rmtree(p)
            os.makedirs(p)
    logs = logs_dir(st)
    if logs and os.path.isdir(logs):
        for f in os.listdir(logs):
            fp = os.path.join(logs, f)
            if os.path.isfile(fp):
                os.remove(fp)                     # 已复制进备份


def new_student(st):
    """用应用自己的账号服务新建测试学生，邀请码只返回给调用者打印。"""
    from app.db.database import Database
    from app.services.auth import AuthService
    db = Database(st.db_path)
    with db.tx() as s:
        return AuthService(db).create_user(s, 'student', None, batch='测试账号')


def main(argv=None):
    ap = argparse.ArgumentParser(description='投产前清空测试数据')
    ap.add_argument('--apply', action='store_true', help='执行（不加时只列清单）')
    ap.add_argument('--keep', help='保留的教师账号（默认 A01，没有时取编号最小的教师）')
    ap.add_argument('--no-student', action='store_true', help='不新建测试学生')
    ap.add_argument('--even-if-running', action='store_true', help='应用还在运行时也执行（不建议）')
    a = ap.parse_args(argv)
    st = Settings.from_env()
    if not os.path.isfile(st.db_path):
        sys.exit(f'找不到数据库：{st.db_path}')
    con = sqlite3.connect(st.db_path, timeout=30)
    keep = keep_teacher(con, a.keep)
    if keep is None:
        sys.exit('数据库里没有教师账号，不能清空。')
    print('== 现在的数据')
    print('\n'.join(listing(con, st, keep)))
    print()
    print('== 执行后')
    print(f'- 只留教师账号 {keep[1]}（邀请码不变），' + ('不新建学生' if a.no_student else '新建测试学生 S001，邀请码执行时打印在终端'))
    print('- 其余各表清空，编号从 1 重新开始；数据目录 ' + '、'.join(f'{x}/' for x in FOLDERS) + ' 清空，logs/ 移入备份')
    print('- 执行前整份备份到 ' + os.path.join(st.data_dir, 'backup-<北京时间>/') + '；backups/ 下的每日备份和 .env 不动')
    if not a.apply:
        print('\n这次只列清单，没有修改。确认后加 --apply 执行。')
        return 0
    if server_running(st) and not a.even_if_running:
        sys.exit(f'应用还在运行（端口 {st.port}），请先停掉再执行。')
    stamp = now_bj().strftime('%Y%m%d-%H%M%S')
    dst = backup(st, stamp)
    print(f'\n备份完成并通过校验：{dst}')
    wipe(con, keep[0])
    con.execute('VACUUM')
    clear_folders(st)
    created = None if a.no_student else new_student(st)
    print('\n== 清空后')
    print('\n'.join(listing(con, st, keep)))
    con.close()
    if created:
        print(f'\n测试学生：{created[0]}')
        print(f'邀请码（只显示这一次）：{created[1]}')
    print('\n完成。启动应用后用教师账号登录，从“登记模型”开始。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
