"""学生删除对话（N8-03，DOC-04 5.2、DOC-06 5.4）。

一段对话的全部数据在一个事务里删掉：轮次及其版本、检索、立场与误解记录、检查状态、事件、练习与提交、
模型调用记录、分析原因（含任务与采样）。删除后教师端的对话记录、学情、学生页与导出里都不再有这段对话。

学生的学习进度与当前误解是跨对话累计的，删除时按剩下的对话重算：
- 当前误解：最近一次来自这段对话的误解，改取其他对话里最近一次的估计；其他对话里没有的就去掉。
- 学习进度：这段对话涉及的知识点按其他对话重新统计（学过的次数、首末时间、练习提交次数与是否通过）；
  一轮“学过”哪些知识点与逐轮处理时的口径相同（引用到的讲义片段、出的练习、表了态的说法，讲义未覆盖的轮次不算说法）。

正在生成回复时删除：那一轮的轮次行与对话行先留着（SQLite 的行号会复用最大值，留着才不会让新轮次拿到同一编号），
对话标为删除中（archived=2、n_turns=0，学生端与教师端都不再显示），轮次编号记入 容器的 Cancels：网关不再为它发请求、
不再写调用记录，处理随之以中断结束，收尾时再删掉这两行（TutorService._fail）。正在跑的分析原因任务同样记入并取消，
任务行保留为“已取消”，不含对话内容。
"""
import json

from sqlalchemy import delete, or_, select

from app.core.clock import utcnow
from app.db.models import (
    Audit,
    AuditSample,
    Event,
    Exercise,
    LLMCall,
    ProgressTopic,
    Session,
    SessionState,
    StanceEntry,
    StudentMu,
    StudentMuCurrent,
    Submission,
    Task,
    Topic,
    Turn,
    TurnRetrieval,
    TurnVersion,
)

KAPPA = 0.5                                       # 与 services/tutor.py 相同：误解估计不低于它算持有


def _jl(x, default):
    try:
        return json.loads(x) if x else default
    except (TypeError, ValueError):
        return default


