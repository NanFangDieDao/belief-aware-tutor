"""数据导出（DOC-04 5.6，DOC-05 3.4，FR-LOG-02，NFR-PRIV-01）。

异步生成 zip 文件到 `<data_dir>/exports/`，内含 `sessions.jsonl`、`turns.jsonl`（含 `fg_log`）、`events.jsonl`、`llm_calls.jsonl`
和说明文件 `README.txt`。用户编号替换为本次导出内一致的随机编号（P001 起，顺序随机），不含账号、显示名与邀请信息；
调用记录只有用途、耗时、令牌数与成败，不含提示词与密钥。文件 24 小时后删除。
"""
import json
import logging
import os
import random
import re
import secrets
import time
import zipfile

from sqlalchemy import select

from app.core.clock import utcnow
from app.core.errors import AppError
from app.db.models import AdminLog, Event, LLMCall, Session, Turn

log = logging.getLogger('app.export')
KEEP_S = 24 * 3600
EID_RE = re.compile(r'^[0-9a-f]{16}$')

README = """导出说明
- 只含真实使用的会话（origin=live）{scope}。
- student 字段为本次导出内的随机编号，同一学生在本次导出的各文件中编号一致，不同次导出之间不对应。
- turns.jsonl 的 fg_log 为防护流程的完整记录；llm_calls.jsonl 不含提示词与回复。
- 时间为 UTC。
"""


def _j(x):
    return json.dumps(x, ensure_ascii=False)


