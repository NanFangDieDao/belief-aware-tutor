"""教师端讲义与课程知识接口（DOC-05 3.4、4.15–4.17，FR-LEC-01~09、FR-KB-04，变更 C-017）。"""
from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import FileResponse

from app.api.deps import container, require_course_teacher, require_role
from app.core.errors import AppError
from app.core.sse import resume_after, sse_response, with_pings
from app.schemas.lecture import (
    ChunkOut,
    ClaimPatch,
    ExcerptPatch,
    InjectionOk,
    KbVersionRow,
    LayoutIn,
    LectureDetail,
    LectureOrderIn,
    LectureOut,
    LecturePatch,
    MisconceptionPatch,
    RetryOut,
    ReviewAccept,
    ReviewDecide,
    ReviewOut,
    SearchHit,
    SectionOut,
    TopicOut,
    TopicRow,
    UploadOut,
    VersionOut,
)
from app.services.auth import Principal
from app.services.lecture import MAX_BYTES

router = APIRouter()
teacher = require_role('T')


async def _read(file: UploadFile) -> bytes:
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise AppError('E_FILE_TOO_LARGE')
    return data


@router.get('/courses/{cid}/lectures', response_model=list[LectureOut])
def list_lectures(cid: int, p: Principal = Depends(require_course_teacher), c=Depends(container)):
    return c.lectures.list(p, cid)


@router.put('/courses/{cid}/lectures/order', response_model=list[LectureOut])
def order_lectures(cid: int, body: LectureOrderIn, p: Principal = Depends(require_course_teacher), c=Depends(container)):
    return c.lectures.reorder(p, cid, body.ids)


@router.post('/courses/{cid}/lectures', response_model=UploadOut, status_code=202)
async def upload(cid: int, file: UploadFile = File(...), title: str | None = Form(None, max_length=80),
                 note: str | None = Form(None, max_length=200), force: bool = Form(False),
                 p: Principal = Depends(require_course_teacher), c=Depends(container)):
    data = await _read(file)
    return c.lectures.upload(p, cid, file.filename or 'lecture', data, title, note, force=force)


@router.post('/courses/{cid}/lectures/sample', response_model=list[LectureOut])
def enable_sample(cid: int, p: Principal = Depends(require_course_teacher), c=Depends(container)):
    if not c.settings.sample_lectures:                   # 正式版不提供示例讲义（R16-15）
        raise AppError('E_NOT_FOUND')
    return c.lectures.enable_sample(p, cid)


@router.post('/lectures/{lid}/versions', response_model=UploadOut, status_code=202)
async def upload_version(lid: int, file: UploadFile = File(...), note: str | None = Form(None, max_length=200),
                         p: Principal = Depends(teacher), c=Depends(container)):
    data = await _read(file)
    return c.lectures.upload_version(p, lid, file.filename or 'lecture', data, note)


@router.get('/lectures/{lid}', response_model=LectureDetail)
def lecture(lid: int, p: Principal = Depends(teacher), c=Depends(container)):
    return c.lectures.detail(p, lid)


@router.patch('/lectures/{lid}', response_model=LectureOut)
def patch_lecture(lid: int, body: LecturePatch, p: Principal = Depends(teacher), c=Depends(container)):
    return c.lectures.patch_lecture(p, lid, body.model_dump(exclude_unset=True))


@router.delete('/lectures/{lid}', status_code=204)
def delete_lecture(lid: int, p: Principal = Depends(teacher), c=Depends(container)):
    c.lectures.delete_lecture(p, lid)


@router.get('/lecture-versions/{vid}', response_model=VersionOut)
def version(vid: int, p: Principal = Depends(teacher), c=Depends(container)):
    return c.lectures.version(p, vid)


@router.get('/lecture-versions/{vid}/stream')
async def version_stream(vid: int, request: Request, p: Principal = Depends(teacher), c=Depends(container)):
    after = resume_after(request)
    c.lectures.version(p, vid)                             # 不存在时在建立流之前返回 E_NOT_FOUND
    return sse_response(with_pings(c.lectures.stream(p, vid, after)))


@router.post('/lecture-versions/{vid}/sections/{n}/retry', response_model=RetryOut, status_code=202)
def retry_section(vid: int, n: int, p: Principal = Depends(teacher), c=Depends(container)):
    return c.lectures.retry_section(p, vid, n)


@router.post('/lecture-versions/{vid}/sections/{n}/injection-ok', response_model=RetryOut, status_code=202)
def injection_ok(vid: int, n: int, body: InjectionOk, p: Principal = Depends(teacher), c=Depends(container)):
    """把一句误判的“像是写给 AI 的话”标为正常内容，并重新整理这一节（R5-12）。"""
    return c.lectures.injection_ok(p, vid, n, body.sentence)


@router.post('/lecture-versions/{vid}/layout', response_model=UploadOut, status_code=202)
def relayout(vid: int, body: LayoutIn, p: Principal = Depends(teacher), c=Depends(container)):
    """调整切分（N8-04）：改标题、略过、恢复、合并、拆开；生成新版本，只重新整理受影响的章节。"""
    return c.lectures.relayout(p, vid, [o.model_dump() for o in body.ops])


