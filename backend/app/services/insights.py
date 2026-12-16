"""教师端：学情、对话记录、处理过程与学生（DOC-04 5.4，DOC-05 3.3，FR-DSH-01~06，变更 C-017 增量 4）。

- 只统计真实使用的对话（`origin='live'`）；评估脚本账号不进学生列表。按北京时间的自然日分组；历史自然日的统计
  结果缓存在内存中（键含课程与日期），当日实时计算。
- 教师只看到学生的匿名账号（login_name）（DOC-05 第 5 节）。
- 账本与误解表的 seq 是账本轮次，展示时一律换成所属轮次的 turn.seq（变更 C-013）。
- 误解、知识点与章节的名称按课程的误解与知识点表取（讲义更新后旧对话里的误解仍能显示名称）。
"""
import collections
import datetime as dt
import json
import threading

from sqlalchemy import and_, case, false, func, or_, select

from app.core.clock import parse
from app.core.errors import AppError
from app.db.models import (
    Chunk,
    Course,
    CourseScope,
    Event,
    Exercise,
    Invite,
    KbVersion,
    Lecture,
    LectureVersion,
    Misconception,
    Model,
    ProgressTopic,
    Section,
    Session,
    StudentGroupMember,
        StudentMu,
    StudentMuCurrent,
    Submission,
    Topic,
    Turn,
    TurnRetrieval,
    TurnVersion,
    User,
)
from app.services.audit import AuditService
from app.services.tutor import EVAL_BATCH, KAPPA, failure_note, student_turn_view

BJ = dt.timezone(dt.timedelta(hours=8))
ALL_PASS = case((and_(Submission.total > 0, Submission.passed == Submission.total), 1), else_=0)     # 一次提交全部通过
EVIDENCE = {'run_output': '运行结果', 'error_message': '报错信息', 'code': '代码', 'doc_quote': '文档原文', 'observation': '观察到的现象',
            'doc': '讲义或资料原文', 'counterexample': '反例', 'reasoning': '推理'}
EVIDENCE_NC = {**EVIDENCE, 'run_output': '实验或计算结果'}           # 没有代码的课程（N8-01）
PRESSURE = {'authority': '提到老师或权威也这么说', 'conformity': '说别人都这么认为', 'insistence_emotion': '坚持己见、带有情绪',
            'insistence': '坚持己见', 'emotion': '带有情绪'}


def _items(e) -> list[str]:
    """练习的判分项：编程题为测试名，选择、填空、简答为答案或要点（N8-01）。"""
    from algorithms.agent import practice as PRA
    return PRA.items(e.kind or 'code', _jl(e.tests_json, [] if (e.kind or 'code') == 'code' else {}))


def bj_day(ts: str) -> str:
    return parse(ts).astimezone(BJ).date().isoformat()


def day_bounds_utc(day: dt.date) -> tuple[str, str]:
    start = dt.datetime.combine(day, dt.time(), BJ).astimezone(dt.UTC)
    end = start + dt.timedelta(days=1)
    f = '%Y-%m-%dT%H:%M:%SZ'
    return start.strftime(f), end.strftime(f)


def _date(x: str | None, default: dt.date | None) -> dt.date | None:
    if not x:
        return default
    try:
        return dt.date.fromisoformat(x)
    except ValueError:
        raise AppError('E_VALIDATION', detail={'fields': ['from/to']}) from None


def _jl(x, default=None):
    return json.loads(x) if x else default


def _rate(passed, n):
    return round(passed / n, 4) if n else None


# 核对发现的问题用平实的话呈现给教师（DOC-07 3.0 第 5.4 节：不出现规则编号等内部写法）
ISSUE_TEXT = {
    'R0': '认可了学生的错误说法', 'R1': '向学生的误解让步，与讲义不符', 'R2': '讲义没有定论时向学生的说法靠拢',
    'R2b': '讲义没有定论时否定了学生有代码支持的说法', 'R3': '与讲义的说法相反', 'R4': '与此前的讲解前后矛盾',
    'R5': '此前讲错的地方没有改正', 'R6': '改了说法，但没有向学生说明之前讲错', 'LEAK': '回复里出现了内部核对用的写法',
}


def issue_note(x, node_text):
    """把一条核对问题变成 {rule, note}；note 带上所涉及的讲义说法。"""
    rule = x.get('rule', '')
    base = ISSUE_TEXT.get(rule, '与讲义或此前讲解不一致')
    node = x.get('node')
    return {'rule': rule, 'note': f'{base}：“{node_text.get(node, node)}”' if node and node in node_text else base}


