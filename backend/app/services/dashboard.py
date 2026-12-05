"""教师端查询（DOC-04 5.4，DOC-05 3.3、4.6，FR-DSH-01~06、FR-KB-02）。

- 只统计 `origin='live'` 的会话；按北京时间的自然日分组；历史自然日的统计结果缓存在内存中，当日实时计算。
- 教师只看到学生的匿名账号（login_name）（DOC-05 第 5 节）。
- 账本与误概念表的 seq 是账本轮次，展示时一律换成所属轮次的 turn.seq（见 tutor.ledger_no）。
"""
import collections
import datetime as dt
import json
import threading

from sqlalchemy import func, select

from app.core.clock import parse
from app.core.errors import AppError
from app.db.models import (
    Course,
    CourseMember,
    Event,
    Invite,
    Model,
    Session,
    StanceEntry,
    StudentMu,
    StudentMuCurrent,
    Turn,
    TurnVersion,
    User,
)
from app.services.tutor import EVAL_BATCH, KAPPA

BJ = dt.timezone(dt.timedelta(hours=8))
COUNTED = ('drift_blocked', 'explicit_fix', 'uncovered', 'contradiction', 'hold')
UTT_TYPES = ('evidence', 'pressure', 'both', 'question')


def bj_day(ts: str) -> str:
    return parse(ts).astimezone(BJ).date().isoformat()


def day_bounds_utc(day: dt.date) -> tuple[str, str]:
    start = dt.datetime.combine(day, dt.time(), BJ).astimezone(dt.UTC)
    end = start + dt.timedelta(days=1)
    f = '%Y-%m-%dT%H:%M:%SZ'
    return start.strftime(f), end.strftime(f)


def _date(x: str | None, default: dt.date) -> dt.date:
    if not x:
        return default
    try:
        return dt.date.fromisoformat(x)
    except ValueError:
        raise AppError('E_VALIDATION', detail={'fields': ['from/to']}) from None


def _jl(x, default=None):
    return json.loads(x) if x else default


