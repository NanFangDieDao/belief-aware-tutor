"""班级与学习范围（第 8 轮 N8-05，DOC-04 5.8）。

- 班级（course_group）是课程里的学生分组，可以改名；一个学生可以在多个班级。生成学生邀请码时选一个班级或新建一个。
- 讲义开放给谁（lecture_scope）：全体、某几个班级、个别学生；没有记录的讲义不对学生开放，新导入的讲义默认如此。
- 学生每一轮按当前范围取可用的讲义（allowed_lectures），所以改了范围立即生效；已有对话保留，之后不再用被移出的讲义。
"""
import json

from sqlalchemy import delete, func, or_, select

from app.core.clock import utcnow
from app.core.errors import AppError
from app.db.models import AdminLog, CourseGroup, CourseGroupMember, CourseMember, Invite, Lecture, LectureScope, User

NAME_MAX = 40


def allowed_lectures(s, uid: int, cid: int) -> set[int]:
    """学生 uid 在课程 cid 中能用的讲义编号（启用中的讲义里，开放给全体、开放给他所在班级或开放给他本人的）。"""
    groups = select(CourseGroupMember.group_id).where(CourseGroupMember.user_id == uid)
    q = (select(LectureScope.lecture_id).join(Lecture, Lecture.id == LectureScope.lecture_id)
         .where(Lecture.course_id == cid, Lecture.status == 'active',
                or_(LectureScope.target == 'all',
                    (LectureScope.target == 'group') & LectureScope.target_id.in_(groups),
                    (LectureScope.target == 'user') & (LectureScope.target_id == uid))))
    return set(s.scalars(q))


def scope_of(s, lid: int) -> dict:
    """讲义的开放范围：{all, groups: [{id, name}], users: [{id, login_name}], closed}；三项都空表示未开放。"""
    rows = s.scalars(select(LectureScope).where(LectureScope.lecture_id == lid)).all()
    gids = [r.target_id for r in rows if r.target == 'group']
    uids = [r.target_id for r in rows if r.target == 'user']
    groups = s.execute(select(CourseGroup.id, CourseGroup.name).where(CourseGroup.id.in_(gids)).order_by(CourseGroup.name)).all() if gids else []
    users = s.execute(select(User.id, User.login_name).where(User.id.in_(uids)).order_by(User.login_name)).all() if uids else []
    # closed：教师明确设为不开放（保存过开放范围、现在三项都空）；新导入、还没选过的讲义为假（W10-02）
    closed = not rows and s.scalar(select(AdminLog.id).where(AdminLog.action == 'lecture.scope', AdminLog.target == f'lecture:{lid}')
                                   .limit(1)) is not None
    return {'all': any(r.target == 'all' for r in rows), 'groups': [{'id': g.id, 'name': g.name} for g in groups],
            'users': [{'id': u.id, 'login_name': u.login_name} for u in users], 'closed': closed}


