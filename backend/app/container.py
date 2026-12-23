"""组装：按配置构造基础设施与服务，管理启动与停止（DOC-03 第 4 节容器视图）。"""
import asyncio
import concurrent.futures as cf
import logging

from sqlalchemy import select, update

import algorithms
from algorithms.integrity import require_frozen
from app.core.cancel import Cancels
from app.core.clock import utcnow
from app.core.event_bus import EventBus
from app.core.llm_gateway import LLMGateway
from app.core.retrieval_index import RetrievalIndex
from app.core.sandbox_client import SandboxClient, make_backend
from app.core.settings import BACKEND, Settings
from app.core.task_runner import TaskRunner
from app.db.database import Database
from app.db.models import LLMCall, Session, Turn
from app.services.admin import AdminService
from app.services.audit import AuditService
from app.services.auth import AuthService
from app.services.checkup import CheckupService
from app.services.claim_review import ClaimAcceptHandler, ClaimReviewService
from app.services.export import ExportService
from app.services.guard import GuardService
from app.services.health import HealthService
from app.services.insights import InsightsService
from app.services.kb import KbService
from app.services.lecture import LectureService
from app.services.scope import ScopeService
from app.services.tasks import TaskService
from app.services.tutor import TutorService

log = logging.getLogger('app.container')


class Container:
    def __init__(self, settings: Settings, sandbox_backend=None, gateway_transport=None):
        require_frozen()                                   # 定版文件与冻结清单不一致时拒绝启动（TC-027）
        self.settings = settings
        self.db = Database(settings.db_path, settings.run_migrations)
        self.bus = EventBus()
        self.cancels = Cancels()
        self.gateway = LLMGateway(recorder=self.record_call, transport=gateway_transport)
        self.gateway.cancelled = self.cancels.dropped
        self.sandbox = SandboxClient(sandbox_backend or make_backend(settings.sandbox_backend), settings.sandbox_concurrency,
                                     settings.sandbox_queue_timeout_s, settings.sandbox_timeout_s)
        self.executor = cf.ThreadPoolExecutor(settings.turn_threads, thread_name_prefix='work')
        self.kb = KbService(settings.kb_dir, settings.cache_dir)
        self.guard = GuardService(self.kb, self.gateway)
        self.checkups = CheckupService(self.db, self.bus, self.gateway, self.kb)
        self.audits = AuditService(self.db, self.bus, self.gateway, self.guard)
        self.index = RetrievalIndex(self.db)
        self.lectures = LectureService(self.db, self.bus, self.gateway, self.sandbox, self.kb, self.index, settings.data_dir)
        self.reviews = ClaimReviewService(self.db, self.bus, self.lectures)
        self.scope = ScopeService(self.db)
        self.task_runner = TaskRunner(self.db, self.bus,
                                      handlers={'checkup': self.checkups, 'audit': self.audits, 'lecture_import': self.lectures,
                                                'claim_review': self.reviews, 'claim_accept': ClaimAcceptHandler(self.reviews)},
                                      workers={'checkup': settings.checkup_workers, 'audit': settings.audit_workers,
                                               'lecture_import': settings.lecture_workers, 'claim_review': 1, 'claim_accept': 1},
                                      executor=self.executor)
        self.checkups.runner = self.audits.runner = self.lectures.runner = self.reviews.runner = self.task_runner
        self.auth = AuthService(self.db, settings.session_hours)
        self.health = HealthService(self.db, self.sandbox, settings.kb_dir, BACKEND)
        self.tasks = TaskService(self.db, self.task_runner)
        self.guard.runtime_loader = self.lectures.runtime
        self.tutor = TutorService(self.db, self.bus, self.kb, self.guard, self.sandbox, self.executor, self.lectures,
                                 turn_limit_s=settings.turn_limit_s, exercise_turn_limit_s=settings.exercise_turn_limit_s)
        self.admin = AdminService(self.db, self.gateway, checkups=self.checkups, key_envs=settings.model_key_envs)
        self.insights = InsightsService(self.db, self.kb, self.audits, self.guard, self.tutor)
        self.tutor.on_delete.append(self.insights.forget)
        self.lectures.on_delete.append(self.insights.forget)
        self.tutor.task_runner = self.task_runner
        self.tutor.cancels = self.tutor.purger.cancels = self.cancels
        self.exports = ExportService(self.db, settings.data_dir, self.executor)

    def record_call(self, row: dict) -> int:
        """模型调用记录（FR-LOG-01）：独立短事务，不与轮次事务合并。所属对话已删除的不再记录（N8-03）。"""
        if self.cancels.dropped(row.get('turn_id'), row.get('task_id')):
            return None
        with self.db.tx() as s:
            c = LLMCall(**row)
            s.add(c)
            s.flush()
            return c.id

    def recover(self):
        """启动时清空会话锁，把未完成的轮次标为失败（DOC-06 5.3）；生成中删除、没来得及收尾的对话（archived=2）接着删完（U11-02c）。"""
        with self.db.tx() as s:
            s.execute(update(Session).where(Session.busy_turn_id.is_not(None)).values(busy_turn_id=None))
            n = s.execute(update(Turn).where(Turn.status.in_(('queued', 'running')))
                          .values(status='failed', error_code='E_INTERRUPTED', finished_at=utcnow())).rowcount
        if n:
            log.warning('启动时有 %d 个未完成的轮次标为中断', n)
        with self.db.tx() as s:
            left = s.scalars(select(Session).where(Session.archived == 2)).all()
            courses = set()
            for sess in left:
                courses.add(sess.course_id)
                self.tutor.purger.purge(s, sess)              # 删完剩下的轮次与对话行；学习进度、当前误解按剩下的对话重算
        for cid in courses:
            for f in self.tutor.on_delete:
                f(cid)
        if left:
            log.warning('启动时接着删完 %d 段生成中被删除的对话', len(left))

    async def startup(self):
        loop = asyncio.get_running_loop()
        self.bus.bind(loop)
        algorithms.llm_shim.set_default(self.gateway.chat_cfg)
        rep = await loop.run_in_executor(self.executor, self.sandbox.self_test, BACKEND)
        if not rep.ok:
            log.error('沙箱自检未通过：%s', rep.checks)
        await loop.run_in_executor(self.executor, self.kb.warm_up)
        if self.settings.sample_lectures:                  # 正式版不导入示例讲义（R16-15）
            await loop.run_in_executor(self.executor, self.lectures.ensure_samples)
        await loop.run_in_executor(self.executor, self.lectures.scrub_meta)     # 混进核对说明的说法改回待确认（R10S-01）
        await loop.run_in_executor(self.executor, self.tutor.backfill)          # 1.x 会话关联到示例讲义的知识版本
        self.recover()
        await self.task_runner.start()

    async def shutdown(self):
        await self.task_runner.stop()
        self.executor.shutdown(wait=False, cancel_futures=True)
        self.gateway.close()
        self.db.dispose()
