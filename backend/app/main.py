"""Web 服务入口（DOC-03 第 4 节）：FastAPI 单进程，接口前缀 /api/v1，同时托管前端静态文件。

启动：uvicorn app.main:app --host 127.0.0.1 --port 8000（backend 目录下；配置见 app/core/settings.py）。
"""
import contextlib
import logging
import os
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import __version__
from app.api.routes import admin, auth, lecture, scope, tasks, teacher, tutor
from app.container import Container
from app.core.errors import AppError
from app.core.logging import request_id, setup_logging
from app.core.settings import Settings

API = '/api/v1'
SAFE_METHODS = {'GET', 'HEAD', 'OPTIONS'}
log = logging.getLogger('app.http')


def create_app(settings: Settings | None = None, container: Container | None = None) -> FastAPI:
    settings = settings or (container.settings if container else Settings.from_env())
    setup_logging(settings.log_dir)

    @contextlib.asynccontextmanager
    async def lifespan(app):
        c = container or Container(settings)
        app.state.container = c
        await c.startup()
        try:
            yield
        finally:
            await c.shutdown()

    # 接口文档默认关闭，开发时设 BAT_API_DOCS=1 打开（ADV-07）
    docs = settings.api_docs
    app = FastAPI(title='课程辅导', version=__version__, lifespan=lifespan,
                  docs_url=f'{API}/docs' if docs else None, openapi_url=f'{API}/openapi.json' if docs else None, redoc_url=None)

    @app.middleware('http')
    async def request_context(request: Request, call_next):
        rid = uuid.uuid4().hex[:12]
        token = request_id.set(rid)
        t0 = time.monotonic()
        try:
            if (request.url.path.startswith(API) and request.method not in SAFE_METHODS
                    and request.headers.get('x-requested-with') != 'fetch'):
                resp = JSONResponse(AppError('E_FORBIDDEN', '缺少请求头 X-Requested-With。').body(), status_code=403)
            else:
                resp = await call_next(request)
            resp.headers['X-Request-Id'] = rid
            log.info('request', extra={'method': request.method, 'path': request.url.path, 'status': resp.status_code,
                                       'ms': int((time.monotonic() - t0) * 1000)})
            return resp
        finally:
            request_id.reset(token)

    @app.exception_handler(AppError)
    async def app_error(_req, e: AppError):
        wait = e.detail.get('retry_after') if isinstance(e.detail, dict) else None
        return JSONResponse(e.body(), status_code=e.status, headers={'Retry-After': str(wait)} if wait else None)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_req, e: RequestValidationError):
        fields = ['.'.join(str(x) for x in err['loc'][1:]) for err in e.errors()]
        return JSONResponse(AppError('E_VALIDATION', detail={'fields': fields}).body(), status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_req, e: StarletteHTTPException):
        code = {404: 'E_NOT_FOUND', 405: 'E_NOT_FOUND', 401: 'E_AUTH_REQUIRED', 403: 'E_FORBIDDEN'}.get(e.status_code, 'E_INTERNAL')
        return JSONResponse(AppError(code).body(), status_code=e.status_code)

    @app.exception_handler(Exception)
    async def internal_error(_req, e: Exception):
        log.exception('未处理的异常')
        return JSONResponse(AppError('E_INTERNAL', detail={'request_id': request_id.get()}).body(), status_code=500)

    for r in (auth.router, tasks.router, tutor.router, teacher.router, admin.router, lecture.router, scope.router):
        app.include_router(r, prefix=API)
    _mount_frontend(app, settings.frontend_dist)
    return app


def _mount_frontend(app, dist):
    """托管前端构建结果；前端路由（/learn、/teach、/admin 等）一律返回 index.html。"""
    index = os.path.join(dist, 'index.html')
    if not os.path.isfile(index):
        return
    if os.path.isdir(os.path.join(dist, 'assets')):
        app.mount('/assets', StaticFiles(directory=os.path.join(dist, 'assets')), name='assets')

    @app.get('/{path:path}', include_in_schema=False)
    async def spa(path: str):
        if path.startswith('api/'):
            raise AppError('E_NOT_FOUND')
        f = os.path.join(dist, path)
        root = os.path.realpath(dist)
        if path and os.path.isfile(f) and os.path.commonpath([root, os.path.realpath(f)]) == root:   # ADV-09
            return FileResponse(f)
        return FileResponse(index)


def __getattr__(name):
    # uvicorn app.main:app 时才按环境变量构造应用，导入本模块（测试）不产生副作用
    if name == 'app':
        return create_app()
    raise AttributeError(name)
