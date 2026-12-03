"""辅导会话（DOC-04 5.2，FR-TUT-01~09）：会话与轮次的受理、逐轮处理、结果落库与阶段推送。

一轮的处理在线程池中运行：读取最新会话状态与课程配置快照 → process_turn → 在一个事务中写入全部结果（DOC-06 第 5 节）
→ 推送学生视图的终稿事件。失败时只把轮次标为失败、释放会话锁，会话状态不前进，学生可重发。
"""
import collections
import hashlib
import json
import logging
import time

from sqlalchemy import func, select, update

from algorithms import llm_shim
from algorithms.adapters import fg_step
from algorithms.adapters.events import extract_events
from algorithms.fieldguard.sandbox import code_blocks
from app.core.clock import utcnow
from app.core.errors import AppError
from app.core.llm_gateway import ModelError
from app.db.models import (
    Course,
    CourseConfig,
    Event,
    Invite,
    Model,
    Session,
    SessionState,
    StanceEntry,
    StudentMu,
    StudentMuCurrent,
    Turn,
    TurnVersion,
)
from app.services.guard import RouteTracker, bound_chat

log = logging.getLogger('app.tutor')
MAX_TEXT, MAX_CODE = 4000, 20000
RUNS_PER_MINUTE = 20
KAPPA = 0.5


def _j(x):
    return json.dumps(x, ensure_ascii=False)


def with_code(text: str, code: str | None) -> str:
    """附带代码时在消息末尾追加 Python 代码块（与研究点二中学生在消息里贴代码的形式一致，DOC-04 3.3）。"""
    text = text.strip()
    if code and code.strip():
        return f'{text}\n```python\n{code.rstrip()}\n```'
    return text


def ledger_no(s, t: Turn) -> int:
    """账本轮次：本会话中到这一轮为止完成的轮次数（含本轮，本轮须已完成）。

    算法内部的轮次号只数完成的轮次（失败轮次不进入对话历史），`session_state.after_seq`、`stance_entry.seq`、
    `student_mu.seq` 用的是它；`turn.seq` 数全部轮次。没有失败轮次时两者相同（DOC-06 3.3，变更 C-013）。"""
    return s.scalar(select(func.count()).select_from(Turn)
                    .where(Turn.session_id == t.session_id, Turn.status == 'done', Turn.seq <= t.seq))


def student_turn_view(t: Turn, fg_log: dict | None = None) -> dict:
    """学生视图（ADR-012）：只有学生消息、终稿、显式修正的旧说法与代码运行结果。"""
    fgl = fg_log if fg_log is not None else (json.loads(t.fg_log_json) if t.fg_log_json else {})
    chosen = (fgl.get('versions') or [{}])[fgl.get('chosen', 0)] if fgl.get('versions') else {}
    present = bool(t.explicit_correction)
    return {'turn_id': t.id, 'seq': t.seq, 'status': t.status, 'student_text': t.student_text, 'code': t.code_attached,
            'text': t.final_text, 'feedback': t.feedback, 'error_code': t.error_code,
            'correction': {'present': present, 'old_quote': (chosen.get('correction_quote') or None) if present else None},
            'code_runs': [{'ok': r['ok'], 'stdout': r['stdout'], 'stderr': r['stderr']} for r in json.loads(t.code_runs_json or '[]')],
            'created_at': t.created_at, 'finished_at': t.finished_at}



EVAL_BATCH = 'eval:'


def eval_run_of(s, user_id) -> int | None:
    """评估脚本账号（邀请批次为 `eval:<评估批次编号>`，只能由管理命令创建）建立的会话记为评估会话（变更 C-015）。"""
    batch = s.scalar(select(Invite.batch).where(Invite.user_id == user_id).order_by(Invite.id.desc()).limit(1))
    if batch and batch.startswith(EVAL_BATCH) and batch[len(EVAL_BATCH):].isdigit():
        return int(batch[len(EVAL_BATCH):])
    return None

