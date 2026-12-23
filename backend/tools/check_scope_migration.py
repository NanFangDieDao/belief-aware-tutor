"""核对迁移 0012 前后每个学生能用的课程与讲义完全一致（第 11 轮 U11-03）。

用法：python tools/check_scope_migration.py <数据库文件>
只读原库：先复制一份到临时目录，在副本上按 0011 的规则算一遍，升级到最新后按新规则再算一遍，逐人比对。
原库须停在 0011（还没升级）。一致时输出人数并以 0 退出；不一致时列出差异并以 1 退出。
已停用的学生不比对：他们登录不了，迁移也不再把他们写进课程的开放范围（W11-05）。
"""
import os
import shutil
import sqlite3
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def before(path) -> dict:
    """0011 的规则：学生进的是 course_member 里的课程；讲义开放给全体、他所在班级或他本人的启用中讲义。"""
    db = sqlite3.connect(path)
    x = lambda q, *a: db.execute(q, a).fetchall()
    out = {}
    for (uid,) in x("SELECT id FROM user WHERE role = 'student' AND disabled = 0"):
        groups = {g for (g,) in x('SELECT group_id FROM course_group_member WHERE user_id = ?', uid)}
        courses = {}
        for (cid,) in x("SELECT course_id FROM course_member WHERE user_id = ? AND role = 'student'", uid):
            lids = set()
            for lid, target, tid in x("""SELECT l.id, s.target, s.target_id FROM lecture l JOIN lecture_scope s ON s.lecture_id = l.id
                                         WHERE l.course_id = ? AND l.status = 'active'""", cid):
                if target == 'all' or (target == 'group' and tid in groups) or (target == 'user' and tid == uid):
                    lids.add(lid)
            courses[cid] = lids
        out[uid] = courses
    db.close()
    return out


def after(path) -> dict:
    from sqlalchemy import select
    from sqlalchemy.orm import Session as OrmSession

    from app.db.database import make_engine
    from app.db.models import User
    from app.services.scope import allowed_lectures, open_course_ids
    eng = make_engine(path)
    out = {}
    with OrmSession(eng) as s:
        for uid in s.scalars(select(User.id).where(User.role == 'student', User.disabled == 0)):
            out[uid] = {cid: allowed_lectures(s, uid, cid) for cid in open_course_ids(s, uid)}
    eng.dispose()
    return out


def main(src):
    from app.db.database import make_engine, migrate
    tmp = tempfile.mkdtemp()
    try:
        path = os.path.join(tmp, 'copy.db')
        shutil.copy(src, path)
        for ext in ('-wal', '-shm'):
            if os.path.exists(src + ext):
                shutil.copy(src + ext, path + ext)
        rev = sqlite3.connect(path).execute('SELECT version_num FROM alembic_version').fetchone()[0]
        if rev != '0011':
            print(f'这个库在 {rev}，要在升级前（0011）核对。')
            return 2
        old = before(path)
        eng = make_engine(path)
        migrate(eng, 'head')
        eng.dispose()
        new = after(path)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    names = dict(sqlite3.connect(src).execute("SELECT id, login_name FROM user WHERE role = 'student'").fetchall())
    bad = []
    for uid in sorted(set(old) | set(new)):
        a, b = old.get(uid, {}), new.get(uid, {})
        if a != b:
            bad.append(f'{names.get(uid, uid)}：迁移前 {sorted((c, sorted(v)) for c, v in a.items())}，迁移后 {sorted((c, sorted(v)) for c, v in b.items())}')
    n_lec = sum(len(v) for c in old.values() for v in c.values())
    if bad:
        print(f'{len(bad)} 名学生迁移前后不一致：')
        print('\n'.join(bad))
        return 1
    off = sqlite3.connect(src).execute("SELECT COUNT(*) FROM user WHERE role = 'student' AND disabled = 1").fetchone()[0]
    print(f'一致：{len(old)} 名学生{f"（已停用的 {off} 名不比对）" if off else ""}，{sum(len(c) for c in old.values())} 个“学生-课程”，{n_lec} 个“学生-讲义”。')
    return 0


if __name__ == '__main__':
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
