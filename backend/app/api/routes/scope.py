"""班级与学习范围（DOC-05 3.4，第 8 轮 N8-05）：限本课程教师。"""
from fastapi import APIRouter, Depends

from app.api.deps import container, require_course_teacher, require_role
from app.schemas.scope import GroupIn, GroupPatch, GroupsOut, ScopeIn, ScopeOut
from app.services.auth import Principal

router = APIRouter()
teacher = require_role('T')


@router.get('/courses/{cid}/groups', response_model=GroupsOut)
def groups(cid: int, p: Principal = Depends(require_course_teacher), c=Depends(container)):
    return c.scope.groups(p, cid)


@router.post('/courses/{cid}/groups', response_model=GroupsOut, status_code=201)
def create_group(cid: int, body: GroupIn, p: Principal = Depends(require_course_teacher), c=Depends(container)):
    return c.scope.create_group(p, cid, body.name)


@router.patch('/groups/{gid}', response_model=GroupsOut)
def patch_group(gid: int, body: GroupPatch, p: Principal = Depends(teacher), c=Depends(container)):
    return c.scope.patch_group(p, gid, body.name, body.add, body.remove)


@router.delete('/groups/{gid}', response_model=GroupsOut)
def delete_group(gid: int, p: Principal = Depends(teacher), c=Depends(container)):
    return c.scope.delete_group(p, gid)


@router.get('/lectures/{lid}/scope', response_model=ScopeOut)
def get_scope(lid: int, p: Principal = Depends(teacher), c=Depends(container)):
    return c.scope.get_scope(p, lid)


@router.put('/lectures/{lid}/scope', response_model=ScopeOut)
def set_scope(lid: int, body: ScopeIn, p: Principal = Depends(teacher), c=Depends(container)):
    """讲义开放给谁：全体（all 为真），或某几个班级与个别学生；都不选表示不开放。改了立即生效。"""
    return c.scope.set_scope(p, lid, body.all, body.groups, body.users)
