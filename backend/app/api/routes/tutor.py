"""学生端接口（DOC-05 3.2、4.13、4.14，变更 C-017）。"""
from fastapi import APIRouter, Depends, Query, Request

from app.api.deps import container, require_role
from app.core.sse import resume_after, sse_response, with_pings
from app.schemas.tutor import (
    ConversationIn,
    ConversationPage,
    ConversationPatch,
    ConversationView,
    ExerciseRequest,
    ExerciseView,
    FeedbackIn,
    ProgressOut,
    RunIn,
    RunOut,
    SubmissionAccepted,
    SubmissionIn,
    Suggestion,
    TurnAccepted,
    TurnIn,
    TurnView,
)
from app.services.auth import Principal

router = APIRouter()
student = require_role('S')


@router.get('/conversations', response_model=ConversationPage)
def my_conversations(mine: int = 1, course: int | None = None, archived: bool = False, page: int = Query(1, ge=1),
                     size: int = Query(20, ge=1, le=100), p: Principal = Depends(student), c=Depends(container)):
    return c.tutor.my_conversations(p, page, size, course, archived)


@router.post('/conversations', response_model=ConversationView, status_code=201)
def create_conversation(body: ConversationIn, p: Principal = Depends(student), c=Depends(container)):
    return c.tutor.create_conversation(p, body.course_id, body.scope)


@router.get('/conversations/{cid}', response_model=ConversationView)
def get_conversation(cid: int, p: Principal = Depends(student), c=Depends(container)):
    return c.tutor.get_conversation(p, cid)


@router.patch('/conversations/{cid}', response_model=ConversationView)
def patch_conversation(cid: int, body: ConversationPatch, p: Principal = Depends(student), c=Depends(container)):
    return c.tutor.patch_conversation(p, cid, body.title, body.archived)


@router.delete('/conversations/{cid}', status_code=204)
def delete_conversation(cid: int, p: Principal = Depends(student), c=Depends(container)):
    """删除对话（N8-03）：这段对话的数据一并删除，教师端随之不再显示。"""
    c.tutor.delete_conversation(p, cid)


@router.get('/conversations/{cid}/suggestions', response_model=list[Suggestion])
def suggestions(cid: int, p: Principal = Depends(student), c=Depends(container)):
    return c.tutor.suggestions(p, cid)


@router.post('/conversations/{cid}/run', response_model=RunOut)
def run_code(cid: int, body: RunIn, p: Principal = Depends(student), c=Depends(container)):
    return c.tutor.run_code(p, cid, body.code)


@router.post('/conversations/{cid}/turns', response_model=TurnAccepted, status_code=202)
def send(cid: int, body: TurnIn, p: Principal = Depends(student), c=Depends(container)):
    r = c.tutor.send_message(p, cid, body.text, body.code)
    return TurnAccepted(turn_id=r['turn_id'], seq=r['seq'], stream=r['stream'])


@router.post('/conversations/{cid}/exercises', response_model=TurnAccepted, status_code=202)
def request_exercise(cid: int, body: ExerciseRequest, p: Principal = Depends(student), c=Depends(container)):
    r = c.tutor.request_exercise(p, cid, body.section_id, body.difficulty)
    return TurnAccepted(turn_id=r['turn_id'], seq=r['seq'], stream=r['stream'])


@router.get('/exercises/{eid}', response_model=ExerciseView)
def exercise(eid: int, p: Principal = Depends(student), c=Depends(container)):
    return c.tutor.get_exercise(p, eid)


@router.post('/exercises/{eid}/submissions', response_model=SubmissionAccepted, status_code=202)
def submit(eid: int, body: SubmissionIn, p: Principal = Depends(student), c=Depends(container)):
    return c.tutor.submit(p, eid, body.code, body.answer, body.blanks, body.reason)


@router.get('/progress', response_model=ProgressOut)
def progress(course: int, p: Principal = Depends(student), c=Depends(container)):
    return c.tutor.progress(p, course)


@router.get('/turns/{tid}/stream')
async def stream(tid: int, request: Request, p: Principal = Depends(student), c=Depends(container)):
    after = resume_after(request)
    c.tutor.check_turn_owner(p, tid)                     # 归属不符在建立流之前返回 E_FORBIDDEN
    return sse_response(with_pings(c.tutor.stream(p, tid, after)))


@router.get('/turns/{tid}', response_model=TurnView)
def get_turn(tid: int, p: Principal = Depends(student), c=Depends(container)):
    return c.tutor.get_turn(p, tid)


@router.post('/turns/{tid}/feedback', response_model=TurnView)
def feedback(tid: int, body: FeedbackIn, p: Principal = Depends(student), c=Depends(container)):
    return c.tutor.feedback(p, tid, body.value)
