"""后台任务的查询与控制（DOC-05 3.1）：只有教师可以查看与控制；体检的模型全系统共用，复盘限本课程或本人发起。"""
from pydantic import BaseModel
from sqlalchemy import select

from app.core.errors import AppError
from app.db.models import Audit, Lecture, LectureVersion, Session, Task, Turn


class TaskOut(BaseModel):
    id: int
    kind: str
    status: str
    progress_done: int
    progress_total: int
    error: str | None
    created_at: str
    started_at: str | None
    finished_at: str | None


class TaskService:
    def __init__(self, db, runner):
        self.db, self.runner = db, runner

    def get(self, p, task_id) -> TaskOut:
        with self.db.tx() as s:
            t = s.get(Task, task_id)
            if t is None:
                raise AppError('E_NOT_FOUND')
            if p.role != 'teacher':                      # 体检的模型全系统共用，任一教师可查看与控制
                raise AppError('E_FORBIDDEN')
            if t.kind == 'audit' and p.role == 'teacher' and t.created_by != p.id and not self._same_course(s, p, t):
                raise AppError('E_FORBIDDEN')
            if t.kind == 'lecture_import' and s.scalar(select(Lecture.course_id).join(LectureVersion, LectureVersion.lecture_id == Lecture.id)
                                                       .where(LectureVersion.task_id == t.id)) not in p.course_ids:
                raise AppError('E_FORBIDDEN')                 # 讲义导入限本课程教师（变更 C-017）
            if t.kind == 'claim_review' and s.scalar(select(Lecture.course_id).join(LectureVersion, LectureVersion.lecture_id == Lecture.id)
                                                     .where(LectureVersion.review_task_id == t.id)) not in p.course_ids:
                raise AppError('E_FORBIDDEN')                 # 一键处理待确认同样限本课程教师（N8-07）
            if t.kind == 'claim_accept' and s.scalar(select(Lecture.course_id).join(LectureVersion, LectureVersion.lecture_id == Lecture.id)
                                                     .where(LectureVersion.accept_task_id == t.id)) not in p.course_ids:
                raise AppError('E_FORBIDDEN')                 # 处理意见生效（U10-01）
            return TaskOut.model_validate(t, from_attributes=True)

    def _same_course(self, s, p, t):
        """复盘任务所属会话的课程是否在教师的课程内。"""
        cid = s.scalar(select(Session.course_id).join(Turn, Turn.session_id == Session.id).join(Audit, Audit.turn_id == Turn.id)
                       .where(Audit.task_id == t.id))
        return cid in p.course_ids

    def control(self, p, task_id, action) -> TaskOut:
        self.get(p, task_id)
        getattr(self.runner, action)(task_id)
        return self.get(p, task_id)
