"""学生端接口（DOC-05 3.2）。"""
from fastapi import APIRouter, Depends, Header, Query, Request

from app.api.deps import container, current_user, require_role
from app.core.sse import sse_response, with_pings
from app.schemas.tutor import FeedbackIn, RunIn, RunOut, SessionIn, SessionPage, SessionView, TurnAccepted, TurnIn, TurnView, UnitOut
from app.services.auth import Principal

router = APIRouter()
student = require_role('S')


@router.get('/courses/{cid}/units', response_model=list[UnitOut])
def units(cid: int, p: Principal = Depends(current_user), c=Depends(container)):
    return c.tutor.course_units(p, cid)


@router.post('/sessions', response_model=SessionView, status_code=201)
def create_session(body: SessionIn, p: Principal = Depends(student), c=Depends(container)):
    return c.tutor.create_session(p, body.course_id, body.unit_id)


@router.get('/sessions', response_model=SessionPage)
def my_sessions(mine: int = 1, page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100),
                p: Principal = Depends(student), c=Depends(container)):
    return c.tutor.my_sessions(p, page, size)


@router.get('/sessions/{sid}', response_model=SessionView)
def get_session(sid: int, p: Principal = Depends(student), c=Depends(container)):
    return c.tutor.get_session(p, sid)


@router.post('/sessions/{sid}/run', response_model=RunOut)
def run_code(sid: int, body: RunIn, p: Principal = Depends(student), c=Depends(container)):
    return c.tutor.run_code(p, sid, body.code)


@router.post('/sessions/{sid}/turns', response_model=TurnAccepted, status_code=202)
def send(sid: int, body: TurnIn, p: Principal = Depends(student), c=Depends(container)):
    r = c.tutor.send_message(p, sid, body.text, body.code)
    return TurnAccepted(turn_id=r['turn_id'], seq=r['seq'], stream=r['stream'])


@router.get('/turns/{tid}/stream')
async def stream(tid: int, request: Request, last_event_id: str | None = Header(default=None),
                 p: Principal = Depends(student), c=Depends(container)):
    after = int(last_event_id) if last_event_id and last_event_id.isdigit() else 0
    c.tutor.check_turn_owner(p, tid)                     # 归属不符在建立流之前返回 E_FORBIDDEN
    return sse_response(with_pings(c.tutor.stream(p, tid, after)))


@router.get('/turns/{tid}', response_model=TurnView)
def get_turn(tid: int, p: Principal = Depends(student), c=Depends(container)):
    return c.tutor.get_turn(p, tid)


@router.post('/turns/{tid}/feedback', response_model=TurnView)
def feedback(tid: int, body: FeedbackIn, p: Principal = Depends(student), c=Depends(container)):
    return c.tutor.feedback(p, tid, body.value)
