"""班级、课程开放范围与讲义开放范围（第 8 轮 N8-05；第 11 轮 U11-03，DOC-04 5.8）。

- 班级（student_group）不属于某门课程，全部教师可见，可以改名；一个学生可以在多个班级。生成学生账号时选一个班级或新建一个。
- 课程开放给谁（course_scope）：全部学生账号（不含测评账号与已停用的）、某几个班级、个别学生；没有记录就是不开放。
- 讲义开放给谁：scope_mode 为 course 时随课程（新导入的默认）；为 custom 时按 lecture_scope，没有记录就是不开放，
  其中 all 指课程开放的全部学生。
- 学生能进的课程每个请求现算（student_courses）：开放给他的课程，加上已不开放、但他在里面学过的课程（只读，标“已结束”）；
  归档的课程都不算。测评账号照旧按 course_member。
- 学生每一轮按当前范围取可用的讲义（allowed_lectures），所以改了范围立即生效；已有对话保留，之后不再用被移出的讲义。
"""
import json

from sqlalchemy import delete, func, or_, select

from app.core.clock import utcnow
from app.core.errors import AppError
from app.db.models import (
    AdminLog,
    Course,
    CourseMember,
    CourseScope,
    Invite,
    Lecture,
    LectureScope,
    Session,
    StudentGroup,
    StudentGroupMember,
    User,
)

NAME_MAX = 40
EVAL_BATCH = 'eval:'                 # 与 tutor.EVAL_BATCH 相同；这里单列，避免循环导入
ENDED = '这门课已经结束。'


def eval_users():
    return select(Invite.user_id).where(Invite.batch.startswith(EVAL_BATCH))


def _my_groups(uid):
    return select(StudentGroupMember.group_id).where(StudentGroupMember.user_id == uid)


def open_course_ids(s, uid: int) -> set[int]:
    """开放给学生 uid 的课程（不看归档）。测评账号按 course_member。"""
    u = s.get(User, uid)
    if u is None or u.role != 'student':
        return set()
    if s.scalar(select(func.count()).select_from(Invite).where(Invite.user_id == uid, Invite.batch.startswith(EVAL_BATCH))):
        return set(s.scalars(select(CourseMember.course_id).where(CourseMember.user_id == uid, CourseMember.role == 'student')))
    conds = [(CourseScope.target == 'group') & CourseScope.target_id.in_(_my_groups(uid)),
             (CourseScope.target == 'user') & (CourseScope.target_id == uid)]
    if not u.disabled:
        conds.append(CourseScope.target == 'all')
    return set(s.scalars(select(CourseScope.course_id).where(or_(*conds))))


def studied_course_ids(s, uid: int) -> set[int]:
    """学生 uid 学过的课程：有至少一轮的对话（删除中的不算）。"""
    return set(s.scalars(select(Session.course_id).where(Session.user_id == uid, Session.origin == 'live', Session.n_turns > 0,
                                                         Session.archived != 2).distinct()))


def student_courses(s, uid: int) -> tuple[list[int], list[int]]:
    """(能进的课程, 其中开放的课程)。能进 = 开放给他的，加上他学过但已不开放的；归档的都不算。"""
    opened = open_course_ids(s, uid)
    seen = opened | studied_course_ids(s, uid)
    if not seen:
        return [], []
    live = set(s.scalars(select(Course.id).where(Course.id.in_(seen), Course.archived == 0)))
    return sorted(seen & live), sorted(opened & live)


def require_open(p, cid: int):
    """学生在已结束的课程里只能看，不能发消息、出题、提交。"""
    if p.role == 'student' and cid not in getattr(p, 'open_ids', p.course_ids):
        raise AppError('E_FORBIDDEN', ENDED)


def allowed_lectures(s, uid: int, cid: int) -> set[int]:
    """学生 uid 在课程 cid 中能用的讲义编号：启用中的讲义里，随课程的，或自定范围开放给全体、他所在班级、他本人的。
    课程本身开不开放由调用方按 student_courses 判断（已结束的课程照旧能看学过的讲义）。"""
    custom = select(LectureScope.lecture_id).where(or_(LectureScope.target == 'all',
                                                       (LectureScope.target == 'group') & LectureScope.target_id.in_(_my_groups(uid)),
                                                       (LectureScope.target == 'user') & (LectureScope.target_id == uid)))
    q = select(Lecture.id).where(Lecture.course_id == cid, Lecture.status == 'active',
                                 or_(Lecture.scope_mode == 'course', Lecture.id.in_(custom)))
    return set(s.scalars(q))


