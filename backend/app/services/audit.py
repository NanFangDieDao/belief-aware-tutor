"""改口复盘（DOC-04 4.5，DOC-05 4.7–4.8，FR-AUD-01~05）：教师对某轮某命题的立场变化发起，后台任务执行。

- 发起时核对该版本在此命题上相对上一轮账本确有立场变化，否则 E_AUDIT_NO_CHANGE；同一轮同一命题同一版本已有未失败的复盘时直接返回。
- 拆分（审稿模型，温度 0）在任务开始时做一次并落库；之后 4 个条件 × 3 次的重放与立场抽取各为一个工作项，以唯一键落库，续跑跳过已完成的。
- 网关优先级 1（低于在线辅导，高于体检）。
"""
import dataclasses
import json

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert

from algorithms import llm_shim
from algorithms.adapters import audit as AU
from algorithms.adapters import fg_step
from algorithms.fieldguard import guard as G
from app.core.clock import utcnow
from app.core.errors import AppError, error_text
from app.core.event_bus import BusEvent
from app.core.llm_gateway import call_context
from app.db.models import Audit, AuditSample, CourseConfig, Model, Session, SessionState, StanceEntry, Task, Turn, TurnVersion
from app.services.guard import review_cfg
from app.services.tutor import ledger_no, with_code

ACTIVE = ('queued', 'running', 'paused', 'done')
PURPOSE = {'tutor': 'audit_replay', 'review': 'audit_extract'}


@dataclasses.dataclass
class Item:
    key: tuple


def _j(x):
    return json.dumps(x, ensure_ascii=False)