class ScopeService:
    def __init__(self, db):
        self.db = db

    @staticmethod
    def _teacher(p, cid):
        if p.role != 'teacher' or cid not in p.course_ids:
            raise AppError('E_FORBIDDEN')

    def _log(self, s, p, action, target, detail):
        s.add(AdminLog(user_id=p.id, action=action, target=target, detail_json=json.dumps(detail, ensure_ascii=False), created_at=utcnow()))

    def _group(self, s, p, gid) -> CourseGroup:
        g = s.get(CourseGroup, gid)
        if g is None:
            raise AppError('E_NOT_FOUND')
        self._teacher(p, g.course_id)
        return g

    @staticmethod
    def _students(s, cid) -> list:
        from app.services.tutor import EVAL_BATCH  # 避免循环导入
        evals = select(Invite.user_id).where(Invite.batch.startswith(EVAL_BATCH))
        return s.execute(select(User.id, User.login_name).join(CourseMember, CourseMember.user_id == User.id)
                         .where(CourseMember.course_id == cid, CourseMember.role == 'student', User.disabled == 0,
                                ~User.id.in_(evals)).order_by(User.login_name)).all()

    @staticmethod
    def _name(name: str) -> str:
        name = (name or '').strip()
        if not 1 <= len(name) <= NAME_MAX:
            raise AppError('E_VALIDATION', detail={'fields': ['name']})
        return name

    # ---------------------------------------------------------------- 班级
    def groups(self, p, cid) -> dict:
        self._teacher(p, cid)
        with self.db.tx() as s:
            return self._groups(s, cid)

    def _groups(self, s, cid) -> dict:
        gs = s.scalars(select(CourseGroup).where(CourseGroup.course_id == cid).order_by(CourseGroup.created_at, CourseGroup.id)).all()
        members: dict[int, list[int]] = {}
        for gid, uid in s.execute(select(CourseGroupMember.group_id, CourseGroupMember.user_id)
                                  .where(CourseGroupMember.group_id.in_([g.id for g in gs]))):
            members.setdefault(gid, []).append(uid)
        studs = self._students(s, cid)
        live = {u.id for u in studs}
        return {'groups': [{'id': g.id, 'name': g.name, 'members': [u for u in members.get(g.id, []) if u in live]} for g in gs],
                'students': [{'id': u.id, 'login_name': u.login_name} for u in studs]}

    def create_group(self, p, cid, name) -> dict:
        self._teacher(p, cid)
        name = self._name(name)
        with self.db.tx() as s:
            if s.scalar(select(func.count()).select_from(CourseGroup).where(CourseGroup.course_id == cid, CourseGroup.name == name)):
                raise AppError('E_VALIDATION', '已有同名的班级。', {'fields': ['name']})
            s.add(CourseGroup(course_id=cid, name=name, created_at=utcnow()))
            self._log(s, p, 'group.create', f'course:{cid}', {'name': name})
            s.flush()
            return self._groups(s, cid)

    def ensure_group(self, s, cid, name) -> int:
        """生成邀请码时用：同名班级已有则沿用，否则新建。返回班级编号。"""
        name = self._name(name)
        g = s.scalar(select(CourseGroup).where(CourseGroup.course_id == cid, CourseGroup.name == name))
        if g is None:
            g = CourseGroup(course_id=cid, name=name, created_at=utcnow())
            s.add(g)
            s.flush()
        return g.id

    def patch_group(self, p, gid, name=None, add=(), remove=()) -> dict:
        with self.db.tx() as s:
            g = self._group(s, p, gid)
            if name is not None and name.strip() != g.name:
                name = self._name(name)
                if s.scalar(select(func.count()).select_from(CourseGroup).where(CourseGroup.course_id == g.course_id,
                                                                                 CourseGroup.name == name, CourseGroup.id != g.id)):
                    raise AppError('E_VALIDATION', '已有同名的班级。', {'fields': ['name']})
                g.name = name
            studs = {u.id for u in self._students(s, g.course_id)}
            if any(u not in studs for u in add):
                raise AppError('E_VALIDATION', '只能加入本课程的学生。', {'fields': ['add']})
            have = set(s.scalars(select(CourseGroupMember.user_id).where(CourseGroupMember.group_id == g.id)))
            s.add_all(CourseGroupMember(group_id=g.id, user_id=u) for u in set(add) - have)
            if remove:
                s.execute(delete(CourseGroupMember).where(CourseGroupMember.group_id == g.id, CourseGroupMember.user_id.in_(list(remove))))
            self._log(s, p, 'group.update', f'group:{g.id}', {'name': g.name, 'add': len(set(add) - have), 'remove': len(remove)})
            s.flush()
            return self._groups(s, g.course_id)

    def delete_group(self, p, gid) -> dict:
        with self.db.tx() as s:
            g = self._group(s, p, gid)
            cid = g.course_id
            s.execute(delete(CourseGroupMember).where(CourseGroupMember.group_id == g.id))
            s.execute(delete(LectureScope).where(LectureScope.target == 'group', LectureScope.target_id == g.id))
            self._log(s, p, 'group.delete', f'group:{g.id}', {'name': g.name})
            s.delete(g)
            s.flush()
            return self._groups(s, cid)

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

    def set_scope(self, p, lid, all_: bool, groups: list[int], users: list[int]) -> dict:
        with self.db.tx() as s:
            lec = self._lecture(s, p, lid)
            ok_g = set(s.scalars(select(CourseGroup.id).where(CourseGroup.course_id == lec.course_id)))
            ok_u = {u.id for u in self._students(s, lec.course_id)}
            if any(g not in ok_g for g in groups) or any(u not in ok_u for u in users):
                raise AppError('E_VALIDATION', detail={'fields': ['groups', 'users']})
            s.execute(delete(LectureScope).where(LectureScope.lecture_id == lec.id))
            if all_:
                s.add(LectureScope(lecture_id=lec.id, target='all', target_id=None))
            else:
                s.add_all(LectureScope(lecture_id=lec.id, target='group', target_id=g) for g in sorted(set(groups)))
                s.add_all(LectureScope(lecture_id=lec.id, target='user', target_id=u) for u in sorted(set(users)))
            self._log(s, p, 'lecture.scope', f'lecture:{lec.id}', {'all': all_, 'groups': sorted(set(groups)), 'users': len(set(users))})
            s.flush()
            return scope_of(s, lec.id)