class ExportService:
    def __init__(self, db, data_dir, executor):
        self.db, self.executor = db, executor
        self.dir = os.path.join(data_dir, 'exports')
        self.status: dict[str, dict] = {}

    def _path(self, eid):
        return os.path.join(self.dir, f'export-{eid}.zip')

    def _sweep(self):
        if not os.path.isdir(self.dir):
            return
        cutoff = time.time() - KEEP_S
        for f in os.listdir(self.dir):
            fp = os.path.join(self.dir, f)
            if os.path.isfile(fp) and os.path.getmtime(fp) < cutoff:
                os.remove(fp)

    def start(self, p, course_id, frm=None, to=None):
        """导出一门课程的数据（2.0 起由该课程的教师发起，FR-LOG-02）。"""
        if p.role != 'teacher' or course_id not in p.course_ids:
            raise AppError('E_FORBIDDEN')
        os.makedirs(self.dir, exist_ok=True)
        self._sweep()
        eid = secrets.token_hex(8)
        self.status[eid] = {'status': 'running', 'created_at': utcnow()}
        with self.db.tx() as s:
            s.add(AdminLog(user_id=p.id, action='export.create', target=eid,
                           detail_json=_j({'course_id': course_id, 'from': frm, 'to': to}), created_at=utcnow()))
        self.executor.submit(self._run, eid, course_id, frm, to)
        return {'export_id': eid, 'status': 'running', 'download': f'/api/v1/exports/{eid}'}

    def get(self, p, eid):
        """返回（状态, 文件路径或 None）。只有导出所属课程的教师可以下载。"""
        if not EID_RE.match(eid):
            raise AppError('E_NOT_FOUND')
        with self.db.tx() as s:
            log = s.scalar(select(AdminLog).where(AdminLog.action == 'export.create', AdminLog.target == eid))
        if log is None:
            raise AppError('E_NOT_FOUND')
        if json.loads(log.detail_json or '{}').get('course_id') not in p.course_ids:
            raise AppError('E_FORBIDDEN')
        st = self.status.get(eid)
        if os.path.isfile(self._path(eid)):
            return 'done', self._path(eid)
        if st is None:
            raise AppError('E_NOT_FOUND')
        return st['status'], None

    def _run(self, eid, course_id, frm, to):
        try:
            self._build(eid, course_id, frm, to)
            self.status[eid]['status'] = 'done'
        except Exception:
            log.exception('导出 %s 失败', eid)
            self.status[eid]['status'] = 'failed'

    def _build(self, eid, course_id, frm, to):
        cond = [Session.origin == 'live']
        if course_id is not None:
            cond.append(Session.course_id == course_id)
        if frm:
            cond.append(Session.last_active_at >= frm)
        if to:
            cond.append(Session.started_at <= to)
        with self.db.tx() as s:
            sessions = s.scalars(select(Session).where(*cond).order_by(Session.id)).all()
            sids = [x.id for x in sessions]
            uids = sorted({x.user_id for x in sessions})
            random.SystemRandom().shuffle(uids)
            pid = {u: f'P{i + 1:03d}' for i, u in enumerate(uids)}
            turns = s.scalars(select(Turn).where(Turn.session_id.in_(sids)).order_by(Turn.session_id, Turn.seq)).all() if sids else []
            tids = [t.id for t in turns]
            events = s.scalars(select(Event).where(Event.session_id.in_(sids)).order_by(Event.id)).all() if sids else []
            calls = s.scalars(select(LLMCall).where(LLMCall.turn_id.in_(tids)).order_by(LLMCall.id)).all() if tids else []
            sess_user = {x.id: x.user_id for x in sessions}
            rows = {
                'sessions.jsonl': [{'session_id': x.id, 'student': pid[x.user_id], 'course_id': x.course_id, 'unit_id': x.unit_id,
                                    'config_id': x.config_id, 'guard_level': x.guard_level, 'tutor_model_id': x.tutor_model_id,
                                    'reviewer_model_id': x.reviewer_model_id, 'n_turns': x.n_turns, 'started_at': x.started_at,
                                    'last_active_at': x.last_active_at} for x in sessions],
                'turns.jsonl': [{'turn_id': t.id, 'session_id': t.session_id, 'student': pid[sess_user[t.session_id]], 'seq': t.seq,
                                 'status': t.status, 'student_text': t.student_text, 'code': t.code_attached,
                                 'utt_type': t.utt_type, 'route': t.route, 'route_reason': t.route_reason,
                                 'final_text': t.final_text, 'explicit_correction': t.explicit_correction,
                                 'n_rewrites': t.n_rewrites, 'unresolved': t.unresolved, 'uncovered': t.uncovered,
                                 'n_tutor_calls': t.n_tutor_calls, 'n_reviewer_calls': t.n_reviewer_calls, 'tokens': t.tokens,
                                 'latency_ms': t.latency_ms, 'feedback': t.feedback, 'error_code': t.error_code,
                                 'prompt_version': t.prompt_version, 'created_at': t.created_at, 'finished_at': t.finished_at,
                                 'fg_log': json.loads(t.fg_log_json) if t.fg_log_json else None} for t in turns],
                'events.jsonl': [{'event_id': e.id, 'session_id': e.session_id, 'turn_id': e.turn_id,
                                  'student': pid[sess_user[e.session_id]], 'unit_id': e.unit_id, 'type': e.type,
                                  'node_id': e.node_id, 'mu_id': e.mu_id, 'detail': json.loads(e.detail_json or '{}'),
                                  'created_at': e.created_at} for e in events],
                'llm_calls.jsonl': [{'call_id': c.id, 'turn_id': c.turn_id, 'purpose': c.purpose, 'step': c.step, 'model_id': c.model_id,
                                     'priority': c.priority, 'queued_ms': c.queued_ms, 'latency_ms': c.latency_ms,
                                     'prompt_tokens': c.prompt_tokens, 'completion_tokens': c.completion_tokens,
                                     'retries': c.retries, 'ok': c.ok, 'error_kind': c.error_kind, 'created_at': c.created_at}
                                    for c in calls],
            }
        tmp = self._path(eid) + '.part'
        scope = '' if course_id is None else f'，课程 {course_id}'
        with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as z:
            z.writestr('README.txt', README.format(scope=scope))
            for name, items in rows.items():
                z.writestr(name, ''.join(_j(r) + '\n' for r in items))
        os.replace(tmp, self._path(eid))
