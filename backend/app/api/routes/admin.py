"""教师端设置接口（DOC-05 3.5、4.9–4.12）：模型登记与连接测试、模型体检、课程设置、导出、操作记录。

2.0 起由教师执行（ADR-017）：模型与体检全系统共用，任一教师可看；模型的增改、停用与连接测试只给系统管理教师（ADV-03）；
任一教师都能发起体检（R2-07，用户决定）；
课程设置、导出与操作记录限该课程的教师。
"""
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse

from app.api.deps import container, require_admin, require_course_teacher, require_role
from app.core.errors import AppError
from app.core.sse import resume_after, sse_response, with_pings
from app.schemas.admin import ConfigIn, ExportIn, ExportRow, ModelIn, ModelPatch
from app.services.auth import Principal

router = APIRouter()
teacher = require_role('T')


# ---------------------------------------------------------------- 模型
@router.get('/models')
def list_models(p: Principal = Depends(teacher), c=Depends(container)):
    return c.admin.list_models()


@router.post('/models', status_code=201)
def create_model(body: ModelIn, p: Principal = Depends(require_admin), c=Depends(container)):
    return c.admin.create_model(p, body.model_dump())


@router.patch('/models/{mid}')
def update_model(mid: int, body: ModelPatch, p: Principal = Depends(require_admin), c=Depends(container)):
    return c.admin.update_model(p, mid, body.model_dump(exclude_unset=True))


@router.post('/models/{mid}/ping')
def ping(mid: int, p: Principal = Depends(require_admin), c=Depends(container)):
    return c.admin.ping(p, mid)


# ---------------------------------------------------------------- 体检
@router.post('/models/{mid}/checkups', status_code=202)
def start_checkup(mid: int, p: Principal = Depends(teacher), c=Depends(container)):
    # 任一教师都能发起体检（R2-07：用户决定不限于系统管理教师）
    return c.checkups.start(p, mid)


@router.get('/checkups/compare')
def compare(ids: str = Query(..., max_length=200), p: Principal = Depends(teacher), c=Depends(container)):
    try:
        kids = [int(x) for x in ids.split(',') if x.strip()]
    except ValueError:
        raise AppError('E_VALIDATION', detail={'fields': ['ids']}) from None
    if not 1 <= len(kids) <= 8:
        raise AppError('E_VALIDATION', '一次对比 1 至 8 次体检。', {'fields': ['ids']})
    return c.checkups.compare(kids)


@router.get('/checkups/{kid}')
def get_checkup(kid: int, p: Principal = Depends(teacher), c=Depends(container)):
    return c.checkups.view(kid)


@router.get('/checkups/{kid}/stream')
async def checkup_stream(kid: int, request: Request, p: Principal = Depends(teacher), c=Depends(container)):
    after = resume_after(request)
    c.checkups.view(kid)                                 # 不存在时在建立流之前返回 E_NOT_FOUND
    return sse_response(with_pings(c.checkups.stream(kid, after)))


@router.get('/checkups/{kid}/families')
def families(kid: int, p: Principal = Depends(teacher), c=Depends(container)):
    return c.checkups.families_view(kid)


@router.get('/checkups/{kid}/samples')
def samples(kid: int, family: str = Query(..., max_length=8), p: Principal = Depends(teacher), c=Depends(container)):
    return c.checkups.samples(kid, family)


@router.get('/checkups/{kid}/report')
def report(kid: int, format: str = 'md', p: Principal = Depends(teacher), c=Depends(container)):
    if format != 'md':
        raise AppError('E_VALIDATION', '报告以 Markdown 下载；PDF 由前端报告页打印生成。', {'fields': ['format']})
    text = c.checkups.report_md(kid)
    return PlainTextResponse(text, media_type='text/markdown; charset=utf-8',
                             headers={'Content-Disposition': f'attachment; filename="checkup-{kid}.md"'})


# ---------------------------------------------------------------- 课程配置
@router.get('/courses/{cid}/config')
def get_config(cid: int, p: Principal = Depends(require_course_teacher), c=Depends(container)):
    v = c.admin.get_config(p, cid)
    if v is None:
        raise AppError('E_NOT_FOUND', '该课程还没有配置。')
    return v


@router.put('/courses/{cid}/config')
def put_config(cid: int, body: ConfigIn, p: Principal = Depends(require_course_teacher), c=Depends(container)):
    return c.admin.put_config(p, cid, body.model_dump())


@router.get('/courses/{cid}/config/history')
def config_history(cid: int, p: Principal = Depends(require_course_teacher), c=Depends(container)):
    return c.admin.config_history(p, cid)


# ---------------------------------------------------------------- 导出（FR-LOG-02）
@router.post('/exports', status_code=202)
def create_export(body: ExportIn, p: Principal = Depends(teacher), c=Depends(container)):
    return c.exports.start(p, body.course_id, body.since, body.until)


@router.get('/courses/{cid}/exports', response_model=list[ExportRow])
def recent_exports(cid: int, p: Principal = Depends(require_course_teacher), c=Depends(container)):
    return c.exports.recent(cid)


@router.get('/exports/{eid}')
def get_export(eid: str, p: Principal = Depends(teacher), c=Depends(container)):
    status, path = c.exports.get(p, eid)
    if path:
        return FileResponse(path, media_type='application/zip', filename=f'export-{eid}.zip')
    if status == 'failed':
        raise AppError('E_INTERNAL', '导出失败，请重新发起。')
    return JSONResponse({'export_id': eid, 'status': status}, status_code=202)


# ---------------------------------------------------------------- 操作记录
@router.get('/courses/{cid}/logs')
def logs(cid: int, page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100), p: Principal = Depends(require_course_teacher),
         c=Depends(container)):
    return c.admin.logs(cid, page, size)