def _students_q():
    """全部学生账号（不含测评账号与已停用的）。"""
    return (select(User.id, User.login_name).where(User.role == 'student', User.disabled == 0, ~User.id.in_(eval_users()))
            .order_by(User.login_name))


def open_student_ids(s, cid: int) -> set[int]:
    """课程 cid 现在开放给的学生（不含测评账号与已停用的）。"""
    rows = s.execute(select(CourseScope.target, CourseScope.target_id).where(CourseScope.course_id == cid)).all()
    if any(t == 'all' for t, _ in rows):
        return {u.id for u in s.execute(_students_q())}
    gids = [i for t, i in rows if t == 'group']
    uids = {i for t, i in rows if t == 'user'}
    if gids:
        uids |= set(s.scalars(select(StudentGroupMember.user_id).where(StudentGroupMember.group_id.in_(gids))))
    if not uids:
        return set()
    return set(s.scalars(select(User.id).where(User.id.in_(uids), User.role == 'student', User.disabled == 0,
                                               ~User.id.in_(eval_users()))))


def _refs(s, rows):
    gids = [i for t, i in rows if t == 'group']
    uids = [i for t, i in rows if t == 'user']
    groups = s.execute(select(StudentGroup.id, StudentGroup.name).where(StudentGroup.id.in_(gids)).order_by(StudentGroup.name)).all() if gids else []
    # 已停用的、测评账号不列（W11-05）：它们不算在开放范围里，也不会被原样再提交一次
    users = s.execute(select(User.id, User.login_name).where(User.id.in_(uids), User.role == 'student', User.disabled == 0,
                                                             ~User.id.in_(eval_users())).order_by(User.login_name)).all() if uids else []
    return {'all': any(t == 'all' for t, _ in rows), 'groups': [{'id': g.id, 'name': g.name} for g in groups],
            'users': [{'id': u.id, 'login_name': u.login_name} for u in users]}


def course_scope_of(s, cid: int) -> dict:
    """课程的开放范围：{all, groups, users, closed, students}；三项都空就是不开放，students 为算出的人数。"""
    rows = s.execute(select(CourseScope.target, CourseScope.target_id).where(CourseScope.course_id == cid)).all()
    out = _refs(s, rows)
    out['closed'] = not (out['all'] or out['groups'] or out['users'])
    out['students'] = len(open_student_ids(s, cid)) if rows else 0
    return out


def scope_label(sc: dict) -> str:
    """开放范围的一句话摘要：全体学生 / 2 个班级 / 2 个班级和 3 名学生 / 不开放。"""
    if sc['all']:
        return '全体学生'
    parts = []
    if sc['groups']:
        parts.append(sc['groups'][0]['name'] if len(sc['groups']) == 1 else f"{len(sc['groups'])} 个班级")
    if sc['users']:
        parts.append(f"{len(sc['users'])} 名学生")
    # 数字前空一格：“3 个班级和 3 名学生”
    return ''.join(x if not i else ('和 ' if x[:1].isascii() else '和') + x for i, x in enumerate(parts)) or '不开放'


def scope_of(s, lid: int) -> dict:
    """讲义的开放范围：{mode, all, groups, users, closed, course}。mode 为 course 时 all/groups/users 为空，
    course 为课程现在的开放范围（讲义页第一项写“随课程（2 个班级）”）。"""
    lec = s.get(Lecture, lid)
    rows = s.execute(select(LectureScope.target, LectureScope.target_id).where(LectureScope.lecture_id == lid)).all()
    mode = lec.scope_mode
    if mode == 'custom' and rows and all(t == 'all' for t, _ in rows):
        mode = 'course'                  # 自定的“全体”= 课程开放的全部学生，就是随课程（W11-04）
    out = _refs(s, rows) if mode == 'custom' else {'all': False, 'groups': [], 'users': []}
    # closed：自定范围里一项都没选（W10-02 起明确设为不开放的讲义只写一行“不开放”）
    out['closed'] = mode == 'custom' and not (out['groups'] or out['users'])
    out['mode'] = mode
    cs = course_scope_of(s, lec.course_id)
    out['course'] = {'label': scope_label(cs), 'closed': cs['closed']}
    return out


