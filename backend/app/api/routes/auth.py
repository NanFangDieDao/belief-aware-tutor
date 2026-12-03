"""通用接口（DOC-05 3.1）与邀请码（3.4）。"""
from fastapi import APIRouter, Depends, Request, Response

from app.api.deps import container, current_user, optional_user, require_role
from app.schemas.common import HealthOut, InviteBatch, InviteCreated, InviteIn, LoginIn, MeOut, RevokeOut
from app.services.auth import Principal

router = APIRouter()


def _me(c, p: Principal) -> MeOut:
    return MeOut(user={'id': p.id, 'login_name': p.login_name, 'display_name': p.display_name, 'role': p.role},
                 courses=c.auth.courses(p))


@router.post('/auth/login', response_model=MeOut)
def login(body: LoginIn, response: Response, c=Depends(container)):
    token, p = c.auth.login(body.login_name, body.invite_code)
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
    return HealthOut(status=r['status'], detail=r['detail'] if p and p.role == 'admin' else None)


@router.post('/invites', response_model=InviteCreated)
def create_invites(body: InviteIn, p: Principal = Depends(require_role('A')), c=Depends(container)):
    items = c.auth.create_invites(p, body.role, body.course_id, body.count, body.batch, body.expires_at)
    return InviteCreated(batch=body.batch, items=items)


@router.get('/invites', response_model=InviteBatch)
def list_invites(batch: str, p: Principal = Depends(require_role('A')), c=Depends(container)):
    return InviteBatch(batch=batch, items=c.auth.list_batch(p, batch))


@router.post('/invites/{batch}/revoke', response_model=RevokeOut)
def revoke(batch: str, p: Principal = Depends(require_role('A')), c=Depends(container)):
    return RevokeOut(batch=batch, revoked=c.auth.revoke_batch(p, batch))
