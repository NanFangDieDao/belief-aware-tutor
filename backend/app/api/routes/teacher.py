"""教师端接口（DOC-05 3.3，变更 C-017 增量 4）：学情、对话记录与处理过程、学生、分析原因。教师可用，限本人所在课程。"""
from fastapi import APIRouter, Depends, Query, Request

from app.api.deps import container, require_role
from app.core.sse import resume_after, sse_response, with_pings

from app.schemas.teacher import AuditIn, SetupView
from app.services.auth import Principal

router = APIRouter()
staff = require_role('T')
DATE = r'^\d{4}-\d{2}-\d{2}$'
FROM = Query(None, alias='from', pattern=DATE, description='北京时间的日期，如 2026-12-10')
TO = Query(None, pattern=DATE)
PAGE, SIZE = Query(1, ge=1), Query(20, ge=1, le=100)


# ---------------------------------------------------------------- 首次使用（R16-07）
@router.get('/setup', response_model=SetupView)
def setup(p: Principal = Depends(staff), c=Depends(container)):
    """首次使用引导用的计数：每一步做到了没有（R16-07）。"""
    return c.admin.setup(p)


# ---------------------------------------------------------------- 学情（FR-DSH-01~04）
@router.get('/courses/{cid}/insights/overview')
def overview(cid: int, frm: str | None = FROM, to: str | None = TO, group: int | None = None, p: Principal = Depends(staff),
             c=Depends(container)):
    return c.insights.overview(p, cid, frm, to, group)


@router.get('/courses/{cid}/insights/misconceptions')
def misconceptions(cid: int, group: int | None = None, p: Principal = Depends(staff), c=Depends(container)):
    return c.insights.misconceptions(p, cid, group)


@router.get('/courses/{cid}/insights/weak-sections')
def weak_sections(cid: int, group: int | None = None, lecture: int | None = None, p: Principal = Depends(staff),
                  c=Depends(container)):
    return c.insights.weak_sections(p, cid, group, lecture)


@router.get('/courses/{cid}/insights/uncovered')
def uncovered(cid: int, frm: str | None = FROM, to: str | None = TO, page: int = PAGE, size: int = SIZE, group: int | None = None,
              p: Principal = Depends(staff), c=Depends(container)):
    return c.insights.uncovered(p, cid, frm, to, page, size, group)


# ---------------------------------------------------------------- 对话记录（FR-DSH-05）
@router.get('/courses/{cid}/conversations')
def conversations(cid: int, student: int | None = None, section: int | None = None, rewritten: bool | None = None,
                  frm: str | None = FROM, to: str | None = TO, page: int = PAGE, size: int = SIZE,
                  group: int | None = None, lecture: int | None = None, p: Principal = Depends(staff), c=Depends(container)):
    return c.insights.conversations(p, cid, student, section, rewritten, frm, to, page, size, group, lecture)


@router.get('/conversations/{conv_id}/record')
def record(conv_id: int, p: Principal = Depends(staff), c=Depends(container)):
    return c.insights.record(p, conv_id)


@router.get('/turns/{tid}/process')
def process(tid: int, p: Principal = Depends(staff), c=Depends(container)):
    return c.insights.process(p, tid)


# ---------------------------------------------------------------- 学生（FR-DSH-06）
@router.get('/courses/{cid}/students')
def students(cid: int, frm: str | None = FROM, to: str | None = TO, group: int | None = None, disabled: bool = False,
             p: Principal = Depends(staff), c=Depends(container)):
    """课程的学生名单（U11-03）：开放给他、或在本课学过的；in_scope 为假表示已不在开放范围内。disabled=1 时含已停用的。"""
    return c.insights.students(p, cid, frm, to, group, disabled)


@router.get('/courses/{cid}/students/{uid}')
def student(cid: int, uid: int, p: Principal = Depends(staff), c=Depends(container)):
    return c.insights.student(p, cid, uid)


# ---------------------------------------------------------------- 分析原因（FR-AUD-01~05）
@router.post('/turns/{tid}/audits', status_code=202)
def start_audit(tid: int, body: AuditIn, p: Principal = Depends(staff), c=Depends(container)):
    return c.audits.start(p, tid, body.node_id, body.version_idx)


@router.get('/audits/{aid}')
def get_audit(aid: int, p: Principal = Depends(staff), c=Depends(container)):
    return c.audits.view(p, aid)


@router.get('/audits/{aid}/stream')
async def audit_stream(aid: int, request: Request, p: Principal = Depends(staff), c=Depends(container)):
    after = resume_after(request)
    c.audits.check_access(p, aid)
    return sse_response(with_pings(c.audits.stream(p, aid, after)))
