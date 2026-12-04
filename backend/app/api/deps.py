"""接口层依赖（DOC-04 5.1）：当前用户、角色校验、跨站请求防护。接口层只调用服务层，不直接访问数据库与算法包。"""
from fastapi import Depends, Request

from app.core.errors import AppError
from app.services.auth import Principal

ROLE_CODES = {'S': 'student', 'T': 'teacher'}


def container(request: Request):
    return request.app.state.container


def current_user(request: Request) -> Principal:
    c = request.app.state.container
    p = c.auth.resolve(request.cookies.get(c.settings.cookie_name))
    request.state.principal = p
    return p


def optional_user(request: Request) -> Principal | None:
    try:
        return current_user(request)
    except AppError:
        return None


def require_role(*roles: str):
    """roles 用 DOC-05 的简写：S、T。"""
    allowed = {ROLE_CODES[r] for r in roles}

    def dep(p: Principal = Depends(current_user)) -> Principal:
        if p.role not in allowed:
            raise AppError('E_FORBIDDEN')
        return p
    return dep


def require_course_member(cid: int, p: Principal = Depends(current_user)) -> Principal:
    if cid not in p.course_ids:
        raise AppError('E_FORBIDDEN')
    return p


def require_course_teacher(cid: int, p: Principal = Depends(current_user)) -> Principal:
    """路径中课程 cid 的教师（DOC-04 5.1：按 course_member 校验）。"""
    if p.role != 'teacher' or cid not in p.course_ids:
        raise AppError('E_FORBIDDEN')
    return p
