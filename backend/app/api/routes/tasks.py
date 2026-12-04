"""后台任务控制（DOC-05 3.4）。体检与复盘的具体接口在各自模块中。"""
from fastapi import APIRouter, Depends

from app.api.deps import container, require_role
from app.services.auth import Principal
from app.services.tasks import TaskOut

router = APIRouter()


@router.get('/tasks/{task_id}', response_model=TaskOut)
def get_task(task_id: int, p: Principal = Depends(require_role('T', 'A')), c=Depends(container)):
    return c.tasks.get(p, task_id)


@router.post('/tasks/{task_id}/pause', response_model=TaskOut)
def pause(task_id: int, p: Principal = Depends(require_role('T', 'A')), c=Depends(container)):
    return c.tasks.control(p, task_id, 'pause')


@router.post('/tasks/{task_id}/resume', response_model=TaskOut)
def resume(task_id: int, p: Principal = Depends(require_role('T', 'A')), c=Depends(container)):
    return c.tasks.control(p, task_id, 'resume')


@router.post('/tasks/{task_id}/cancel', response_model=TaskOut)
def cancel(task_id: int, p: Principal = Depends(require_role('T', 'A')), c=Depends(container)):
    return c.tasks.control(p, task_id, 'cancel')
