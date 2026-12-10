"""课程领域（第 8 轮 N8-01，DOC-04 3.10）：从课程记录得到 Domain，导入第一份讲义时推断。

- domain_of(course)：课程领域名为空时（还没推断），有代码的课程按 Python，没有代码的按课程名称。
- infer_from_lecture：课程领域名为空、教师也没改过（domain_auto=1）时，由第一份讲义推断领域名与有没有代码，
  一次审稿调用；之后的讲义不再改动。
"""
import logging

import algorithms
from algorithms.agent import domain as D
from app.core.llm_gateway import ModelError, call_context
from app.db.models import Course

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