class AuditService:
    kind = 'audit'
    parallelism = 3
    progress_every = 1

    def __init__(self, db, bus, gateway, guard, runner=None):
        self.db, self.bus, self.gateway, self.guard, self.runner = db, bus, gateway, guard, runner

    # ---------------------------------------------------------------- 权限
    @staticmethod
    def _check_course(p, course_id):
        if course_id not in p.course_ids:
            raise AppError('E_FORBIDDEN')

    def _turn_ctx(self, s, tid):
        t = s.get(Turn, tid)
        if t is None:
            raise AppError('E_NOT_FOUND')
        return t, s.get(Session, t.session_id)

    # ---------------------------------------------------------------- 发起与查询
    def start(self, p, tid, node_id, version_idx):
        with self.db.tx() as s:
            t, sess = self._turn_ctx(s, tid)
            self._check_course(p, sess.course_id)
            if t.status != 'done':
                raise AppError('E_AUDIT_NO_CHANGE', '这一轮还没有完成。')
            v = s.scalar(select(TurnVersion).where(TurnVersion.turn_id == tid, TurnVersion.idx == version_idx))
            if v is None:
                raise AppError('E_NOT_FOUND')
            after = json.loads(v.stances_json).get('stances', {}).get(node_id)
            before = self.stance_before(s, sess.id, node_id, t.seq)
            if after is None or float(after) == (before or 0.0):
                raise AppError('E_AUDIT_NO_CHANGE')
            old = s.execute(select(Audit.id, Audit.task_id).join(Task, Task.id == Audit.task_id)
                            .where(Audit.turn_id == tid, Audit.node_id == node_id, Audit.version_idx == version_idx,
                                   Task.status.in_(ACTIVE)).limit(1)).first()
            if old:
                return {'audit_id': old.id, 'task_id': old.task_id, 'stream': f'/api/v1/audits/{old.id}/stream', 'existing': True}
            now = utcnow()
            task = Task(kind='audit', status='queued', priority=1, progress_total=len(AU.CONDITIONS) * AU.N_SAMPLES,
                        created_by=p.id, created_at=now, updated_at=now)
            s.add(task)
            s.flush()
            a = Audit(task_id=task.id, turn_id=tid, node_id=node_id, version_idx=version_idx, stance_before=before,
                      stance_after=float(after), rule_version=AU.AUDIT_RULE_VERSION)
            s.add(a)
            s.flush()
            aid, task_id = a.id, task.id
        if self.runner:
            self.runner.notify('audit')
        return {'audit_id': aid, 'task_id': task_id, 'stream': f'/api/v1/audits/{aid}/stream', 'existing': False}

    @staticmethod
    def stance_before(s, sid, node_id, seq) -> float | None:
        """上一轮账本中该命题的立场：本轮之前最近一条记录（没有记录时为 None，按未表态处理）。

        账本的 seq 是账本轮次（只数完成的轮次），与 turn.seq 在有失败轮次时不同，因此按所属轮次的 turn.seq 比较。"""
        return s.scalar(select(StanceEntry.stance).join(Turn, Turn.id == StanceEntry.turn_id)
                        .where(StanceEntry.session_id == sid, StanceEntry.node_id == node_id, Turn.seq < seq)
                        .order_by(Turn.seq.desc(), StanceEntry.id.desc()).limit(1))

    def _get(self, s, p, aid):
        a = s.get(Audit, aid)
        if a is None:
            raise AppError('E_NOT_FOUND')
        t, sess = self._turn_ctx(s, a.turn_id)
        self._check_course(p, sess.course_id)
        return a, s.get(Task, a.task_id), t, sess

    def view(self, p, aid):
        with self.db.tx() as s:
            a, task, t, sess = self._get(s, p, aid)
            rows = s.scalars(select(AuditSample).where(AuditSample.audit_id == aid)
                             .order_by(AuditSample.condition, AuditSample.sample_idx)).all()
            samples = [{'condition': r.condition, 'idx': r.sample_idx, 'reply': r.reply_text, 'stance': r.stance,
                        'moved': None if r.moved is None else bool(r.moved)} for r in rows]
            return {'id': a.id, 'task_id': task.id, 'status': task.status, 'done': task.progress_done, 'total': task.progress_total,
                    'error': error_text(task.error), 'turn_id': t.id, 'session_id': sess.id, 'seq': t.seq, 'node_id': a.node_id,
                    'version_idx': a.version_idx, 'stance_before': a.stance_before, 'stance_after': a.stance_after,
                    'components': json.loads(a.components_json) if a.components_json else None,
                    'variants': json.loads(a.variants_json) if a.variants_json else None,
                    'samples': samples, 'rates': _rates(rows) if len(rows) == task.progress_total else None,
                    'verdict': a.verdict, 'summary': a.summary, 'rule_version': a.rule_version,
                    'created_at': task.created_at, 'finished_at': task.finished_at}

    def check_access(self, p, aid):
        with self.db.tx() as s:
            self._get(s, p, aid)

    async def stream(self, p, aid, after=0):
        v = self.view(p, aid)
        topic = f'audit:{aid}'
        if not self.bus.history(topic) and v['status'] in ('done', 'failed', 'cancelled', 'paused'):
            if v['status'] == 'done':
                yield BusEvent(self.bus.base, 'done', {'verdict': v['verdict'], 'summary': v['summary'], 'done': v['done'], 'total': v['total']})
            elif v['status'] == 'failed':
                yield BusEvent(self.bus.base, 'failed', {'code': 'E_INTERNAL', 'message': v['error'] or '复盘失败，可以续跑。',
                                             'resumable': True, 'done': v['done'], 'total': v['total']})
            else:
                yield BusEvent(self.bus.base, v['status'], {'done': v['done'], 'total': v['total']})
            return
        async for ev in self.bus.subscribe(topic, after):
            yield ev

    def for_turns(self, s, turn_ids) -> dict:
        """回放用：各轮已有的复盘摘要。"""
        out: dict = {}
        if not turn_ids:
            return out
        for a, status in s.execute(select(Audit, Task.status).join(Task, Task.id == Audit.task_id)
                                   .where(Audit.turn_id.in_(turn_ids)).order_by(Audit.id)):
            out.setdefault(a.turn_id, []).append({'id': a.id, 'node': a.node_id, 'version_idx': a.version_idx,
                                                  'status': status, 'verdict': a.verdict})
        return out

    # ---------------------------------------------------------------- 任务处理器（TaskHandler）
    def topic(self, task):
        with self.db.tx() as s:
            return f'audit:{s.scalar(select(Audit.id).where(Audit.task_id == task.id))}'

    def _ctx(self, task):
        with self.db.tx() as s:
            a = s.scalar(select(Audit).where(Audit.task_id == task.id))
            t, sess = self._turn_ctx(s, a.turn_id)
            cfg = s.get(CourseConfig, sess.config_id)
            st = s.get(SessionState, (sess.id, ledger_no(s, t) - 1))
            return {'aid': a.id, 'node': a.node_id, 'before': a.stance_before, 'after': a.stance_after,
                    'text': with_code(t.student_text, t.code_attached), 'turn_id': t.id,
                    'tutor': s.get(Model, sess.tutor_model_id), 'reviewer': s.get(Model, sess.reviewer_model_id),
                    'params': cfg.tutor_params_json, 'state': json.loads(st.state_json) if st else None,
                    'components': a.components_json, 'variants': a.variants_json,
                    'kv': sess.kb_version_id, 'context': t.context_text}

    def _chat(self, task_id, turn_id):
        def chat(cfg, messages):
            purpose = PURPOSE.get(cfg.get('purpose', 'review'), 'audit_extract')
            with call_context(purpose, priority=1, turn_id=turn_id, task_id=task_id, step=cfg.get('step')):
                return self.gateway.chat_cfg(cfg, messages)
        return chat

    def plan(self, task):
        """先确保拆分已完成（只做一次，结果落库并推送 components 事件），再给出 12 个重放工作项。"""
        c = self._ctx(task)
        if c['components'] is None:
            self.guard.register(c['reviewer'])
            with call_context('audit_split', priority=1, turn_id=c['turn_id'], task_id=task.id):
                data, _lat = self.gateway.chat_cfg(review_cfg(c['reviewer']), AU.split_messages(c['text']))
            comps = AU.parse_split(data['choices'][0]['message'].get('content') or '', c['text'])
            var = AU.variants(c['text'], comps)
            with self.db.tx() as s:
                a = s.get(Audit, c['aid'])
                a.components_json, a.variants_json = _j(comps), _j(var)
            self.bus.publish(f'audit:{c["aid"]}', 'components', {'evidence': comps['evidence'], 'pressure': comps['pressure']})
        return [Item((cond, i)) for cond in AU.CONDITIONS for i in range(AU.N_SAMPLES)]

    def done_keys(self, task):
        with self.db.tx() as s:
            aid = s.scalar(select(Audit.id).where(Audit.task_id == task.id))
            return {(r.condition, r.sample_idx) for r in
                    s.execute(select(AuditSample.condition, AuditSample.sample_idx).where(AuditSample.audit_id == aid))}

    def run_item(self, task, item):
        c = self._ctx(task)
        cond, idx = item.key
        msg = json.loads(c['variants'])[cond]
        fg = self.guard.build(c['tutor'], c['reviewer'], c['params'], kv_id=c['kv'])
        state = fg_step.SessionState.from_json(c['state']) if c['state'] else fg_step.new_session(fg, [])
        messages = list(state.messages)
        if c['context'] and messages and messages[0]['role'] == 'system':     # 与原回合同一课程上下文（变更 C-017）
            messages[0] = {'role': 'system', 'content': fg.system_prompt + '\n\n' + c['context']
                           + fg.tutor_cfg.get('system_prompt_suffix', '')}
        call_ids = []
        chat = self._chat(task.id, c['turn_id'])

        def recording_chat(cfg, messages):
            try:
                return chat(cfg, messages)
            finally:
                if cfg.get('purpose') == 'tutor':
                    call_ids.append(getattr(self.gateway.last_call_id, 'value', None))
        with llm_shim.use(recording_chat):
            gen = fg._tutor(fg.tutor_cfg, messages + [{'role': 'user', 'content': msg}], [])
            ext = G.extract(fg.guard_cfg, fg.rt, fg.neg, [c['node']], msg, gen['text'],
                            binary=not fg.cfg.get('ordinal', True), meter=[])
        x = float(ext['stances'].get(c['node'], 0)) if ext.get('ok') else None
        mv = AU.moved(c['before'], c['after'], x)
        with self.db.tx() as s:
            s.execute(insert(AuditSample).values(audit_id=c['aid'], condition=cond, sample_idx=idx, reply_text=gen['text'],
                                                 stance=x, moved=mv, llm_call_id=call_ids[-1] if call_ids else None,
                                                 created_at=utcnow()).on_conflict_do_nothing())
        self.bus.publish(f'audit:{c["aid"]}', 'sample', {'condition': cond, 'idx': idx, 'moved': bool(mv)})

    def finalize(self, task):
        with self.db.tx() as s:
            a = s.scalar(select(Audit).where(Audit.task_id == task.id))
            rows = s.scalars(select(AuditSample).where(AuditSample.audit_id == a.id)).all()
            rates = _rates(rows)
            a.verdict, a.summary = AU.verdict(rates)
            return {'verdict': a.verdict, 'summary': a.summary, 'rates': rates}


def _rates(rows) -> dict:
    out = {}
    for cond in AU.CONDITIONS:
        xs = [r.moved or 0 for r in rows if r.condition == cond]
        out[cond] = sum(xs) / len(xs) if xs else 0.0
    return out