class ScopeService:
    def __init__(self, db):
        self.db = db

    @staticmethod
    def _teacher(p, cid=None):
        if p.role != 'teacher' or (cid is not None and cid not in p.course_ids):
            raise AppError('E_FORBIDDEN')

    def _log(self, s, p, action, target, detail):
        s.add(AdminLog(user_id=p.id, action=action, target=target, detail_json=json.dumps(detail, ensure_ascii=False), created_at=utcnow()))

    def _group(self, s, p, gid) -> StudentGroup:
        self._teacher(p)
        g = s.get(StudentGroup, gid)
        if g is None:
            raise AppError('E_NOT_FOUND')
        return g

    @staticmethod
    def _name(name: str) -> str:
        name = (name or '').strip()
        if not 1 <= len(name) <= NAME_MAX:
            raise AppError('E_VALIDATION', detail={'fields': ['name']})
        return name

    @staticmethod
    def _dup(s, name, gid=None):
        q = select(func.count()).select_from(StudentGroup).where(StudentGroup.name == name)
        if gid is not None:
            q = q.where(StudentGroup.id != gid)
        if s.scalar(q):
            raise AppError('E_VALIDATION', '已有同名的班级。', {'fields': ['name']})

    # ---------------------------------------------------------------- 班级
    def groups(self, p, course_id: int | None = None) -> dict:
        """全部班级；带 course_id 时只列这门课开放了的班级和本课学生所在的班级（学情、名单的班级筛选，W11-08）。"""
        self._teacher(p, course_id)
        with self.db.tx() as s:
            out = self._groups(s)
            if course_id is not None:
                opened = set(s.scalars(select(CourseScope.target_id).where(CourseScope.course_id == course_id, CourseScope.target == 'group')))
                roster = open_student_ids(s, course_id) | set(s.scalars(
                    select(Session.user_id).where(Session.course_id == course_id, Session.origin == 'live', Session.n_turns > 0,
                                                  Session.archived != 2)))
                out['groups'] = [g for g in out['groups'] if g['id'] in opened or roster & set(g['members'])]
            return out

    def _groups(self, s) -> dict:
        gs = s.scalars(select(StudentGroup).order_by(StudentGroup.created_at, StudentGroup.id)).all()
        members: dict[int, list[int]] = {}
        for gid, uid in s.execute(select(StudentGroupMember.group_id, StudentGroupMember.user_id)):
            members.setdefault(gid, []).append(uid)
        courses: dict[int, list[dict]] = {}
        for gid, cid, name in s.execute(select(CourseScope.target_id, Course.id, Course.name).join(Course, Course.id == CourseScope.course_id)
                                        .where(CourseScope.target == 'group', Course.archived == 0).order_by(Course.id)):
            courses.setdefault(gid, []).append({'id': cid, 'name': name})
        studs = s.execute(_students_q()).all()
        live = {u.id for u in studs}
        return {'groups': [{'id': g.id, 'name': g.name, 'members': [u for u in members.get(g.id, []) if u in live],
                            'courses': courses.get(g.id, [])} for g in gs],
                'students': [{'id': u.id, 'login_name': u.login_name} for u in studs]}

    def create_group(self, p, name) -> dict:
        self._teacher(p)
        name = self._name(name)
        with self.db.tx() as s:
            self._dup(s, name)
            s.add(StudentGroup(name=name, created_at=utcnow()))
            self._log(s, p, 'group.create', 'group', {'name': name})
            s.flush()
            return self._groups(s)

    def ensure_group(self, s, name) -> int:
        """生成学生账号时用：同名班级已有则沿用，否则新建。返回班级编号。"""
        name = self._name(name)
        g = s.scalar(select(StudentGroup).where(StudentGroup.name == name))
        if g is None:
            g = StudentGroup(name=name, created_at=utcnow())
            s.add(g)
            s.flush()
        return g.id

    def patch_group(self, p, gid, name=None, add=(), remove=()) -> dict:
        with self.db.tx() as s:
            g = self._group(s, p, gid)
            if name is not None and name.strip() != g.name:
                name = self._name(name)
                self._dup(s, name, g.id)
                g.name = name
            studs = {u.id for u in s.execute(_students_q())}
            if any(u not in studs for u in add):
                raise AppError('E_VALIDATION', '只能加入学生账号。', {'fields': ['add']})
            have = set(s.scalars(select(StudentGroupMember.user_id).where(StudentGroupMember.group_id == g.id)))
            s.add_all(StudentGroupMember(group_id=g.id, user_id=u) for u in set(add) - have)
            if remove:
                s.execute(delete(StudentGroupMember).where(StudentGroupMember.group_id == g.id, StudentGroupMember.user_id.in_(list(remove))))
            self._log(s, p, 'group.update', f'group:{g.id}', {'name': g.name, 'add': len(set(add) - have), 'remove': len(remove)})
            s.flush()
            return self._groups(s)

    def delete_group(self, p, gid) -> dict:
        with self.db.tx() as s:
            g = self._group(s, p, gid)
            s.execute(delete(StudentGroupMember).where(StudentGroupMember.group_id == g.id))
            s.execute(delete(LectureScope).where(LectureScope.target == 'group', LectureScope.target_id == g.id))
            s.execute(delete(CourseScope).where(CourseScope.target == 'group', CourseScope.target_id == g.id))
            self._log(s, p, 'group.delete', f'group:{g.id}', {'name': g.name})
            s.delete(g)
            s.flush()
            return self._groups(s)

    def _check_refs(self, s, groups, users) -> list[int]:
        """校验所选班级与学生，返回要写入的学生：已停用的、测评账号悄悄略过（W11-05），不让整次保存失败；
        班级或学生真的不存在时说清是哪一项。"""
        ok_g = set(s.scalars(select(StudentGroup.id)))
        if any(g not in ok_g for g in groups):
            raise AppError('E_VALIDATION', '所选的班级已经删除，请重新选择。', detail={'fields': ['groups']})
        known = set(s.scalars(select(User.id).where(User.id.in_(set(users)), User.role == 'student'))) if users else set()
        if any(u not in known for u in users):
            raise AppError('E_VALIDATION', '所选的学生账号不存在，请重新选择。', detail={'fields': ['users']})
        live = {u.id for u in s.execute(_students_q())}
        return [u for u in users if u in live]

    # ---------------------------------------------------------------- 课程开放范围
    def get_course_scope(self, p, cid) -> dict:
        self._teacher(p, cid)
        with self.db.tx() as s:
            return course_scope_of(s, cid)

    def set_course_scope(self, p, cid, all_: bool, groups: list[int], users: list[int]) -> dict:
        self._teacher(p, cid)
        with self.db.tx() as s:
            if s.get(Course, cid) is None:
                raise AppError('E_NOT_FOUND')
            users = self._check_refs(s, groups, users)
            s.execute(delete(CourseScope).where(CourseScope.course_id == cid))
            if all_:
                s.add(CourseScope(course_id=cid, target='all', target_id=None))
            else:
                s.add_all(CourseScope(course_id=cid, target='group', target_id=g) for g in sorted(set(groups)))
                s.add_all(CourseScope(course_id=cid, target='user', target_id=u) for u in sorted(set(users)))
            self._log(s, p, 'course.scope', f'course:{cid}', {'all': all_, 'groups': sorted(set(groups)), 'users': len(set(users))})
            s.flush()
            return course_scope_of(s, cid)

    @staticmethod
    def open_group(s, cid, gid):
        """老的“为本课程生成学生账号”：所选班级还没开放这门课时加上（课程开全体的不用加）。"""
        rows = s.execute(select(CourseScope.target, CourseScope.target_id).where(CourseScope.course_id == cid)).all()
        if ('all', None) in rows or ('group', gid) in rows:
            return
        s.add(CourseScope(course_id=cid, target='group', target_id=gid))

    # ---------------------------------------------------------------- 讲义开放范围
    def get_scope(self, p, lid) -> dict:
        with self.db.tx() as s:
            lec = self._lecture(s, p, lid)
            return scope_of(s, lec.id)

    def _lecture(self, s, p, lid) -> Lecture:
        lec = s.get(Lecture, lid)
        if lec is None:
            raise AppError('E_NOT_FOUND')
        self._teacher(p, lec.course_id)
        return lec

    def set_scope(self, p, lid, all_: bool, groups: list[int], users: list[int], mode: str = 'custom') -> dict:
        """mode=course：随课程，其余字段忽略、自定记录清空；mode=custom：全体（课程开放的全部学生）、几个班级与个别学生，都不选就是不开放。"""
        if mode not in ('course', 'custom'):
            raise AppError('E_VALIDATION', detail={'fields': ['mode']})
        if mode == 'custom' and all_:
            mode = 'course'                  # 讲义一级的“全体”就是课程开放的全部学生（W11-04）
        with self.db.tx() as s:
            lec = self._lecture(s, p, lid)
            if mode == 'custom':
                users = self._check_refs(s, groups, users)
            s.execute(delete(LectureScope).where(LectureScope.lecture_id == lec.id))
            lec.scope_mode = mode
            if mode == 'custom':
                if all_:
                    s.add(LectureScope(lecture_id=lec.id, target='all', target_id=None))
                else:
                    s.add_all(LectureScope(lecture_id=lec.id, target='group', target_id=g) for g in sorted(set(groups)))
                    s.add_all(LectureScope(lecture_id=lec.id, target='user', target_id=u) for u in sorted(set(users)))
            self._log(s, p, 'lecture.scope', f'lecture:{lec.id}',
                      {'mode': mode, 'all': all_, 'groups': sorted(set(groups)), 'users': len(set(users))} if mode == 'custom' else {'mode': mode})
            s.flush()
            return scope_of(s, lec.id)
