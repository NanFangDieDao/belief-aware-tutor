"""课程领域（第 8 轮 N8-01，DOC-04 3.10）：从课程记录得到 Domain，导入第一份讲义时推断。

- domain_of(course)：课程领域名为空时（还没推断），有代码的课程按 Python，没有代码的按课程名称。
- infer_from_lecture：课程领域名为空、教师也没改过（domain_auto=1）时，由第一份讲义推断领域名与有没有代码，
  一次审稿调用；之后的讲义不再改动。
- name_from_lectures（第 10 轮 U10-06）：课程名还是占位名（name_auto=1）时，讲义导入完成后按讲义起名（之后 name_auto=2，
  不再自动改）；教师在课程设置里点“按讲义起名”时随时重起。教师自己改过名（name_auto=0）不再自动改。
"""
import logging

from sqlalchemy import select

import algorithms
from algorithms.agent import domain as D
from app.core.llm_gateway import ModelError, call_context
from app.db.models import Course, Lecture, LectureVersion, Section

log = logging.getLogger('app.domain')


def domain_of(course: Course | None) -> D.Domain:
    if course is None:
        return D.DEFAULT
    name = course.domain or (None if course.has_code else course.name)
    return D.of(name, course.has_code)


def needs_inference(course: Course | None) -> bool:
    return course is not None and not course.domain and bool(course.domain_auto)


def infer_from_lecture(db, cid: int, cfg: dict | None, title: str, text: str, task_id=None) -> D.Domain | None:
    """推断并写入课程领域；已有领域名或教师改过时不动。返回写入后的领域（没有写入时为 None）。"""
    with db.tx() as s:
        if not needs_inference(s.get(Course, cid)):
            return None
    name, has_code = None, D.code_lines(text) >= 3
    if cfg is not None:
        try:
            with call_context('lecture', 2, task_id=task_id, step='domain'):
                name, has_code = D.infer(algorithms.llm_shim.chat, cfg, title, text)
        except ModelError:
            log.warning('推断课程领域时模型不可用')
    with db.tx() as s:
        c = s.get(Course, cid)
        if not needs_inference(c):
            return None
        c.has_code = 1 if has_code else 0
        if name:
            c.domain = name
        return domain_of(c)


NAME_PLACEHOLDER, NAME_FROM_LECTURES = 1, 2


def name_from_lectures(db, cid: int, cfg: dict | None, task_id=None, force: bool = False) -> str | None:
    """按课程已导入的讲义起课程名。返回新名字；不需要改或没有讲义时为 None。"""
    with db.tx() as s:
        c = s.get(Course, cid)
        if c is None or not (force or c.name_auto == NAME_PLACEHOLDER):
            return None
        lecs = s.scalars(select(Lecture).where(Lecture.course_id == cid, Lecture.is_sample == 0, Lecture.status == 'active',
                                               Lecture.current_version_id.is_not(None)).order_by(Lecture.id)).all()
        if not lecs:
            return None
        titles = [x.title for x in lecs]
        secs = s.scalars(select(Section.text).join(LectureVersion, LectureVersion.id == Section.version_id)
                         .where(LectureVersion.id == lecs[0].current_version_id, Section.kind == 'body')
                         .order_by(Section.n).limit(4)).all()
        text = '\n\n'.join(x or '' for x in secs)
    with call_context('lecture', 2, task_id=task_id, step='course_name'):
        name = D.course_name(algorithms.llm_shim.chat if cfg is not None else None, cfg or {}, titles, text)
    with db.tx() as s:
        c = s.get(Course, cid)
        if c is None or not name or not (force or c.name_auto == NAME_PLACEHOLDER):
            return None
        c.name, c.name_auto = name, NAME_FROM_LECTURES
        return name