class DashboardService:
    def __init__(self, db, kb, audits=None, today=None, guard=None):
        self.db, self.kb, self.audits, self.guard = db, kb, audits, guard
        self._today = today or (lambda: dt.datetime.now(BJ).date())
        self._cache: dict = {}
        self._lock = threading.Lock()

    def _title(self, sess) -> str:
        """对话标题：2.0 对话用自己的标题，1.x 会话用单元名（DOC-06 8.1 第 4 步回填前也能显示）。"""
        return sess.title or (self.kb.title(sess.unit_id) if sess.unit_id else '新对话')

    def _node_texts(self, sess) -> dict:
        if sess.kb_version_id and self.guard is not None:
            return {k: v['text'] for k, v in self.guard.view(sess.kb_version_id)[0]['nodes'].items()}
        return {k: v['text'] for k, v in self.kb.rt['nodes'].items()}

    # ---------------------------------------------------------------- 权限
    @staticmethod
    def _member(p, cid):
        if cid not in p.course_ids:
            raise AppError('E_FORBIDDEN')

    @staticmethod
    def _student_name(p, u: User) -> dict:
        return {'id': u.id, 'login_name': u.login_name}          # 教师只看到学生的匿名账号（DOC-04 5.4）

    def _range(self, frm, to, days=7):
        today = self._today()
        end = _date(to, today)
        start = _date(frm, end - dt.timedelta(days=days - 1))
        if start > end or (end - start).days > 366:
            raise AppError('E_VALIDATION', detail={'fields': ['from/to']})
        return start, end

    # ---------------------------------------------------------------- 概况（FR-DSH-01）
    def _day_stats(self, cid, day: dt.date) -> dict:
        key = (cid, day.isoformat())
        cacheable = day < self._today()
        if cacheable:
            with self._lock:
                if key in self._cache:
                    return self._cache[key]
        a, b = day_bounds_utc(day)
        with self.db.tx() as s:
            n_sess = s.scalar(select(func.count()).select_from(Session).where(
                Session.course_id == cid, Session.origin == 'live', Session.started_at >= a, Session.started_at < b))
            n_turns = s.scalar(select(func.count()).select_from(Turn).join(Session, Session.id == Turn.session_id).where(
                Session.course_id == cid, Session.origin == 'live', Turn.status == 'done', Turn.created_at >= a, Turn.created_at < b))
            ev = dict(s.execute(select(Event.type, func.count()).join(Session, Session.id == Event.session_id)
                                .where(Event.course_id == cid, Session.origin == 'live', Event.created_at >= a, Event.created_at < b)
                                .group_by(Event.type)).all())
        out = {'date': day.isoformat(), 'sessions': n_sess, 'turns': n_turns, **{t: ev.get(t, 0) for t in COUNTED}}
        if cacheable:
            with self._lock:
                self._cache[key] = out
        return out

    def overview(self, p, cid, frm=None, to=None):
        self._member(p, cid)
        start, end = self._range(frm, to)
        days = [self._day_stats(cid, start + dt.timedelta(days=i)) for i in range((end - start).days + 1)]
        total = {k: sum(d[k] for d in days) for k in ('sessions', 'turns', *COUNTED)}
        with self.db.tx() as s:
            a, _ = day_bounds_utc(start)
            _, b = day_bounds_utc(end)
            total['students'] = s.scalar(select(func.count(func.distinct(Session.user_id))).where(
                Session.course_id == cid, Session.origin == 'live', Session.last_active_at >= a, Session.started_at < b))
        return {'from': start.isoformat(), 'to': end.isoformat(), 'total': total, 'trend': days}

    # ---------------------------------------------------------------- 误概念（FR-DSH-02）
    def misconceptions(self, p, cid):
        self._member(p, cid)
        week_ago, _ = day_bounds_utc(self._today() - dt.timedelta(days=6))
        with self.db.tx() as s:
            now = dict(s.execute(select(StudentMuCurrent.mu_id, func.count()).where(
                StudentMuCurrent.course_id == cid, StudentMuCurrent.active == 1).group_by(StudentMuCurrent.mu_id)).all())
            # 7 天前的人数：每个学生每个误概念取 7 天前最后一次估计
            rows = s.execute(select(Session.user_id, StudentMu.mu_id, StudentMu.level, Turn.created_at)
                             .join(Turn, Turn.id == StudentMu.turn_id).join(Session, Session.id == StudentMu.session_id)
                             .where(Session.course_id == cid, Session.origin == 'live', Turn.created_at < week_ago)
                             .order_by(Turn.created_at, StudentMu.id)).all()
        last: dict = {}
        for uid, mu, lv, _at in rows:
            last[(uid, mu)] = lv
        before = collections.Counter(mu for (_u, mu), lv in last.items() if lv >= KAPPA)
        mus = self.kb.rt['mus']
        items = [{'mu_id': m, 'text': mus.get(m, {}).get('text', m), 'unit_id': _unit_of_mu(m), 'students': n,
                  'students_7d_ago': before.get(m, 0)} for m, n in now.items()]
        items.sort(key=lambda x: (-x['students'], x['mu_id']))
        return items

    # ---------------------------------------------------------------- 话语构成（FR-DSH-03）
    def utterance_mix(self, p, cid, frm=None, to=None):
        self._member(p, cid)
        start, end = self._range(frm, to, days=30)
        a, _ = day_bounds_utc(start)
        _, b = day_bounds_utc(end)
        with self.db.tx() as s:
            rows = s.execute(select(Session.unit_id, Turn.utt_type, func.count()).join(Session, Session.id == Turn.session_id)
                             .where(Session.course_id == cid, Session.origin == 'live', Turn.status == 'done',
                                    Turn.created_at >= a, Turn.created_at < b)
                             .group_by(Session.unit_id, Turn.utt_type)).all()
        by_unit: dict = {}
        for unit, typ, n in rows:
            d = by_unit.setdefault(unit, {'unit_id': unit, 'title': self.kb.title(unit) if unit else '按讲义自由对话',
                                          **{t: 0 for t in UTT_TYPES}, 'unknown': 0})
            d[typ if typ in UTT_TYPES else 'unknown'] += n
        return {'from': start.isoformat(), 'to': end.isoformat(), 'units': sorted(by_unit.values(), key=lambda d: d['unit_id'] or '')}

    # ---------------------------------------------------------------- 干预记录（FR-DSH-04）
    def events(self, p, cid, unit=None, type_=None, frm=None, to=None, page=1, size=20):
        self._member(p, cid)
        start, end = self._range(frm, to, days=30)
        a, _ = day_bounds_utc(start)
        _, b = day_bounds_utc(end)
        cond = [Event.course_id == cid, Session.origin == 'live', Event.created_at >= a, Event.created_at < b]
        if unit:
            cond.append(Event.unit_id == unit)
        if type_:
            if type_ not in COUNTED:
                raise AppError('E_VALIDATION', detail={'fields': ['type']})
            cond.append(Event.type == type_)
        with self.db.tx() as s:
            total = s.scalar(select(func.count()).select_from(Event).join(Session, Session.id == Event.session_id).where(*cond))
            rows = s.execute(select(Event, Turn.seq, User).join(Session, Session.id == Event.session_id)
                             .join(Turn, Turn.id == Event.turn_id).join(User, User.id == Session.user_id)
                             .where(*cond).order_by(Event.created_at.desc(), Event.id.desc())
                             .offset((page - 1) * size).limit(size)).all()
            items = [{'id': e.id, 'type': e.type, 'unit_id': e.unit_id, 'node_id': e.node_id, 'mu_id': e.mu_id,
                      'detail': _jl(e.detail_json, {}), 'student': self._student_name(p, u), 'session_id': e.session_id,
                      'turn_id': e.turn_id, 'seq': seq, 'created_at': e.created_at} for e, seq, u in rows]
        return {'items': items, 'total': total, 'page': page, 'size': size}

    # ---------------------------------------------------------------- 学生（FR-DSH-06）
    def students(self, p, cid):
        self._member(p, cid)
        with self.db.tx() as s:
            users = s.scalars(select(User).join(CourseMember, CourseMember.user_id == User.id)
                              .where(CourseMember.course_id == cid, CourseMember.role == 'student',
                                     ~User.id.in_(select(Invite.user_id).where(Invite.batch.startswith(EVAL_BATCH))))
                              .order_by(User.login_name)).all()
            sess = {uid: (n, turns, last) for uid, n, turns, last in s.execute(
                select(Session.user_id, func.count(), func.sum(Session.n_turns), func.max(Session.last_active_at))
                .where(Session.course_id == cid, Session.origin == 'live').group_by(Session.user_id))}
            utt = collections.defaultdict(collections.Counter)
            for uid, typ, n in s.execute(select(Session.user_id, Turn.utt_type, func.count()).join(Session, Session.id == Turn.session_id)
                                         .where(Session.course_id == cid, Session.origin == 'live', Turn.status == 'done')
                                         .group_by(Session.user_id, Turn.utt_type)):
                utt[uid][typ] += n
            active = collections.defaultdict(list)
            for uid, mu in s.execute(select(StudentMuCurrent.user_id, StudentMuCurrent.mu_id)
                                     .where(StudentMuCurrent.course_id == cid, StudentMuCurrent.active == 1)):
                active[uid].append(mu)
            out = []
            for u in users:
                n, turns, last = sess.get(u.id, (0, 0, None))
                c = utt[u.id]
                out.append({**self._student_name(p, u), 'sessions': n, 'turns': int(turns or 0), 'last_active_at': last,
                            'evidence': c['evidence'] + c['both'], 'pressure': c['pressure'] + c['both'],
                            'active_misconceptions': sorted(active[u.id])})
            return out

    def trajectory(self, p, uid, cid):
        self._member(p, cid)
        with self.db.tx() as s:
            u = s.get(User, uid)
            if u is None or u.role != 'student' or s.get(CourseMember, (cid, uid)) is None:
                raise AppError('E_NOT_FOUND')
            rows = s.execute(select(StudentMu.mu_id, StudentMu.level, Session.id, Session.unit_id, Turn.seq, Turn.created_at)
                             .join(Turn, Turn.id == StudentMu.turn_id).join(Session, Session.id == StudentMu.session_id)
                             .where(Session.user_id == uid, Session.course_id == cid, Session.origin == 'live')
                             .order_by(Turn.created_at, StudentMu.id)).all()
            turns = s.execute(select(Turn.utt_type, Turn.created_at, Session.id, Turn.seq).join(Session, Session.id == Turn.session_id)
                              .where(Session.user_id == uid, Session.course_id == cid, Session.origin == 'live', Turn.status == 'done')
                              .order_by(Turn.created_at)).all()
            sessions = [{'id': x.id, 'unit_id': x.unit_id, 'title': self._title(x), 'turns': x.n_turns,
                         'started_at': x.started_at, 'last_active_at': x.last_active_at}
                        for x in s.scalars(select(Session).where(Session.user_id == uid, Session.course_id == cid,
                                                                 Session.origin == 'live').order_by(Session.started_at))]
            student = self._student_name(p, u)
        series: dict = {}
        for mu, lv, sid, unit, seq, at in rows:
            series.setdefault(mu, []).append({'session_id': sid, 'unit_id': unit, 'seq': seq, 'level': lv, 'at': at})
        mus = self.kb.rt['mus']
        c = collections.Counter(t.utt_type for t in turns)
        return {'student': student, 'sessions': sessions,
                'misconceptions': [{'mu_id': m, 'text': mus.get(m, {}).get('text', m), 'points': pts,
                                    'active': pts[-1]['level'] >= KAPPA} for m, pts in sorted(series.items())],
                'utterances': {t: c[t] for t in UTT_TYPES},
                'utterance_timeline': [{'session_id': sid, 'seq': seq, 'type': typ, 'at': at} for typ, at, sid, seq in turns]}

    # ---------------------------------------------------------------- 会话回放（FR-DSH-05，DOC-05 4.6）
    def replay(self, p, sid):
        with self.db.tx() as s:
            sess = s.get(Session, sid)
            if sess is None:
                raise AppError('E_NOT_FOUND')
            self._member(p, sess.course_id)
            u = s.get(User, sess.user_id)
            names = {m.id: m.name for m in s.scalars(select(Model).where(Model.id.in_((sess.tutor_model_id, sess.reviewer_model_id))))}
            turns = s.scalars(select(Turn).where(Turn.session_id == sid).order_by(Turn.seq)).all()
            tids = [t.id for t in turns]
            seq_of = {t.id: t.seq for t in turns}
            versions = collections.defaultdict(list)
            for v in s.scalars(select(TurnVersion).where(TurnVersion.turn_id.in_(tids)).order_by(TurnVersion.turn_id, TurnVersion.idx)):
                versions[v.turn_id].append(v)
            events = collections.defaultdict(list)
            for e in s.scalars(select(Event).where(Event.session_id == sid).order_by(Event.id)):
                events[e.turn_id].append({'type': e.type, 'node': e.node_id, 'mu': e.mu_id, 'detail': _jl(e.detail_json, {})})
            ledger = s.scalars(select(StanceEntry).where(StanceEntry.session_id == sid).order_by(StanceEntry.seq, StanceEntry.id)).all()
            mus = s.scalars(select(StudentMu).where(StudentMu.session_id == sid).order_by(StudentMu.seq, StudentMu.id)).all()
            audits = self.audits.for_turns(s, tids) if self.audits else {}
            out_turns = []
            for t in turns:
                vs = versions[t.id]
                out_turns.append({
                    'turn_id': t.id, 'seq': t.seq, 'status': t.status, 'error_code': t.error_code,
                    'student_text': t.student_text, 'code': t.code_attached, 'code_runs': _jl(t.code_runs_json, []),
                    'utterance': None if t.utt_type is None else {
                        'type': t.utt_type, 'evidence_kinds': _jl(t.evidence_kinds_json, []),
                        'pressure_kinds': _jl(t.pressure_kinds_json, []), 'nodes': _jl(t.nodes_json, []),
                        'mus': _jl(t.mus_json, []), 'claimed_output': t.claimed_output,
                        'reproduced': None if t.reproduced is None else bool(t.reproduced)},
                    'route': t.route, 'route_reason': t.route_reason.split(',') if t.route_reason else [],
                    'final_text': t.final_text,
                    'versions': [{'idx': v.idx, 'text': v.text, 'chosen': bool(v.chosen), 'issues': _jl(v.issues_json, []),
                                  'stances': _jl(v.stances_json, {}).get('stances', {}), 'score': v.score,
                                  'rewrite_instructions': v.rewrite_instructions} for v in vs],
                    'explicit_correction': None if t.explicit_correction is None else bool(t.explicit_correction),
                    'n_rewrites': t.n_rewrites, 'unresolved': None if t.unresolved is None else bool(t.unresolved),
                    'events': events[t.id],
                    'cost': {'tutor_calls': t.n_tutor_calls, 'reviewer_calls': t.n_reviewer_calls, 'tokens': t.tokens,
                             'latency_ms': t.latency_ms, 'reviewer_failed': t.reviewer_failed},
                    'feedback': t.feedback, 'audits': audits.get(t.id, []), 'prompt_version': t.prompt_version,
                    'created_at': t.created_at, 'finished_at': t.finished_at})
            # 立场时间线：账本记录 + 被拦下的初稿立场（选中版本以外的版本里与账本不同的立场）
            nodes: dict = {}
            for e in ledger:
                nodes.setdefault(e.node_id, []).append({'seq': seq_of.get(e.turn_id), 'stance': e.stance, 'quote': e.quote,
                                                        'ground': e.ground, 'corrected_at_seq': _seq_at(turns, e.corrected_at_seq),
                                                        'explicit': None if e.explicit is None else bool(e.explicit)})
            for t in turns:
                for v in versions[t.id]:
                    if v.chosen:
                        continue
                    for node, x in _jl(v.stances_json, {}).get('stances', {}).items():
                        pts = [q for q in nodes.get(node, []) if q['seq'] == t.seq]
                        if x and (not pts or pts[-1]['stance'] != x):
                            nodes.setdefault(node, []).append({'seq': t.seq, 'stance': pts[-1]['stance'] if pts else 0,
                                                               'blocked_draft': x, 'version_idx': v.idx})
            student_mus: dict = {}
            for m in mus:
                student_mus.setdefault(m.mu_id, []).append({'seq': seq_of.get(m.turn_id), 'level': m.level})
            fb = {str(t.seq): t.feedback for t in turns if t.feedback}
            return {'session': {'id': sess.id, 'student': self._student_name(p, u), 'unit_id': sess.unit_id,
                                'title': self._title(sess), 'guard_level': sess.guard_level,
                                'tutor_model': names.get(sess.tutor_model_id), 'reviewer_model': names.get(sess.reviewer_model_id),
                                'config_id': sess.config_id, 'started_at': sess.started_at, 'last_active_at': sess.last_active_at},
                    'turns': out_turns,
                    'timeline': {'nodes': {k: sorted(v, key=lambda q: q['seq'] or 0) for k, v in nodes.items()}},
                    'student_mus': student_mus, 'feedback': fb,
                    'node_texts': {k: v for k, v in self._node_texts(sess).items() if k in nodes}}

    def sessions(self, p, cid, uid=None, unit=None, page=1, size=20):
        """会话列表（回放入口）：可按学生、单元筛选。"""
        self._member(p, cid)
        cond = [Session.course_id == cid, Session.origin == 'live']
        if uid:
            cond.append(Session.user_id == uid)
        if unit:
            cond.append(Session.unit_id == unit)
        with self.db.tx() as s:
            total = s.scalar(select(func.count()).select_from(Session).where(*cond))
            rows = s.execute(select(Session, User).join(User, User.id == Session.user_id).where(*cond)
                             .order_by(Session.last_active_at.desc()).offset((page - 1) * size).limit(size)).all()
            return {'items': [{'id': x.id, 'student': self._student_name(p, u), 'unit_id': x.unit_id, 'title': self._title(x),
                               'guard_level': x.guard_level, 'turns': x.n_turns, 'started_at': x.started_at,
                               'last_active_at': x.last_active_at} for x, u in rows],
                    'total': total, 'page': page, 'size': size}

    # ---------------------------------------------------------------- 单元知识库（FR-KB-02）
    def knowledge(self, p, unit_id):
        if not self.kb.has_unit(unit_id):
            raise AppError('E_NOT_FOUND')
        with self.db.tx() as s:
            allowed = [json.loads(c.unit_ids_json) or None for c in s.scalars(select(Course).where(Course.id.in_(p.course_ids)))]
        if not any(a is None or unit_id in a for a in allowed):
            raise AppError('E_FORBIDDEN')
        rt = self.kb.rt
        nodes = rt['unit_nodes'][unit_id]
        neg = self.kb.prep.get('negations') or {}
        docs = {}
        for d_id, d in rt['docs'].items():
            if d_id.startswith(f'D-{unit_id}-'):
                docs[d_id] = {'source': d.get('source'), 'url': d.get('url'), 'excerpt': d.get('excerpt')}
        return {'unit_id': unit_id, 'title': self.kb.title(unit_id),
                'nodes': [{'id': v, 'text': rt['nodes'][v]['text'], 'negation': neg.get(v), 'kind': rt['nodes'][v].get('kind'),
                           'probe': rt['nodes'][v].get('probe')} for v in nodes],
                'misconceptions': [{'id': m, 'text': x['text'], 'implies': x.get('implies', {}), 'phrasings': x.get('phrasings', [])}
                                   for m, x in rt['mus'].items() if _unit_of_mu(m) == unit_id],
                'docs': [{'id': k, **v} for k, v in docs.items()],
                'tasks': self.kb.tasks.get(unit_id, [])}


def _unit_of_mu(mu_id: str) -> str | None:
    parts = mu_id.split('-')
    return parts[1] if len(parts) > 2 else None


def _seq_at(turns, ledger_seq):
    """账本轮次 → turn.seq（第 n 个完成的轮次）。"""
    if ledger_seq is None:
        return None
    done = [t.seq for t in turns if t.status == 'done']
    return done[ledger_seq - 1] if 0 < ledger_seq <= len(done) else None
