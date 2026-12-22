"""通用接口（DOC-05 3.1）与课程、协作教师、邀请码（3.5）。"""
from fastapi import APIRouter, Depends, Request, Response

from app.api.deps import client_ip, container, current_user, optional_user, require_course_teacher, require_role
from app.core.errors import AppError
from app.schemas.common import (
    BatchRow,
    CourseCard,
    CourseCreated,
    CourseIn,
    CourseOut,
    CourseRename,
    HealthOut,
    InviteBatch,
    InviteCreated,
    InviteIn,
    LoginIn,
    MeOut,
    RevokeOut,
    TeacherAccount,
    TeacherAdd,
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


@router.get('/session', response_model=MeOut | None)
def session(request: Request, c=Depends(container)):
    """打开页面时用：没登录返回 null（200），不让浏览器控制台出现 401（第 16 轮 R16-16）。"""
    p = optional_user(request)
    return _me(c, p) if p else None


@router.get('/health', response_model=HealthOut, response_model_exclude_none=True)
def health(request: Request, c=Depends(container)):
    r = c.health.check()
    p = optional_user(request)
    return HealthOut(status=r['status'], detail=r['detail'] if p and p.role == 'teacher' else None)


# ---------------------------------------------------------------- 课程、协作教师与邀请码（DOC-05 3.5，FR-AUTH-04、FR-ADM-05）
@router.get('/courses', response_model=list[CourseCard])
def my_courses(archived: bool = False, p: Principal = Depends(require_role('T')), c=Depends(container)):
    """课程页的卡片（U11-03）：我任教的课程；archived=1 时连同已归档的。"""
    return c.auth.teacher_courses(p, archived)


@router.post('/courses', response_model=CourseCreated, status_code=201)
def create_course(body: CourseIn, p: Principal = Depends(require_role('T')), c=Depends(container)):
    src = body.copy_config_from if body.copy_config_from in p.course_ids else None
    out = c.auth.create_course(p, body.name, list(c.kb.unit_ids))
    if body.with_sample and c.settings.sample_lectures:  # 示例讲义按需启用（FR-LEC-08，U4-02）；正式版不提供（R16-15）
        c.lectures.import_sample(out['id'])
    configured = False
    if src is not None:                                  # 沿用当前课程的设置作为 v1，建完即可用（U4-01）
        cur = c.admin.get_config(p, src)
        if cur is not None:
            try:
                c.admin.put_config(p, out['id'], {'tutor_model_id': cur['tutor_model_id'], 'reviewer_model_id': cur['reviewer_model_id'],
                                                  'embedding_model_id': cur.get('embedding_model_id'), 'guard_level': cur['guard_level'],
                                                  'tutor_params': cur.get('tutor_params') or {}, 'note': '沿用新建时所在课程的设置'})
                configured = True
            except AppError:
                configured = False                       # 模型已停用或连接失败：新课程留待教师手动设置
    if not configured:                                   # 已有能用的对话模型：导师与审稿都用它、检查强度自动，建完即可导入讲义（R16-17）
        mid = c.admin.default_model()
        if mid is not None:
            try:
                c.admin.put_config(p, out['id'], {'tutor_model_id': mid, 'reviewer_model_id': mid, 'embedding_model_id': None,
                                                  'guard_level': 'auto', 'tutor_params': {}, 'note': '新建课程时的默认设置'})
                configured = True
            except AppError:
                configured = False
    return {**out, 'configured': configured, 'with_sample': body.with_sample and c.settings.sample_lectures}


@router.patch('/courses/{cid}', response_model=CourseOut)
def rename_course(cid: int, body: CourseRename, p: Principal = Depends(require_course_teacher), c=Depends(container)):
    if body.auto_name and body.name is None:
        c.lectures.auto_name(p, cid)                  # 按讲义起名（U10-06）
    out = c.auth.rename_course(p, cid, body.name, body.domain, body.has_code, body.archived)
    return {**out, 'configured': any(x['configured'] for x in c.auth.courses(p) if x['id'] == cid)}


@router.get('/courses/{cid}/teachers', response_model=list[TeacherRow])
def teachers(cid: int, p: Principal = Depends(require_course_teacher), c=Depends(container)):
    return c.auth.teachers(p, cid)


@router.post('/courses/{cid}/teachers', response_model=list[TeacherRow])
def add_teacher(cid: int, body: TeacherAdd, p: Principal = Depends(require_course_teacher), c=Depends(container)):
    return c.auth.add_teacher(p, cid, body.user_id)


@router.delete('/courses/{cid}/teachers/{uid}', response_model=list[TeacherRow])
def remove_teacher(cid: int, uid: int, p: Principal = Depends(require_course_teacher), c=Depends(container)):
    return c.auth.remove_teacher(p, cid, uid)


@router.get('/teachers', response_model=list[TeacherAccount])
def all_teachers(p: Principal = Depends(require_role('T')), c=Depends(container)):
    return c.auth.all_teachers(p)


# 账号批次（U11-03）：不再按课程；学生选班级，教师在课程详情里加为协作教师
@router.post('/invite-batches', response_model=InviteCreated)
def create_batch(body: InviteIn, p: Principal = Depends(require_role('T')), c=Depends(container)):
    items = c.auth.create_invites(p, None, body.role, body.count, body.batch, body.expires_at, body.group_id, body.group)
    return InviteCreated(batch=body.batch, items=items)


@router.get('/invite-batches', response_model=list[BatchRow])
def all_batches(p: Principal = Depends(require_role('T')), c=Depends(container)):
    return c.auth.batches(p)


@router.get('/invite-batches/{batch}', response_model=InviteBatch)
def get_batch(batch: str, p: Principal = Depends(require_role('T')), c=Depends(container)):
    return InviteBatch(batch=batch, items=c.auth.list_batch(p, None, batch))


@router.post('/invite-batches/{batch}/revoke', response_model=RevokeOut)
def revoke_batch(batch: str, p: Principal = Depends(require_role('T')), c=Depends(container)):
    return RevokeOut(batch=batch, revoked=c.auth.revoke_batch(p, None, batch))


# 以下四个是第 11 轮之前按课程的旧接口，保留一版兼容
@router.post('/courses/{cid}/invites', response_model=InviteCreated)
def create_invites(cid: int, body: InviteIn, p: Principal = Depends(require_course_teacher), c=Depends(container)):
    items = c.auth.create_invites(p, cid, body.role, body.count, body.batch, body.expires_at, body.group_id, body.group)
    return InviteCreated(batch=body.batch, items=items)


@router.get('/courses/{cid}/invite-batches', response_model=list[BatchRow])
def invite_batches(cid: int, p: Principal = Depends(require_course_teacher), c=Depends(container)):
    return c.auth.batches(p, cid)


@router.get('/courses/{cid}/invites', response_model=InviteBatch)
def list_invites(cid: int, batch: str, p: Principal = Depends(require_course_teacher), c=Depends(container)):
    return InviteBatch(batch=batch, items=c.auth.list_batch(p, cid, batch))


@router.post('/courses/{cid}/invites/{batch}/revoke', response_model=RevokeOut)
def revoke(cid: int, batch: str, p: Principal = Depends(require_course_teacher), c=Depends(container)):
    return RevokeOut(batch=batch, revoked=c.auth.revoke_batch(p, cid, batch))
