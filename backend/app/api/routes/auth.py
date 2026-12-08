"""通用接口（DOC-05 3.1）与课程、协作教师、邀请码（3.5）。"""
from fastapi import APIRouter, Depends, Request, Response

from app.api.deps import client_ip, container, current_user, optional_user, require_course_teacher, require_role
from app.schemas.common import (
    CourseCreated,
    CourseIn,
    CourseOut,
    HealthOut,
    InviteBatch,
    InviteCreated,
    InviteIn,
    LoginIn,
    MeOut,
    RevokeOut,
    TeacherRow,
)
from app.services.auth import Principal

router = APIRouter()


def _me(c, p: Principal) -> MeOut:
    return MeOut(user={'id': p.id, 'login_name': p.login_name, 'display_name': p.display_name, 'role': p.role,
                       'is_admin': p.is_admin},
                 courses=c.auth.courses(p))


@router.post('/auth/login', response_model=MeOut)
def login(body: LoginIn, request: Request, response: Response, c=Depends(container)):
    token, p = c.auth.login(body.login_name, body.invite_code, client_ip(request))
    s = c.settings
    response.set_cookie(s.cookie_name, token, max_age=int(s.session_hours * 3600), httponly=True, samesite='lax',
                        secure=s.cookie_secure, path='/')
    return _me(c, p)


@router.post('/auth/logout', status_code=204)
def logout(response: Response, p: Principal = Depends(current_user), c=Depends(container)):
    c.auth.logout(p)
    response.delete_cookie(c.settings.cookie_name, path='/')


@router.get('/me', response_model=MeOut)
def me(p: Principal = Depends(current_user), c=Depends(container)):
    return _me(c, p)


@router.get('/health', response_model=HealthOut, response_model_exclude_none=True)
def health(request: Request, c=Depends(container)):
    r = c.health.check()
    p = optional_user(request)
    return HealthOut(status=r['status'], detail=r['detail'] if p and p.role == 'teacher' else None)


# ---------------------------------------------------------------- 课程、协作教师与邀请码（DOC-05 3.5，FR-AUTH-04、FR-ADM-05）
@router.get('/courses', response_model=list[CourseOut])
def my_courses(p: Principal = Depends(require_role('T')), c=Depends(container)):
    return c.auth.courses(p)


@router.post('/courses', response_model=CourseCreated, status_code=201)
def create_course(body: CourseIn, p: Principal = Depends(require_role('T')), c=Depends(container)):
    out = c.auth.create_course(p, body.name, list(c.kb.unit_ids))
    c.lectures.import_sample(out['id'])                  # 新课程默认带示例讲义（变更 C-017）
    return out


@router.get('/courses/{cid}/teachers', response_model=list[TeacherRow])
def teachers(cid: int, p: Principal = Depends(require_course_teacher), c=Depends(container)):
    return c.auth.teachers(p, cid)


@router.post('/courses/{cid}/invites', response_model=InviteCreated)
def create_invites(cid: int, body: InviteIn, p: Principal = Depends(require_course_teacher), c=Depends(container)):
    items = c.auth.create_invites(p, cid, body.role, body.count, body.batch, body.expires_at)
    return InviteCreated(batch=body.batch, items=items)


@router.get('/courses/{cid}/invites', response_model=InviteBatch)
def list_invites(cid: int, batch: str, p: Principal = Depends(require_course_teacher), c=Depends(container)):
    return InviteBatch(batch=batch, items=c.auth.list_batch(p, cid, batch))


@router.post('/courses/{cid}/invites/{batch}/revoke', response_model=RevokeOut)
def revoke(cid: int, batch: str, p: Principal = Depends(require_course_teacher), c=Depends(container)):
    return RevokeOut(batch=batch, revoked=c.auth.revoke_batch(p, cid, batch))