@router.post('/lectures/{lid}/resplit', response_model=UploadOut, status_code=202)
def resplit(lid: int, p: Principal = Depends(teacher), c=Depends(container)):
    """按现在的规则重新切分当前版本（N8-04）。"""
    return c.lectures.resplit(p, lid)


@router.get('/lecture-versions/{vid}/review', response_model=ReviewOut)
def get_review(vid: int, p: Principal = Depends(teacher), c=Depends(container)):
    return c.reviews.get(p, vid)


@router.post('/lecture-versions/{vid}/review', response_model=ReviewOut, status_code=202)
def start_review(vid: int, p: Principal = Depends(teacher), c=Depends(container)):
    """一键处理待确认（N8-07）：后台请审稿模型逐条给出处理意见并验证；教师接受之前不改动说法。"""
    return c.reviews.start(p, vid)


@router.post('/lecture-versions/{vid}/review/accept', response_model=ReviewOut, status_code=202)
def accept_review(vid: int, body: ReviewAccept, p: Principal = Depends(teacher), c=Depends(container)):
    """接受处理意见（U10-01）：后台分批生效，进度见 GET …/review 的 accept。"""
    return c.reviews.accept(p, vid, body.exclude)


@router.post('/lecture-versions/{vid}/review/restore', response_model=ReviewOut)
def restore_review(vid: int, p: Principal = Depends(teacher), c=Depends(container)):
    """把没能确认、先停用的一组全部恢复（U10-01）。"""
    return c.reviews.restore(p, vid)


@router.post('/lecture-versions/{vid}/review/retry', response_model=ReviewOut, status_code=202)
def retry_review(vid: int, p: Principal = Depends(teacher), c=Depends(container)):
    """“这次没处理成”的条目再处理一次（R11-02）。"""
    return c.reviews.retry(p, vid)


@router.post('/claim-proposals/{pid}/decide', response_model=ReviewOut)
def decide_proposal(pid: int, body: ReviewDecide, p: Principal = Depends(teacher), c=Depends(container)):
    """“讲义这里可能写错了”的一条：按讲义、按建议改或停用（R11-03）。"""
    return c.reviews.decide(p, pid, body.choice)


@router.post('/claim-proposals/{pid}/revert', response_model=ReviewOut)
def revert_proposal(pid: int, p: Principal = Depends(teacher), c=Depends(container)):
    return c.reviews.revert(p, pid)


@router.get('/lecture-versions/{vid}/file')
def version_file(vid: int, p: Principal = Depends(teacher), c=Depends(container)):
    path, name = c.lectures.file(p, vid)
    return FileResponse(path, filename=name)


@router.get('/sections/{sid}', response_model=SectionOut)
def section(sid: int, p: Principal = Depends(teacher), c=Depends(container)):
    return c.lectures.section(p, sid)


@router.get('/chunks/{chunk_id}', response_model=ChunkOut)
def chunk(chunk_id: int, p: Principal = Depends(require_role('S', 'T')), c=Depends(container)):
    """教师看本课程的任意片段；学生只看自己的对话中检索到或引用的片段（DOC-05 3.2、第 5 节）。"""
    return c.lectures.chunk(p, chunk_id) if p.role == 'teacher' else c.tutor.chunk(p, chunk_id)


@router.get('/courses/{cid}/topics', response_model=list[TopicRow])
def topics(cid: int, lecture: int | None = None, status: str | None = Query(None, pattern='^pending$'),
           p: Principal = Depends(require_course_teacher), c=Depends(container)):
    return c.lectures.topics(p, cid, lecture, status)


@router.get('/topics/{tid}', response_model=TopicOut)
def topic(tid: int, p: Principal = Depends(teacher), c=Depends(container)):
    return c.lectures.topic_view(p, tid)


@router.patch('/claims/{iid}', response_model=TopicOut)
def patch_claim(iid: int, body: ClaimPatch, p: Principal = Depends(teacher), c=Depends(container)):
    return c.lectures.patch_claim(p, iid, body.model_dump(exclude_unset=True))


@router.patch('/misconceptions/{iid}', response_model=TopicOut)
def patch_misconception(iid: int, body: MisconceptionPatch, p: Principal = Depends(teacher), c=Depends(container)):
    return c.lectures.patch_misconception(p, iid, body.model_dump(exclude_unset=True))


@router.patch('/excerpts/{iid}', response_model=TopicOut)
def patch_excerpt(iid: int, body: ExcerptPatch, p: Principal = Depends(teacher), c=Depends(container)):
    return c.lectures.patch_excerpt(p, iid, body.model_dump(exclude_unset=True))


@router.get('/courses/{cid}/kb-versions', response_model=list[KbVersionRow])
def kb_versions(cid: int, p: Principal = Depends(require_course_teacher), c=Depends(container)):
    return c.lectures.kb_versions(p, cid)


@router.get('/courses/{cid}/search', response_model=list[SearchHit])
def search(cid: int, q: str = Query(..., min_length=1, max_length=200), k: int = Query(5, ge=1, le=20),
           p: Principal = Depends(require_course_teacher), c=Depends(container)):
    """教师试检索：用当前课程知识版本检索讲义片段（FR-KB-02，供讲义页验证检索效果）。"""
    return c.lectures.search(p, cid, q, k)