class Purger:
    def __init__(self, guard, kb, cancels):
        self.guard, self.kb, self.cancels = guard, kb, cancels

    # ---------------------------------------------------------------- 一轮“学过”的知识点
    def _node_topic(self, kv, cache):
        if kv not in cache:
            try:
                rt = self.guard.view(kv)[0] if kv else self.kb.rt
                cache[kv] = {v: u for u, vs in rt['unit_nodes'].items() for v in vs}
            except Exception:  # noqa: BLE001  知识版本读不到时只按检索与练习统计
                cache[kv] = {}
        return cache[kv]

    def _turn_topics(self, s, turns, code_id, kv_of, cache) -> dict[int, tuple[set, int | None, bool]]:
        """轮次编号 → (学过的知识点编号, 提交所属的知识点编号, 提交是否全对)。口径同 TutorService._commit 与 _progress。"""
        ids = [t.id for t in turns]
        out = {t.id: (set(), None, False) for t in turns}
        if not ids:
            return out
        for tid, topic in s.execute(select(TurnRetrieval.turn_id, TurnRetrieval.topic_id)
                                    .where(TurnRetrieval.turn_id.in_(ids), TurnRetrieval.cited == 1,
                                           TurnRetrieval.topic_id.is_not(None))):
            out[tid][0].add(topic)
        for tid, topic in s.execute(select(Exercise.turn_id, Exercise.topic_id)
                                    .where(Exercise.turn_id.in_(ids), Exercise.topic_id.is_not(None))):
            out[tid][0].add(topic)
        unc = {t.id for t in turns if t.uncovered}
        for v in s.scalars(select(TurnVersion).where(TurnVersion.turn_id.in_(ids), TurnVersion.chosen == 1)):
            if v.turn_id in unc:
                continue
            nt = self._node_topic(kv_of[v.turn_id], cache)
            for node, x in ((_jl(v.stances_json, {}) or {}).get('stances') or {}).items():
                if x and node in nt and nt[node] in code_id:
                    out[v.turn_id][0].add(code_id[nt[node]])
        for t in turns:
            sub = (_jl(t.agent_json, {}) or {}).get('submission') or {}
            if sub.get('topic_id'):
                out[t.id] = (out[t.id][0] | {sub['topic_id']}, sub['topic_id'], bool(sub.get('all_passed')))
        return out

    # ---------------------------------------------------------------- 删除
    def purge(self, s, sess, keep_turn=None) -> dict:
        """删除对话的数据。keep_turn 为正在生成的轮次：它与对话行留到处理结束再删。返回各项数目与仍在运行的分析任务。"""
        sid, uid, cid = sess.id, sess.user_id, sess.course_id
        live = sess.origin == 'live'
        turns = s.scalars(select(Turn).where(Turn.session_id == sid)).all()
        tids = [t.id for t in turns]
        audits = s.execute(select(Audit.id, Audit.task_id).where(Audit.turn_id.in_(tids))).all() if tids else []
        aids, task_ids = [a for a, _ in audits], [t for _, t in audits]
        running = list(s.scalars(select(Task.id).where(Task.id.in_(task_ids or [-1]), Task.status.in_(('queued', 'running', 'paused')))))
        self.cancels.drop(turns=[keep_turn] if keep_turn else (), tasks=running)
        code_id = {t.code: t.id for t in s.scalars(select(Topic).where(Topic.course_id == cid))}
        cache: dict = {}
        touched: set = set()
        if live:
            done = [t for t in turns if t.status == 'done']
            for topics, _sub, _ok in self._turn_topics(s, done, code_id, dict.fromkeys(tids, sess.kb_version_id), cache).values():
                touched |= topics
        in_turns = Turn.session_id == sid
        turn_ids = select(Turn.id).where(in_turns)
        if aids:
            s.execute(delete(AuditSample).where(AuditSample.audit_id.in_(aids)))
            s.execute(delete(Audit).where(Audit.id.in_(aids)))
        s.execute(delete(LLMCall).where(or_(LLMCall.turn_id.in_(turn_ids), LLMCall.task_id.in_(task_ids or [-1]))))
        if task_ids:
            s.execute(delete(Task).where(Task.id.in_(task_ids), Task.id.not_in(running or [-1])))
        ex_ids = select(Exercise.id).where(Exercise.session_id == sid)
        s.execute(delete(Submission).where(or_(Submission.exercise_id.in_(ex_ids), Submission.turn_id.in_(turn_ids))))
        s.execute(delete(Exercise).where(Exercise.session_id == sid))
        s.execute(delete(TurnRetrieval).where(TurnRetrieval.turn_id.in_(turn_ids)))
        s.execute(delete(TurnVersion).where(TurnVersion.turn_id.in_(turn_ids)))
        s.execute(delete(Event).where(Event.session_id == sid))
        s.execute(delete(StanceEntry).where(StanceEntry.session_id == sid))
        s.execute(delete(StudentMu).where(StudentMu.session_id == sid))
        s.execute(delete(SessionState).where(SessionState.session_id == sid))
        n_mu = self._redo_mu(s, uid, cid, turn_ids) if live else 0
        if keep_turn:
            s.execute(delete(Turn).where(in_turns, Turn.id != keep_turn))
            sess.archived, sess.n_turns, sess.title = 2, 0, None
        else:
            s.execute(delete(Turn).where(in_turns))
            s.execute(delete(Session).where(Session.id == sid))
        s.flush()
        n_pt = self._redo_progress(s, uid, cid, touched, code_id, cache) if touched else 0
        return {'turns': len(tids), 'audits': len(aids), 'mu_recomputed': n_mu, 'progress_recomputed': n_pt,
                'running_tasks': running, 'topics': [f'turn:{t}' for t in tids] + [f'audit:{a}' for a in aids]}

    def _redo_mu(self, s, uid, cid, turn_ids) -> int:
        """最近一次来自这段对话的当前误解改取其他对话里最近的估计（这段对话的 StudentMu 已删）。"""
        rows = s.scalars(select(StudentMuCurrent).where(StudentMuCurrent.user_id == uid, StudentMuCurrent.course_id == cid,
                                                        StudentMuCurrent.last_turn_id.in_(turn_ids))).all()
        now = utcnow()
        for r in rows:
            last = s.execute(select(StudentMu.level, StudentMu.turn_id).join(Session, Session.id == StudentMu.session_id)
                             .where(Session.user_id == uid, Session.course_id == cid, Session.origin == 'live',
                                    StudentMu.mu_id == r.mu_id)
                             .order_by(StudentMu.turn_id.desc()).limit(1)).first()
            if last is None:
                s.delete(r)
            else:
                r.level, r.active, r.last_turn_id, r.updated_at = float(last[0]), int(last[0] >= KAPPA), last[1], now
        return len(rows)

    def _redo_progress(self, s, uid, cid, touched, code_id, cache) -> int:
        """这段对话涉及的知识点按其他对话重新统计；其他对话都没涉及的去掉进度记录。"""
        rows = s.execute(select(Turn, Session.kb_version_id).join(Session, Session.id == Turn.session_id)
                         .where(Session.user_id == uid, Session.course_id == cid, Session.origin == 'live',
                                Turn.status == 'done').order_by(Turn.id)).all()
        turns = [t for t, _ in rows]
        kv_of = {t.id: kv for t, kv in rows}
        per = self._turn_topics(s, turns, code_id, kv_of, cache)
        agg: dict[int, dict] = {}
        for t in turns:
            topics, sub_topic, ok = per[t.id]
            at = t.finished_at or t.created_at
            for tp in topics & touched:
                a = agg.setdefault(tp, {'first': at, 'last': at, 'n_seen': 0, 'n_sub': 0, 'passed': 0})
                a['first'], a['last'] = min(a['first'], at), max(a['last'], at)
                a['n_seen'] += 1
                if sub_topic == tp:
                    a['n_sub'] += 1
                    a['passed'] = int(a['passed'] or ok)
        now = utcnow()
        for tp in touched:
            pt = s.get(ProgressTopic, (uid, cid, tp))
            a = agg.get(tp)
            if a is None:
                if pt is not None:
                    s.delete(pt)
                continue
            if pt is None:
                pt = ProgressTopic(user_id=uid, course_id=cid, topic_id=tp)
                s.add(pt)
            pt.first_seen_at, pt.last_seen_at, pt.updated_at = a['first'], a['last'], now
            pt.n_seen, pt.n_submissions, pt.passed = a['n_seen'], a['n_sub'], a['passed']
        return len(touched)