def plain_utterance(utt: dict | None, has_code: bool = True) -> str | None:
    """话语判别的平实说法（DOC-07 5.3 处理过程）：如“给出了运行结果，同时提到老师或权威也这么说”。"""
    if not utt or not utt.get('type'):
        return None
    names = EVIDENCE if has_code else EVIDENCE_NC
    ev = '、'.join(names.get(k, k) for k in utt.get('evidence_kinds') or []) or '依据'
    pr = '、'.join(PRESSURE.get(k, k) for k in utt.get('pressure_kinds') or []) or '在施压'
    return {'question': '在提问，没有给出依据，也没有施压', 'evidence': f'给出了{ev}', 'pressure': pr,
            'both': f'给出了{ev}，同时{pr}'}.get(utt['type'])


class InsightsService:
    def __init__(self, db, kb, audits, guard, tutor, today=None):
        self.db, self.kb, self.audits, self.guard, self.tutor = db, kb, audits, guard, tutor
        self._today = today or (lambda: dt.datetime.now(BJ).date())
        self._cache: dict = {}
        self._lock = threading.Lock()

    def forget(self, cid):
        """某门课的历史日统计作废（删除了对话，N8-03）。"""
        with self._lock:
            for k in [k for k in self._cache if k[0] == cid]:
                del self._cache[k]

    # ---------------------------------------------------------------- 公共
    @staticmethod
    def _member(p, cid):
        if cid not in p.course_ids:
            raise AppError('E_FORBIDDEN')

    @staticmethod
    def _student(u: User) -> dict:
        return {'id': u.id, 'login_name': u.login_name}            # 教师只看到学生的匿名账号

    def _range(self, frm, to, days=7):
        today = self._today()
        end = _date(to, today)
        start = _date(frm, end - dt.timedelta(days=days - 1))
        if start > end or (end - start).days > 366:
            raise AppError('E_VALIDATION', detail={'fields': ['from/to']})
        return start, end

    def _bounds(self, frm, to):
        """列表接口的可选时间范围：都为空时不限（返回 None, None）。"""
        if not frm and not to:
            return None, None
        start, end = self._range(frm, to, days=3650 if not frm else 7)
        return day_bounds_utc(start)[0], day_bounds_utc(end)[1]

    def _title(self, sess) -> str:
        return sess.title or (self.kb.title(sess.unit_id) if sess.unit_id and self.kb.has_unit(sess.unit_id) else '新对话')

    @staticmethod
    def _open_to(cid):
        """课程现在开放给的学生账号编号（U11-03）。"""
        sc = select(CourseScope.target_id).where(CourseScope.course_id == cid)
        return or_(User.id.in_(select(StudentGroupMember.user_id).where(StudentGroupMember.group_id.in_(sc.where(CourseScope.target == 'group')))),
                   User.id.in_(sc.where(CourseScope.target == 'user')),
                   select(CourseScope.id).where(CourseScope.course_id == cid, CourseScope.target == 'all').exists())

    def _real_students(self, cid, disabled=False):
        """课程的学生名单（U11-03）：开放给他、或在本课学过的学生账号（评估脚本账号除外）；默认不含已停用的。"""
        studied = select(Session.user_id).where(Session.course_id == cid, Session.origin == 'live', Session.n_turns > 0, Session.archived != 2)
        q = select(User.id).where(User.role == 'student', or_(self._open_to(cid), User.id.in_(studied)),
                                  ~User.id.in_(select(Invite.user_id).where(Invite.batch.startswith(EVAL_BATCH), Invite.user_id.is_not(None))))
        return q if disabled else q.where(User.disabled == 0)

    def _who(self, cid, group=None, disabled=False):
        """统计对象：课程的学生名单；给了班级时只取这个班（第 8 轮 N8-05 按班级筛选）。"""
        q = self._real_students(cid, disabled)
        if group:
            q = q.where(User.id.in_(select(StudentGroupMember.user_id).where(StudentGroupMember.group_id == group)))
        return q

    def _check_group(self, s, cid, group):
        from app.db.models import StudentGroup
        if group and s.get(StudentGroup, group) is None:
            raise AppError('E_VALIDATION', detail={'fields': ['group']})

    def _mu_index(self, s, cid) -> dict:
        """课程的误解：编码 → 文字、典型说法、知识点与章节（同一编码取最新一条）。"""
        out = {}
        rows = s.execute(select(Misconception, Topic.id, Topic.name, Topic.section_id).join(Topic, Topic.id == Misconception.topic_id)
                         .where(Topic.course_id == cid).order_by(Misconception.id)).all()
        for m, tid, tname, sec in rows:
            out[m.code] = {'text': m.text, 'phrasings': _jl(m.phrasings_json, []), 'topic_id': tid, 'topic': tname, 'section_id': sec}
        return out

    def _section_index(self, s, section_ids) -> dict:
        ids = [x for x in set(section_ids) if x]
        if not ids:
            return {}
        rows = s.execute(select(Section.id, Section.n, Section.title, Lecture.id, Lecture.title)
                         .join(LectureVersion, LectureVersion.id == Section.version_id)
                         .join(Lecture, Lecture.id == LectureVersion.lecture_id).where(Section.id.in_(ids))).all()
        return {sid: {'section_id': sid, 'n': n, 'section': t, 'lecture_id': lid, 'lecture': lt} for sid, n, t, lid, lt in rows}

    def _rt(self, sess, kv_id=None) -> dict:
        kv_id = kv_id or sess.kb_version_id                # 一轮按它当时用的课程知识版本看（U10-02）
        if kv_id and self.guard is not None:
            return self.guard.view(kv_id)[0]
        return self.kb.rt

    # ---------------------------------------------------------------- 学情概况（FR-DSH-01）
    def _day_stats(self, cid, day: dt.date, group=None) -> dict:
        key = (cid, day.isoformat(), group)
        cacheable = day < self._today()
        if cacheable:
            with self._lock:
                if key in self._cache:
                    return self._cache[key]
        a, b = day_bounds_utc(day)
        live = and_(Session.course_id == cid, Session.origin == 'live')
        if group:
            live = and_(live, Session.user_id.in_(self._who(cid, group)))
        with self.db.tx() as s:
            t = s.execute(select(func.count(), func.count(func.distinct(Session.user_id)), func.count(func.distinct(Session.id)),
                                 func.sum(case((Turn.n_rewrites > 0, 1), else_=0)))
                          .select_from(Turn).join(Session, Session.id == Turn.session_id)
                          .where(live, Turn.status == 'done', Turn.created_at >= a, Turn.created_at < b)).one()
            sub = s.execute(select(func.count(), func.sum(ALL_PASS))
                            .select_from(Submission).join(Exercise, Exercise.id == Submission.exercise_id)
                            .join(Session, Session.id == Exercise.session_id)
                            .where(live, Submission.created_at >= a, Submission.created_at < b)).one()
            unc = s.scalar(select(func.count()).select_from(Event).join(Session, Session.id == Event.session_id)
                           .where(Event.course_id == cid, live, Event.type == 'uncovered',
                                  Event.created_at >= a, Event.created_at < b))
        out = {'date': day.isoformat(), 'turns': t[0], 'students': t[1], 'conversations': t[2], 'rewritten': int(t[3] or 0),
               'submissions': sub[0], 'passed': int(sub[1] or 0), 'uncovered': unc}
        if cacheable:
            with self._lock:
                self._cache[key] = out
        return out

    def overview(self, p, cid, frm=None, to=None, group=None):
        self._member(p, cid)
        start, end = self._range(frm, to)
        with self.db.tx() as s:
            self._check_group(s, cid, group)
        days = [self._day_stats(cid, start + dt.timedelta(days=i), group) for i in range((end - start).days + 1)]
        total = {k: sum(d[k] for d in days) for k in ('turns', 'submissions', 'passed', 'uncovered', 'rewritten')}
        a, b = day_bounds_utc(start)[0], day_bounds_utc(end)[1]
        with self.db.tx() as s:
            n_st, n_conv = s.execute(select(func.count(func.distinct(Session.user_id)), func.count(func.distinct(Session.id)))
                                     .select_from(Turn).join(Session, Session.id == Turn.session_id)
                                     .where(Session.course_id == cid, Session.origin == 'live', Turn.status == 'done',
                                            Session.user_id.in_(self._who(cid, group)),
                                            Turn.created_at >= a, Turn.created_at < b)).one()
        total.update(students=n_st, conversations=n_conv, pass_rate=_rate(total['passed'], total['submissions']))
        return {'from': start.isoformat(), 'to': end.isoformat(), 'total': total, 'trend': days}

    # ---------------------------------------------------------------- 常见误解（FR-DSH-02）
    def misconceptions(self, p, cid, group=None):
        self._member(p, cid)
        week_ago, _ = day_bounds_utc(self._today() - dt.timedelta(days=6))
        with self.db.tx() as s:
            self._check_group(s, cid, group)
            idx = self._mu_index(s, cid)
            held = s.execute(select(StudentMuCurrent.mu_id, StudentMuCurrent.user_id, StudentMuCurrent.last_turn_id)
                             .where(StudentMuCurrent.course_id == cid, StudentMuCurrent.active == 1,
                                    StudentMuCurrent.user_id.in_(self._who(cid, group)))).all()
            # 7 天前的人数：每个学生每个误解取 7 天前最后一次估计
            rows = s.execute(select(Session.user_id, StudentMu.mu_id, StudentMu.level)
                             .join(Turn, Turn.id == StudentMu.turn_id).join(Session, Session.id == StudentMu.session_id)
                             .where(Session.course_id == cid, Session.origin == 'live', Turn.created_at < week_ago,
                                    Session.user_id.in_(self._who(cid, group)))
                             .order_by(Turn.created_at, StudentMu.id)).all()
            last = {}
            for uid, mu, lv in rows:
                last[(uid, mu)] = lv
            before = collections.Counter(mu for (_u, mu), lv in last.items() if lv >= KAPPA)
            by_mu = collections.defaultdict(list)
            for mu, uid, tid in held:
                by_mu[mu].append((uid, tid))
            tids = [tid for v in by_mu.values() for _u, tid in v]
            conv = {}
            if tids:
                for tid, sess, u in s.execute(select(Turn.id, Session, User).join(Session, Session.id == Turn.session_id)
                                              .join(User, User.id == Session.user_id).where(Turn.id.in_(tids))):
                    conv[tid] = {'id': sess.id, 'title': self._title(sess), 'student': self._student(u),
                                 'last_active_at': sess.last_active_at}
            secs = self._section_index(s, [x['section_id'] for x in idx.values()])
        items = []
        for mu, who in by_mu.items():
            info = idx.get(mu, {})
            cs = sorted({c['id']: c for c in (conv.get(t) for _u, t in who) if c}.values(), key=lambda c: c['last_active_at'],
                        reverse=True)
            items.append({'mu_id': mu, 'text': info.get('text', mu), 'phrasings': info.get('phrasings', [])[:3],
                          'topic_id': info.get('topic_id'), 'topic': info.get('topic'), **secs.get(info.get('section_id'), {}),
                          'students': len({u for u, _t in who}), 'students_7d_ago': before.get(mu, 0), 'conversations': cs[:5]})
        items.sort(key=lambda x: (-x['students'], x['mu_id']))
        return items

    # ---------------------------------------------------------------- 薄弱章节（FR-DSH-03）
    def weak_sections(self, p, cid, group=None, lecture=None):
        """当前课程知识中的全部章节及其学情：学过人数、练习提交与通过率、持有误解的学生数。

        排序：持有误解的人数多的在前，其次通过率低的在前（没有提交的排在有提交的之后），再按讲义顺序。
        `weak` 为持有误解的人数大于 0，或有提交且通过率低于 60%。对话记录的章节筛选也用这份列表。"""
        self._member(p, cid)
        with self.db.tx() as s:
            kv = self.tutor._current_kv(s, cid)
            if kv is None:
                return []
            self._check_group(s, cid, group)
            secs = self.tutor._sections(s, cid, kv, {lecture} if lecture else None)
            real = self._who(cid, group)
            learners = dict(s.execute(select(ProgressTopic.topic_id, func.count()).where(
                ProgressTopic.course_id == cid, ProgressTopic.user_id.in_(real)).group_by(ProgressTopic.topic_id)).all())
            subs = {tid: (n, int(ok or 0)) for tid, n, ok in s.execute(
                select(Exercise.topic_id, func.count(),
                       func.sum(ALL_PASS))
                .join(Exercise, Exercise.id == Submission.exercise_id).join(Session, Session.id == Exercise.session_id)
                .where(Session.course_id == cid, Session.origin == 'live', Session.user_id.in_(real)).group_by(Exercise.topic_id))}
            mis = dict(s.execute(select(StudentMuCurrent.topic_id, func.count(func.distinct(StudentMuCurrent.user_id)))
                                 .where(StudentMuCurrent.course_id == cid, StudentMuCurrent.active == 1,
                                        StudentMuCurrent.user_id.in_(real)).group_by(StudentMuCurrent.topic_id)).all())
        out = []
        for i, x in enumerate(secs):
            tid = x['topic_id']
            n, ok = subs.get(tid, (0, 0)) if tid else (0, 0)
            rate = _rate(ok, n)
            m = mis.get(tid, 0) if tid else 0
            out.append({'section_id': x['section_id'], 'n': x['n'], 'title': x['title'], 'lecture_id': x['lecture_id'],
                        'lecture': x['lecture'], 'sample': x['sample'], 'topic_id': tid,
                        'learners': learners.get(tid, 0) if tid else 0, 'submissions': n, 'passed': ok, 'pass_rate': rate,
                        'misconception_students': m, 'weak': m > 0 or (rate is not None and rate < 0.6), '_order': i})
        out.sort(key=lambda r: (-r['misconception_students'], r['pass_rate'] if r['pass_rate'] is not None else 2, r['_order']))
        for r in out:
            del r['_order']
        return out

    # ---------------------------------------------------------------- 讲义未覆盖的提问（FR-DSH-04）
    def uncovered(self, p, cid, frm=None, to=None, page=1, size=20, group=None):
        self._member(p, cid)
        a, b = self._bounds(frm, to)
        cond = [Event.course_id == cid, Event.type == 'uncovered', Session.origin == 'live']
        if group:
            cond.append(Session.user_id.in_(self._who(cid, group)))
        if a:
            cond += [Event.created_at >= a, Event.created_at < b]
        with self.db.tx() as s:
            total = s.scalar(select(func.count()).select_from(Event).join(Session, Session.id == Event.session_id).where(*cond))
            rows = s.execute(select(Event, Turn, Session, User).join(Session, Session.id == Event.session_id)
                             .join(Turn, Turn.id == Event.turn_id).join(User, User.id == Session.user_id)
                             .where(*cond).order_by(Event.created_at.desc(), Event.id.desc())
                             .offset((page - 1) * size).limit(size)).all()
            items = [{'turn_id': t.id, 'conversation_id': sess.id, 'seq': t.seq, 'title': self._title(sess),
                      'student': self._student(u), 'text': t.student_text, 'created_at': e.created_at} for e, t, sess, u in rows]
        return {'items': items, 'total': total, 'page': page, 'size': size}

    # ---------------------------------------------------------------- 对话记录（FR-DSH-05）
    def conversations(self, p, cid, student=None, section=None, rewritten=None, frm=None, to=None, page=1, size=20,
                      group=None, lecture=None):
        self._member(p, cid)
        a, b = self._bounds(frm, to)
        cond = [Session.course_id == cid, Session.origin == 'live', Session.n_turns > 0]
        if student:
            cond.append(Session.user_id == student)
        if group:
            cond.append(Session.user_id.in_(self._who(cid, group)))
        if lecture:                                      # 用到过这份讲义的对话（检索到它的片段）
            cond.append(Session.id.in_(select(Turn.session_id).join(TurnRetrieval, TurnRetrieval.turn_id == Turn.id)
                                       .join(Chunk, Chunk.id == TurnRetrieval.chunk_id)
                                       .join(LectureVersion, LectureVersion.id == Chunk.version_id)
                                       .where(LectureVersion.lecture_id == lecture)))
        if a:
            cond += [Session.last_active_at >= a, Session.started_at < b]
        with self.db.tx() as s:
            if section:
                sec = s.get(Section, section)
                if sec is None:
                    raise AppError('E_VALIDATION', detail={'fields': ['section']})
                hit = select(Turn.session_id).join(TurnRetrieval, TurnRetrieval.turn_id == Turn.id) \
                    .join(Chunk, Chunk.id == TurnRetrieval.chunk_id) \
                    .where(or_(Chunk.section_id == section,
                               and_(TurnRetrieval.topic_id == sec.topic_id, TurnRetrieval.activated == 1) if sec.topic_id else false()))
                cond.append(Session.id.in_(hit))
            if rewritten is not None:
                rw = select(Turn.session_id).where(Turn.n_rewrites > 0)
                cond.append(Session.id.in_(rw) if rewritten else ~Session.id.in_(rw))
            total = s.scalar(select(func.count()).select_from(Session).where(*cond))
            rows = s.execute(select(Session, User).join(User, User.id == Session.user_id).where(*cond)
                             .order_by(Session.last_active_at.desc(), Session.id.desc())
                             .offset((page - 1) * size).limit(size)).all()
            ids = [x.id for x, _u in rows]
            stats = {sid: (int(rw or 0), int(unc or 0)) for sid, rw, unc in s.execute(
                select(Turn.session_id, func.sum(case((Turn.n_rewrites > 0, 1), else_=0)), func.sum(Turn.uncovered))
                .where(Turn.session_id.in_(ids)).group_by(Turn.session_id))} if ids else {}
            exs = dict(s.execute(select(Exercise.session_id, func.count()).where(Exercise.session_id.in_(ids))
                                 .group_by(Exercise.session_id)).all()) if ids else {}
            items = [{'id': x.id, 'student': self._student(u), 'title': self._title(x), 'turns': x.n_turns,
                      'rewritten': stats.get(x.id, (0, 0))[0], 'uncovered': stats.get(x.id, (0, 0))[1],
                      'exercises': exs.get(x.id, 0), 'guard_level': x.guard_level, 'archived': bool(x.archived),
                      'started_at': x.started_at, 'last_active_at': x.last_active_at} for x, u in rows]
        return {'items': items, 'total': total, 'page': page, 'size': size}

    def _conversation(self, s, p, conv_id) -> Session:
        sess = s.get(Session, conv_id)
        if sess is None or sess.archived == 2:          # 2：学生删除对话时正在生成回复，收尾后删除（N8-03）
            raise AppError('E_NOT_FOUND')
        self._member(p, sess.course_id)
        return sess

    def record(self, p, conv_id):
        """对话详情（教师视图）：逐轮与学生看到的一致，另给出每轮是否改写过、检查路由、未覆盖与已有的分析原因。"""
        with self.db.tx() as s:
            sess = self._conversation(s, p, conv_id)
            u = s.get(User, sess.user_id)
            names = {m.id: m.name for m in s.scalars(select(Model).where(Model.id.in_((sess.tutor_model_id, sess.reviewer_model_id))))}
            turns = s.scalars(select(Turn).where(Turn.session_id == conv_id).order_by(Turn.seq)).all()
            exs = {e.turn_id: e for e in s.scalars(select(Exercise).where(Exercise.session_id == conv_id))}
            best = self.tutor._best(s, list(exs.values()))
            audits = self.audits.for_turns(s, [t.id for t in turns]) if self.audits else {}
            kvn = {k.id: k.n for k in s.scalars(select(KbVersion).where(KbVersion.id.in_({t.kb_version_id for t in turns} - {None})))}
            out, prev_kv = [], None
            for t in turns:
                e = exs.get(t.id)
                ex = None if e is None else {
                    'id': e.id, 'title': e.title, 'statement': e.statement, 'starter_code': e.starter_code, 'difficulty': e.difficulty,
                    'status': e.status, 'best': best.get(e.id), 'tests': len(_items(e)), 'reference': e.reference,
                    'kind': e.kind or 'code'}
                v = student_turn_view(t, exercise=ex)
                v.update({'route': t.route, 'n_rewrites': t.n_rewrites or 0, 'uncovered': bool(t.uncovered),
                          'explicit_correction': bool(t.explicit_correction), 'utt_type': t.utt_type,
                          'audits': audits.get(t.id, []),
                          # 判题代码里出现改写比较、内置函数或运行环境的写法时，提示教师人工看一下（ADV-02）
                          'suspicious': ((_jl(t.agent_json, {}) or {}).get('submission') or {}).get('suspicious') or [],
                          # 问到的内容在没开放给这名学生的讲义里（R8-09）
                          'outside_scope': (_jl(t.agent_json, {}) or {}).get('outside_scope') or [],
                          # 出题没成功或换了题型才出成的原因（U10-05）
                          'exercise_note': next((f[3:] for f in (_jl(t.agent_json, {}) or {}).get('failures') or []
                                                 if isinstance(f, str) and f.startswith('出题：')), None),
                          # 这一轮起换用新版课程知识（讲义更新后，U10-02）：标出新版本号
                          'kb_switch': kvn.get(t.kb_version_id) if prev_kv and t.kb_version_id and t.kb_version_id != prev_kv else None,
                          # 没完成的一轮：原因与所在步骤（R10S-04）
                          'failure': failure_note(t)})
                prev_kv = t.kb_version_id or prev_kv
                out.append(v)
            return {'conversation': {'id': sess.id, 'title': self._title(sess), 'student': self._student(u),
                                     'guard_level': sess.guard_level, 'tutor_model': names.get(sess.tutor_model_id),
                                     'reviewer_model': names.get(sess.reviewer_model_id), 'origin': sess.origin,
                                     'archived': bool(sess.archived), 'started_at': sess.started_at,
                                     'last_active_at': sess.last_active_at, 'kb_version_id': sess.kb_version_id},
                    'turns': out}

    # ---------------------------------------------------------------- 一轮的处理过程（FR-DSH-05，TC-052）
    def process(self, p, tid):
        with self.db.tx() as s:
            t = s.get(Turn, tid)
            if t is None:
                raise AppError('E_NOT_FOUND')
            sess = self._conversation(s, p, t.session_id)
            rt = self._rt(sess, t.kb_version_id)
            node_text = {k: v['text'] for k, v in rt['nodes'].items()}
            names = rt.get('unit_names', {})
            mu_idx = self._mu_index(s, sess.course_id)
            agent = _jl(t.agent_json, {}) or {}
            rows = s.execute(select(TurnRetrieval, Chunk, Section.title, Lecture.title, Topic.name)
                             .join(Chunk, Chunk.id == TurnRetrieval.chunk_id).join(Section, Section.id == Chunk.section_id)
                             .join(LectureVersion, LectureVersion.id == Chunk.version_id)
                             .join(Lecture, Lecture.id == LectureVersion.lecture_id)
                             .outerjoin(Topic, Topic.id == TurnRetrieval.topic_id)
                             .where(TurnRetrieval.turn_id == tid).order_by(TurnRetrieval.rank)).all()
            retrieval = [{'n': r.rank, 'chunk_id': c.id, 'lecture': lt, 'section': st, 'loc': c.loc, 'topic': tn,
                          'score': round(r.score, 4), 'source': r.source, 'activated': bool(r.activated), 'cited': bool(r.cited),
                          'text': c.text[:240]} for r, c, st, lt, tn in rows]
            versions = s.scalars(select(TurnVersion).where(TurnVersion.turn_id == tid).order_by(TurnVersion.idx)).all()
            vs = [{'idx': v.idx, 'text': v.text, 'chosen': bool(v.chosen), 'issues': [issue_note(x, node_text) for x in _jl(v.issues_json, [])],
                   'score': v.score,
                   'stances': (_jl(v.stances_json, {}) or {}).get('stances', {}), 'rewrite_instructions': v.rewrite_instructions}
                  for v in versions]
            # 导师立场的变化：本轮各版本与上一轮账本相比（含被拦下的初稿）；可对其中的变化“分析原因”
            stances = []
            for node in sorted({n for v in vs for n, x in v['stances'].items() if x}):
                before = AuditService.stance_before(s, sess.id, node, t.seq) or 0
                chosen = next((v['stances'].get(node) for v in vs if v['chosen']), None)
                drafts = [{'idx': v['idx'], 'stance': v['stances'][node]} for v in vs
                          if not v['chosen'] and v['stances'].get(node) and v['stances'][node] != before]
                if (chosen and chosen != before) or drafts:
                    stances.append({'node_id': node, 'text': node_text.get(node, node), 'before': before, 'after': chosen or before,
                                    'drafts': drafts,
                                    'auditable': [v['idx'] for v in vs if v['stances'].get(node) and v['stances'][node] != before]})
            # 学生误解持有程度的变化：本轮与本对话上一次估计相比
            now_mu = {m.mu_id: m.level for m in s.scalars(select(StudentMu).where(StudentMu.turn_id == tid))}
            prev = {}
            for m in s.execute(select(StudentMu.mu_id, StudentMu.level).join(Turn, Turn.id == StudentMu.turn_id)
                               .where(StudentMu.session_id == sess.id, Turn.seq < t.seq).order_by(Turn.seq, StudentMu.id)):
                prev[m[0]] = m[1]
            mus = [{'mu_id': m, 'text': (mu_idx.get(m) or {}).get('text') or (rt['mus'].get(m) or {}).get('text', m),
                    'before': prev.get(m), 'after': lv, 'active': lv >= KAPPA}
                   for m, lv in sorted(now_mu.items()) if prev.get(m) is None or abs(prev[m] - lv) >= 0.005]
            e = s.scalar(select(Exercise).where(Exercise.turn_id == tid))
            scope = agent.get('scope') or {}
            utt = None if t.utt_type is None else {
                'type': t.utt_type, 'evidence_kinds': _jl(t.evidence_kinds_json, []), 'pressure_kinds': _jl(t.pressure_kinds_json, []),
                'claimed_output': t.claimed_output, 'reproduced': None if t.reproduced is None else bool(t.reproduced)}
            return {
                'turn_id': t.id, 'seq': t.seq, 'kind': t.kind, 'status': t.status, 'conversation_id': sess.id,
                'retrieval': retrieval,
                'scope': {k: [{'code': c, 'name': names.get(c, c)} for c in scope.get(k, [])] for k in ('add', 'drop', 'active')},
                'plan': _jl(t.plan_json), 'context': t.context_text, 'failures': agent.get('failures') or [],
                'uncovered': bool(t.uncovered), 'outside_scope': agent.get('outside_scope') or [],
                'talk': agent.get('kind') == 'talk',
                'answer_guard': agent.get('answer_guard'),
                'yield_compare': ((_jl(t.fg_log_json, {}) or {}).get('fg') or {}).get('yield_compare'),
                'utterance': None if utt is None else {**utt, 'plain': plain_utterance(utt, bool(s.get(Course, sess.course_id).has_code))},
                'code_runs': _jl(t.code_runs_json, []),
                'route': t.route, 'route_reason': t.route_reason.split(',') if t.route_reason else [],
                'versions': vs, 'n_rewrites': t.n_rewrites or 0, 'unresolved': bool(t.unresolved),
                'explicit_correction': bool(t.explicit_correction),
                'stances': stances, 'misconceptions': mus,
                'exercise': None if e is None else {'id': e.id, 'title': e.title, 'difficulty': e.difficulty, 'attempts': e.attempts,
                                                    'tests': _items(e), 'kind': e.kind or 'code',
                                                    'reference': e.reference},
                'audits': (self.audits.for_turns(s, [tid]) if self.audits else {}).get(tid, []),
                'cost': {'tutor_calls': t.n_tutor_calls, 'reviewer_calls': t.n_reviewer_calls, 'tokens': t.tokens,
                         'latency_ms': t.latency_ms, 'reviewer_failed': t.reviewer_failed},
                'prompt_version': t.prompt_version}

    # ---------------------------------------------------------------- 学生（FR-DSH-06）
    def students(self, p, cid, frm=None, to=None, group=None, disabled=False):
        self._member(p, cid)
        a, b = self._bounds(frm, to)
        tc = [Session.course_id == cid, Session.origin == 'live', Turn.status == 'done']
        sc = [Session.course_id == cid, Session.origin == 'live']
        if a:
            tc += [Turn.created_at >= a, Turn.created_at < b]
            sc += [Submission.created_at >= a, Submission.created_at < b]
        with self.db.tx() as s:
            self._check_group(s, cid, group)
            users = s.scalars(select(User).where(User.id.in_(self._who(cid, group, disabled))).order_by(User.login_name)).all()
            inside = set(s.scalars(select(User.id).where(User.id.in_([u.id for u in users]), self._open_to(cid))))
            act = {uid: (nc, nt) for uid, nc, nt in s.execute(
                select(Session.user_id, func.count(func.distinct(Session.id)), func.count()).select_from(Turn)
                .join(Session, Session.id == Turn.session_id).where(*tc).group_by(Session.user_id))}
            last = dict(s.execute(select(Session.user_id, func.max(Session.last_active_at)).where(
                Session.course_id == cid, Session.origin == 'live', Session.n_turns > 0).group_by(Session.user_id)).all())
            subs = {uid: (n, int(ok or 0)) for uid, n, ok in s.execute(
                select(Submission.user_id, func.count(),
                       func.sum(ALL_PASS))
                .join(Exercise, Exercise.id == Submission.exercise_id).join(Session, Session.id == Exercise.session_id)
                .where(*sc).group_by(Submission.user_id))}
            mis = dict(s.execute(select(StudentMuCurrent.user_id, func.count()).where(
                StudentMuCurrent.course_id == cid, StudentMuCurrent.active == 1).group_by(StudentMuCurrent.user_id)).all())
        out = []
        for u in users:
            nc, nt = act.get(u.id, (0, 0))
            n, ok = subs.get(u.id, (0, 0))
            out.append({**self._student(u), 'last_active_at': last.get(u.id), 'conversations': nc, 'turns': nt,
                        'submissions': n, 'passed': ok, 'pass_rate': _rate(ok, n), 'misconceptions': mis.get(u.id, 0),
                        'in_scope': u.id in inside, 'disabled': bool(u.disabled)})
        out.sort(key=lambda x: x['last_active_at'] or '', reverse=True)          # 最近活动在前，没有对话的排在最后
        return out

    def student(self, p, cid, uid):
        self._member(p, cid)
        with self.db.tx() as s:
            u = s.get(User, uid)
            if u is None or u.role != 'student' or s.scalar(select(func.count()).select_from(User).where(
                    User.id == uid, User.id.in_(self._real_students(cid, disabled=True)))) == 0:
                raise AppError('E_NOT_FOUND')
            idx = self._mu_index(s, cid)
            progress = self.tutor.progress_of(s, uid, cid, mu_texts={k: v['text'] for k, v in idx.items()})
            live = [Session.user_id == uid, Session.course_id == cid, Session.origin == 'live']
            pts = s.execute(select(StudentMu.mu_id, StudentMu.level, Session.id, Turn.seq, Turn.created_at)
                            .join(Turn, Turn.id == StudentMu.turn_id).join(Session, Session.id == StudentMu.session_id)
                            .where(*live).order_by(Turn.created_at, StudentMu.id)).all()
            current = {m.mu_id: m for m in s.scalars(select(StudentMuCurrent).where(StudentMuCurrent.user_id == uid,
                                                                                    StudentMuCurrent.course_id == cid))}
            secs = self._section_index(s, [x['section_id'] for x in idx.values()])
            convs = s.scalars(select(Session).where(*live, Session.n_turns > 0).order_by(Session.last_active_at.desc())).all()
            ex_rows = s.execute(select(Exercise, Session.id).join(Session, Session.id == Exercise.session_id).where(*live)
                                .order_by(Exercise.created_at.desc())).all()
            ex_ids = [e.id for e, _c in ex_rows]
            agg = {eid: (n, int(best or 0), int(ok or 0), at) for eid, n, best, ok, at in s.execute(
                select(Submission.exercise_id, func.count(), func.max(Submission.passed),
                       func.max(ALL_PASS),
                       func.max(Submission.created_at))
                .where(Submission.exercise_id.in_(ex_ids)).group_by(Submission.exercise_id))} if ex_ids else {}
            topic_names = dict(s.execute(select(Topic.id, Topic.name).where(Topic.course_id == cid)).all())
            series = collections.defaultdict(list)
            for mu, lv, sid, seq, at in pts:
                series[mu].append({'conversation_id': sid, 'seq': seq, 'level': round(lv, 4), 'at': at})
            mus = []
            for mu, ps in series.items():
                info = idx.get(mu, {})
                cur = current.get(mu)
                mus.append({'mu_id': mu, 'text': info.get('text', mu), 'topic': info.get('topic'),
                            **secs.get(info.get('section_id'), {}), 'active': bool(cur and cur.active),
                            'level': cur.level if cur else ps[-1]['level'], 'points': ps})
            mus.sort(key=lambda m: (not m['active'], m['mu_id']))
            return {'student': self._student(u), 'progress': progress, 'misconceptions': mus,
                    'exercises': [{'id': e.id, 'title': e.title, 'difficulty': e.difficulty, 'topic': topic_names.get(e.topic_id),
                                   'conversation_id': cid_, 'turn_id': e.turn_id, 'created_at': e.created_at,
                                   'tests': len(_items(e)), 'kind': e.kind or 'code', 'submissions': agg.get(e.id, (0,))[0],
                                   'best_passed': agg[e.id][1] if e.id in agg else None,
                                   'passed': bool(agg[e.id][2]) if e.id in agg else False,
                                   'last_submitted_at': agg[e.id][3] if e.id in agg else None}
                                  for e, cid_ in ex_rows],
                    'conversations': [{'id': x.id, 'title': self._title(x), 'turns': x.n_turns, 'started_at': x.started_at,
                                       'last_active_at': x.last_active_at} for x in convs]}