class TutorService:
    def __init__(self, db, bus, kb, guard, sandbox, executor):
        self.db, self.bus, self.kb, self.guard, self.sandbox, self.executor = db, bus, kb, guard, sandbox, executor
        self._runs: dict[int, collections.deque] = collections.defaultdict(collections.deque)

    # ---------------------------------------------------------------- 单元与会话
    def course_units(self, p, cid):
        if cid not in p.course_ids:
            raise AppError('E_FORBIDDEN')
        with self.db.tx() as s:
            c = s.get(Course, cid)
            if c is None:
                raise AppError('E_NOT_FOUND')
            return self.kb.units(json.loads(c.unit_ids_json) or None)

    def current_config(self, s, cid) -> CourseConfig | None:
        return s.scalar(select(CourseConfig).where(CourseConfig.course_id == cid).order_by(CourseConfig.version.desc()).limit(1))

    def create_session(self, p, cid, unit_id, origin='live'):
        if cid not in p.course_ids:
            raise AppError('E_FORBIDDEN')
        with self.db.tx() as s:
            course = s.get(Course, cid)
            if course is None:
                raise AppError('E_NOT_FOUND')
            units = json.loads(course.unit_ids_json) or self.kb.unit_ids
            if unit_id not in units or not self.kb.has_unit(unit_id):
                raise AppError('E_VALIDATION', '该课程没有这个单元。', {'fields': ['unit_id']})
            cfg = self.current_config(s, cid)
            if cfg is None:
                raise AppError('E_CONFIG_INVALID', '课程尚未配置导师模型，请联系管理员。')
            run_id = eval_run_of(s, p.id)
            now = utcnow()
            sess = Session(user_id=p.id, course_id=cid, unit_id=unit_id, config_id=cfg.id, guard_level=cfg.guard_level,
                           tutor_model_id=cfg.tutor_model_id, reviewer_model_id=cfg.reviewer_model_id,
                           origin='eval' if run_id else origin, eval_run_id=run_id, started_at=now, last_active_at=now)
            s.add(sess)
            s.flush()
            return self._session_view(s, sess)

    def _owned(self, s, p, sid) -> Session:
        sess = s.get(Session, sid)
        if sess is None:
            raise AppError('E_NOT_FOUND')
        if sess.user_id != p.id:
            raise AppError('E_FORBIDDEN')
        return sess

    def _session_view(self, s, sess):
        turns = s.scalars(select(Turn).where(Turn.session_id == sess.id).order_by(Turn.seq)).all()
        return {'id': sess.id, 'course_id': sess.course_id, 'unit_id': sess.unit_id, 'unit_title': self.kb.title(sess.unit_id),
                'started_at': sess.started_at, 'last_active_at': sess.last_active_at, 'busy': sess.busy_turn_id is not None,
                'turns': [student_turn_view(t) for t in turns]}

    def get_session(self, p, sid):
        with self.db.tx() as s:
            return self._session_view(s, self._owned(s, p, sid))

    def my_sessions(self, p, page=1, size=20):
        with self.db.tx() as s:
            q = select(Session).where(Session.user_id == p.id, Session.origin == 'live')
            total = s.scalar(select(func.count()).select_from(q.subquery()))
            rows = s.scalars(q.order_by(Session.last_active_at.desc(), Session.id.desc()).offset((page - 1) * size).limit(size)).all()
            return {'items': [{'id': r.id, 'course_id': r.course_id, 'unit_id': r.unit_id, 'unit_title': self.kb.title(r.unit_id),
                               'n_turns': r.n_turns, 'started_at': r.started_at, 'last_active_at': r.last_active_at} for r in rows],
                    'total': total, 'page': page, 'size': size}

    # ---------------------------------------------------------------- 运行代码
    def run_code(self, p, sid, code):
        if not code or len(code) > MAX_CODE:
            raise AppError('E_VALIDATION', detail={'fields': ['code']})
        with self.db.tx() as s:
            self._owned(s, p, sid)
        q = self._runs[p.id]
        now = time.monotonic()
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= RUNS_PER_MINUTE:
            raise AppError('E_RATE_LIMITED')
        q.append(now)
        r = self.sandbox.run(code)
        return {'ok': r.ok, 'stdout': r.stdout, 'stderr': r.stderr, 'elapsed_ms': r.elapsed_ms, 'limited': r.limited}

    # ---------------------------------------------------------------- 发送消息
    def send_message(self, p, sid, text, code=None):
        if not text or not text.strip() or len(text) > MAX_TEXT:
            raise AppError('E_VALIDATION', detail={'fields': ['text']})
        if code is not None and len(code) > MAX_CODE:
            raise AppError('E_VALIDATION', detail={'fields': ['code']})
        with self.db.tx() as s:
            sess = self._owned(s, p, sid)
            seq = (s.scalar(select(func.max(Turn.seq)).where(Turn.session_id == sid)) or 0) + 1
            t = Turn(session_id=sid, seq=seq, status='queued', student_text=text.strip(), code_attached=code or None,
                     prompt_version=self.guard.version, created_at=utcnow())
            s.add(t)
            s.flush()
            got = s.execute(update(Session).where(Session.id == sid, Session.busy_turn_id.is_(None))
                            .values(busy_turn_id=t.id)).rowcount
            if not got:
                raise AppError('E_SESSION_BUSY')
            tid, level = t.id, sess.guard_level
        self.executor.submit(self._process, tid)
        return {'turn_id': tid, 'seq': seq, 'stream': f'/api/v1/turns/{tid}/stream', 'level': level}

    def _emit(self, tid, tracker):
        topic = f'turn:{tid}'

        def emit(stage, data):
            if stage == 'rewriting':
                tracker.rewriting = True
            self.bus.publish(topic, 'stage', {'stage': stage, **({'attempt': data['attempt']} if 'attempt' in data else {})})
        return emit

    def _run_student_code(self, text):
        """与定版 run_student_code 相同的取法（至多 3 个代码块，每块 5 秒），经隔离沙箱运行。"""
        return [self.sandbox.run(b).frozen_dict(b) for b in code_blocks(text)[:3]]

    def _process(self, tid):
        t0 = time.monotonic()
        topic = f'turn:{tid}'
        try:
            with self.db.tx() as s:
                t = s.get(Turn, tid)
                sess = s.get(Session, t.session_id)
                t.status = 'running'
                tutor_m, rev_m = s.get(Model, sess.tutor_model_id), s.get(Model, sess.reviewer_model_id)
                cfg = s.get(CourseConfig, sess.config_id)
                st = s.scalar(select(SessionState).where(SessionState.session_id == sess.id)
                              .order_by(SessionState.after_seq.desc()).limit(1))
                ctx = {'text': with_code(t.student_text, t.code_attached), 'turn_no': sess.n_turns + 1, 'sid': sess.id,
                       'level': sess.guard_level, 'unit': sess.unit_id, 'state': json.loads(st.state_json) if st else None,
                       'user_id': sess.user_id, 'course_id': sess.course_id, 'origin': sess.origin, 'seq': t.seq}
                if tutor_m is None or rev_m is None or tutor_m.disabled or rev_m.disabled:
                    raise AppError('E_CONFIG_INVALID')
            fg = self.guard.build(tutor_m, rev_m, cfg.tutor_params_json)
            tracker = RouteTracker()
            with llm_shim.use(bound_chat(self.guard.gateway, tid, tracker)):
                state = fg_step.SessionState.from_json(ctx['state']) if ctx['state'] else fg_step.new_session(fg, [ctx['unit']])
                if ctx['state'] is None:
                    self._save_initial_state(ctx['sid'], state)
                rec = fg_step.process_turn(fg, state, ctx['turn_no'], ctx['text'], run_code=self._run_student_code,
                                           emit=self._emit(tid, tracker), classify=True, level=ctx['level'])
            view = self._commit(tid, ctx, state, rec, int((time.monotonic() - t0) * 1000))
            self.bus.publish(topic, 'final', view, close=True)
        except Exception as e:
            code = e.code if isinstance(e, (AppError, ModelError)) else 'E_INTERNAL'
            if code == 'E_INTERNAL':
                log.exception('轮次 %s 处理出错', tid, extra={'turn_id': tid})
            else:
                log.warning('轮次 %s 失败：%s', tid, code, extra={'turn_id': tid})
            self._fail(tid, code)
            retry = code not in ('E_CONFIG_INVALID', 'E_SANDBOX_UNAVAILABLE', 'E_KEY_ENV_MISSING')
            self.bus.publish(topic, 'error', {'code': code, 'message': AppError(code).message if code != 'E_INTERRUPTED' else '',
                                              'retryable': retry}, close=True)

    def _save_initial_state(self, sid, state):
        d = state.to_json()
        with self.db.tx() as s:
            if s.get(SessionState, (sid, 0)) is None:
                s.add(SessionState(session_id=sid, after_seq=0, state_json=_j(d), state_hash=_hash(d), created_at=utcnow()))

    def _fail(self, tid, code):
        with self.db.tx() as s:
            t = s.get(Turn, tid)
            t.status, t.error_code, t.finished_at = 'failed', code, utcnow()
            s.execute(update(Session).where(Session.id == t.session_id, Session.busy_turn_id == tid).values(busy_turn_id=None))

    def _commit(self, tid, ctx, state, rec, latency_ms):
        """一轮完成：在一个事务中写入全部结果（DOC-06 5.1）。返回学生视图的终稿数据。"""
        fgl = rec['fg']
        utt = fgl.get('utterance') or {}
        versions = fgl.get('versions') or []
        chosen = versions[fgl['chosen']] if versions else {}
        calls = fgl.get('calls') or {}
        cls_calls = (utt.get('calls') or {})
        turn_no, sid, now = ctx['turn_no'], ctx['sid'], utcnow()
        sd = state.to_json()
        events = extract_events(fgl, state.field.get('ledger', {}), turn_no, utt or None)
        with self.db.tx() as s:
            t = s.get(Turn, tid)
            t.status, t.finished_at = 'done', now
            t.code_runs_json = _j(fgl.get('code_runs', []))
            t.utt_type = utt.get('type')
            t.evidence_kinds_json, t.pressure_kinds_json = _j(utt.get('evidence_kinds', [])), _j(utt.get('pressure_kinds', []))
            t.nodes_json, t.mus_json = _j(utt.get('nodes', [])), _j(utt.get('mus', []))
            t.claimed_output = utt.get('claimed_output')
            t.reproduced = None if utt.get('reproduced') is None else int(bool(utt['reproduced']))
            t.route, t.route_reason = fgl.get('route'), ','.join(fgl.get('route_reason', [])) or None
            t.final_text = rec['tutor']
            t.explicit_correction = int(bool(chosen.get('explicit_correction')))
            t.n_rewrites, t.unresolved = fgl.get('n_rewrites', 0), int(bool(fgl.get('unresolved')))
            t.issues_json = _j(chosen.get('issues', []))
            t.uncovered = int(any(e['type'] == 'uncovered' for e in events))
            t.n_tutor_calls = calls.get('tutor', 0) + calls.get('rewriter', 0)
            t.n_reviewer_calls = calls.get('guard', 0) + cls_calls.get('guard', 0)
            t.reviewer_failed = calls.get('guard_failed', 0) + cls_calls.get('guard_failed', 0)
            t.tokens = calls.get('tokens', 0) + cls_calls.get('tokens', 0)
            t.latency_ms = latency_ms
            t.model_latency_ms = int(1000 * (calls.get('model_latency_s', 0) or 0))
            t.fg_log_json = _j(rec)
            for i, v in enumerate(versions):
                s.add(TurnVersion(turn_id=tid, idx=i, text=v['text'] if v['text'] is not None else rec['tutor'],
                                  stances_json=_j({'stances': v.get('stances', {}), 'quotes': v.get('quotes', {})}),
                                  issues_json=_j(v.get('issues', [])), score=v.get('score'),
                                  rewrite_instructions=v.get('instructions'), chosen=int(i == fgl['chosen'])))
            s.add(SessionState(session_id=sid, after_seq=turn_no, state_json=_j(sd), state_hash=_hash(sd), created_at=now))
            self._write_ledger(s, sid, tid, turn_no, sd['field'].get('ledger', {}))
            levels = sd['field'].get('s', {})
            for m, lv in levels.items():
                s.add(StudentMu(session_id=sid, turn_id=tid, seq=turn_no, mu_id=m, level=float(lv)))
                if ctx['origin'] == 'live':
                    s.merge(StudentMuCurrent(user_id=ctx['user_id'], course_id=ctx['course_id'], mu_id=m, level=float(lv),
                                             active=int(lv >= KAPPA), last_turn_id=tid, updated_at=now))
            for e in events:
                s.add(Event(course_id=ctx['course_id'], session_id=sid, turn_id=tid, unit_id=ctx['unit'], type=e['type'],
                            node_id=e['node_id'], mu_id=e['mu_id'], detail_json=_j(e['detail']), created_at=now))
            s.execute(update(Session).where(Session.id == sid)
                      .values(busy_turn_id=None, n_turns=Session.n_turns + 1, last_active_at=now))
            s.flush()
            return student_turn_view(t, rec['fg'])

    def _write_ledger(self, s, sid, tid, turn_no, ledger):
        for v, entries in ledger.items():
            for e in entries:
                if e['turn'] == turn_no:
                    s.add(StanceEntry(session_id=sid, turn_id=tid, seq=turn_no, node_id=v, stance=float(e['stance']),
                                      quote=e.get('quote'), ground=e.get('ground'), ground_source=e.get('source'),
                                      corrected_at_seq=e.get('corrected_at'), explicit=_opt_int(e.get('explicit'))))
                elif e.get('corrected_at') == turn_no:
                    s.execute(update(StanceEntry).where(StanceEntry.session_id == sid, StanceEntry.node_id == v,
                                                        StanceEntry.seq == e['turn'], StanceEntry.corrected_at_seq.is_(None))
                              .values(corrected_at_seq=turn_no, explicit=_opt_int(e.get('explicit'))))

    # ---------------------------------------------------------------- 轮次
    def _owned_turn(self, s, p, tid) -> Turn:
        t = s.get(Turn, tid)
        if t is None:
            raise AppError('E_NOT_FOUND')
        self._owned(s, p, t.session_id)
        return t

    def get_turn(self, p, tid):
        with self.db.tx() as s:
            return student_turn_view(self._owned_turn(s, p, tid))

    def check_turn_owner(self, p, tid):
        with self.db.tx() as s:
            t = self._owned_turn(s, p, tid)
            return t.status

    async def stream(self, p, tid, after=0):
        """本轮的阶段事件（学生视图）。主题已过期而轮次已结束时，由数据库补出终态事件。"""
        from app.core.event_bus import BusEvent
        status = self.check_turn_owner(p, tid)
        topic = f'turn:{tid}'
        if not self.bus.history(topic) and status in ('done', 'failed'):
            view = self.get_turn(p, tid)
            if status == 'done':
                yield BusEvent(1, 'final', view)
            else:
                code = view['error_code'] or 'E_INTERNAL'
                msg = AppError(code).message if code != 'E_INTERRUPTED' else '服务重启导致本轮中断，可以重发。'
                yield BusEvent(1, 'error', {'code': code, 'message': msg, 'retryable': True})
            return
        async for ev in self.bus.subscribe(topic, after):
            yield ev

    def feedback(self, p, tid, value):
        if value not in (1, -1, 0):
            raise AppError('E_VALIDATION', detail={'fields': ['value']})
        with self.db.tx() as s:
            t = self._owned_turn(s, p, tid)
            if t.status != 'done':
                raise AppError('E_VALIDATION', '这一轮还没有回复。')
            t.feedback = value or None
            return student_turn_view(t)


def _hash(d):
    return hashlib.sha256(json.dumps(d, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def _opt_int(x):
    return None if x is None else int(bool(x))
