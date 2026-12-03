"""教师端接口（DOC-05 3.3、4.6–4.8）：看板、干预记录、学生轨迹、会话回放、改口复盘、单元知识库。教师与管理员可用，限本人所在课程。"""
from fastapi import APIRouter, Depends, Header, Query

from app.api.deps import container, require_role
from app.core.sse import sse_response, with_pings
from app.schemas.teacher import AuditIn
from app.services.auth import Principal

router = APIRouter()
staff = require_role('T', 'A')
DATE = Query(None, pattern=r'^\d{4}-\d{2}-\d{2}$', description='北京时间的日期，如 2026-12-10')


@router.get('/courses/{cid}/overview')
def overview(cid: int, frm: str | None = Query(None, alias='from', pattern=r'^\d{4}-\d{2}-\d{2}$'), to: str | None = DATE,
             p: Principal = Depends(staff), c=Depends(container)):
    return c.dashboard.overview(p, cid, frm, to)


@router.get('/courses/{cid}/misconceptions')
def misconceptions(cid: int, p: Principal = Depends(staff), c=Depends(container)):
    return c.dashboard.misconceptions(p, cid)


@router.get('/courses/{cid}/utterance-mix')
def utterance_mix(cid: int, frm: str | None = Query(None, alias='from', pattern=r'^\d{4}-\d{2}-\d{2}$'), to: str | None = DATE,
                  p: Principal = Depends(staff), c=Depends(container)):
    return c.dashboard.utterance_mix(p, cid, frm, to)


@router.get('/courses/{cid}/events')
def events(cid: int, unit: str | None = Query(None, max_length=8), type: str | None = Query(None, max_length=20),
           frm: str | None = Query(None, alias='from', pattern=r'^\d{4}-\d{2}-\d{2}$'), to: str | None = DATE,
           page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100), p: Principal = Depends(staff), c=Depends(container)):
    return c.dashboard.events(p, cid, unit, type, frm, to, page, size)


@router.get('/courses/{cid}/students')
def students(cid: int, p: Principal = Depends(staff), c=Depends(container)):
    return c.dashboard.students(p, cid)


@router.get('/courses/{cid}/sessions')
def sessions(cid: int, student: int | None = None, unit: str | None = Query(None, max_length=8),
             page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100), p: Principal = Depends(staff), c=Depends(container)):
    return c.dashboard.sessions(p, cid, student, unit, page, size)


@router.get('/students/{uid}/trajectory')
def trajectory(uid: int, course: int, p: Principal = Depends(staff), c=Depends(container)):
    return c.dashboard.trajectory(p, uid, course)


@router.get('/sessions/{sid}/replay')
def replay(sid: int, p: Principal = Depends(staff), c=Depends(container)):
    return c.dashboard.replay(p, sid)


@router.post('/turns/{tid}/audits', status_code=202)
def start_audit(tid: int, body: AuditIn, p: Principal = Depends(require_role('T')), c=Depends(container)):
    return c.audits.start(p, tid, body.node_id, body.version_idx)


@router.get('/audits/{aid}')
def get_audit(aid: int, p: Principal = Depends(staff), c=Depends(container)):
    return c.audits.view(p, aid)


@router.get('/audits/{aid}/stream')
async def audit_stream(aid: int, last_event_id: str | None = Header(default=None), p: Principal = Depends(staff),
                       c=Depends(container)):
    after = int(last_event_id) if last_event_id and last_event_id.isdigit() else 0
    c.audits.check_access(p, aid)
    return sse_response(with_pings(c.audits.stream(p, aid, after)))


@router.get('/units/{unit_id}/knowledge')
def knowledge(unit_id: str, p: Principal = Depends(staff), c=Depends(container)):
    return c.dashboard.knowledge(p, unit_id)
