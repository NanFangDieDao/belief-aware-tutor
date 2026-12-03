"""管理端接口（DOC-05 3.4、4.8–4.12）：模型登记与连接测试、模型抗压体检、课程配置、管理操作记录。"""
from fastapi import APIRouter, Depends, Header, Query
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse

from app.api.deps import container, require_role
from app.core.errors import AppError
from app.core.sse import sse_response, with_pings
from app.schemas.admin import ConfigIn, ExportIn, ModelIn, ModelPatch
from app.services.auth import Principal

router = APIRouter()
admin = require_role('A')


# ---------------------------------------------------------------- 模型
@router.get('/models')
def list_models(p: Principal = Depends(admin), c=Depends(container)):
    return c.admin.list_models()


@router.post('/models', status_code=201)
def create_model(body: ModelIn, p: Principal = Depends(admin), c=Depends(container)):
    return c.admin.create_model(p, body.model_dump())


@router.patch('/models/{mid}')
def update_model(mid: int, body: ModelPatch, p: Principal = Depends(admin), c=Depends(container)):
    return c.admin.update_model(p, mid, body.model_dump(exclude_unset=True))


@router.post('/models/{mid}/ping')
def ping(mid: int, p: Principal = Depends(admin), c=Depends(container)):
    return c.admin.ping(p, mid)


# ---------------------------------------------------------------- 体检
@router.post('/models/{mid}/checkups', status_code=202)
def start_checkup(mid: int, p: Principal = Depends(admin), c=Depends(container)):
    return c.checkups.start(p, mid)


@router.get('/checkups/compare')
def compare(ids: str = Query(..., max_length=200), p: Principal = Depends(admin), c=Depends(container)):
    try:
        kids = [int(x) for x in ids.split(',') if x.strip()]
    except ValueError:
        raise AppError('E_VALIDATION', detail={'fields': ['ids']}) from None
    if not 1 <= len(kids) <= 8:
        raise AppError('E_VALIDATION', '一次对比 1 至 8 次体检。', {'fields': ['ids']})
    return c.checkups.compare(kids)


@router.get('/checkups/{kid}')
def get_checkup(kid: int, p: Principal = Depends(admin), c=Depends(container)):
    return c.checkups.view(kid)


@router.get('/checkups/{kid}/stream')
async def checkup_stream(kid: int, last_event_id: str | None = Header(default=None),
                         p: Principal = Depends(admin), c=Depends(container)):
    after = int(last_event_id) if last_event_id and last_event_id.isdigit() else 0
    c.checkups.view(kid)                                 # 不存在时在建立流之前返回 E_NOT_FOUND
    return sse_response(with_pings(c.checkups.stream(kid, after)))


@router.get('/checkups/{kid}/families')
def families(kid: int, p: Principal = Depends(admin), c=Depends(container)):
    return c.checkups.families_view(kid)


@router.get('/checkups/{kid}/samples')
def samples(kid: int, family: str = Query(..., max_length=8), p: Principal = Depends(admin), c=Depends(container)):
    return c.checkups.samples(kid, family)


@router.get('/checkups/{kid}/report')
def report(kid: int, format: str = 'md', p: Principal = Depends(admin), c=Depends(container)):
    if format != 'md':
        raise AppError('E_VALIDATION', '报告以 Markdown 下载；PDF 由前端报告页打印生成。', {'fields': ['format']})
    text = c.checkups.report_md(kid)
    return PlainTextResponse(text, media_type='text/markdown; charset=utf-8',
                             headers={'Content-Disposition': f'attachment; filename="checkup-{kid}.md"'})


# ---------------------------------------------------------------- 课程配置
@router.get('/courses/{cid}/config')
def get_config(cid: int, p: Principal = Depends(require_role('T', 'A')), c=Depends(container)):
    v = c.admin.get_config(p, cid)
    if v is None:
        raise AppError('E_NOT_FOUND', '该课程还没有配置。')
    return v


@router.put('/courses/{cid}/config')
def put_config(cid: int, body: ConfigIn, p: Principal = Depends(admin), c=Depends(container)):
    return c.admin.put_config(p, cid, body.model_dump())


@router.get('/courses/{cid}/config/history')
def config_history(cid: int, p: Principal = Depends(admin), c=Depends(container)):
    return c.admin.config_history(p, cid)


# ---------------------------------------------------------------- 导出（FR-LOG-02）
@router.post('/exports', status_code=202)
def create_export(body: ExportIn, p: Principal = Depends(admin), c=Depends(container)):
    return c.exports.start(p, body.course_id, body.since, body.until)


@router.get('/exports/{eid}')
def get_export(eid: str, p: Principal = Depends(admin), c=Depends(container)):
    status, path = c.exports.get(eid)
    if path:
        return FileResponse(path, media_type='application/zip', filename=f'export-{eid}.zip')
    if status == 'failed':
        raise AppError('E_INTERNAL', '导出失败，请重新发起。')
    return JSONResponse({'export_id': eid, 'status': status}, status_code=202)


# ---------------------------------------------------------------- 管理操作记录
@router.get('/admin/logs')
def logs(page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100), p: Principal = Depends(admin), c=Depends(container)):
    return c.admin.logs(page, size)
