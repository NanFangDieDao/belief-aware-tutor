"""一键处理待确认的说法与误解（第 8 轮 N8-07，DOC-04 3.8.6）。

流程：教师在讲义页点“一键处理” → 后台任务按知识点逐个请审稿模型给出处理意见并逐条验证 → 结果分成
“可以确认 / 已修改 / 建议停用 / 还要你看”四组 → 教师过目后“全部接受”（可先去掉个别条目），一次生成课程知识新版本；
接受后的每一条仍可单独撤回。模型的意见在教师接受之前不改动任何说法。
"""
import json
import logging

from sqlalchemy import func, select, update

import algorithms
from algorithms.agent import domain as D
from algorithms.agent import inject as INJ
from algorithms.kb_builder import build as KB
from algorithms.kb_builder import review as RV
from algorithms.kb_builder import split as SP
from app.core.clock import utcnow
from app.core.errors import AppError
from app.core.llm_gateway import call_context
from app.db.models import Claim, ClaimProposal, Course, Excerpt, Lecture, LectureVersion, Misconception, Section, Task, Topic
from app.services.domain import domain_of

log = logging.getLogger('app.claim_review')
ACTIVE = ('queued', 'running', 'paused')


def _j(x):
    return json.dumps(x, ensure_ascii=False)


def _l(s, default=None):
    return json.loads(s) if s else default


class Item:
    __slots__ = ('arg', 'key')

    def __init__(self, tid):
        self.arg, self.key = tid, ('topic', tid)


class ClaimReviewService:
    kind = 'claim_review'
    parallelism = 2
    fair = True                        # 轮转（U9-11）
    progress_every = 1

    def __init__(self, db, bus, lectures, runner=None):
        self.db, self.bus, self.lectures, self.runner = db, bus, lectures, runner

    # ================================================================ 发起与查看
    def _pending_topics(self, s, vid) -> list[int]:
        out = []
        for M in (Claim, Misconception):
            out += s.scalars(select(Topic.id).join(Section, Section.id == Topic.section_id).join(M, M.topic_id == Topic.id)
                             .where(Section.version_id == vid, Section.kind == 'body', M.status == 'pending').distinct()).all()
        return sorted(set(out))

    def _pending_count(self, s, vid) -> int:
        n = 0
        for M in (Claim, Misconception):
            n += s.scalar(select(func.count()).select_from(M).join(Topic, Topic.id == M.topic_id).join(Section, Section.id == Topic.section_id)
                          .where(Section.version_id == vid, Section.kind == 'body', M.status == 'pending')) or 0
        return n

    def start(self, p, vid) -> dict:
        with self.db.tx() as s:
            v, lec = self.lectures._version(s, p, vid)
            if v.status != 'ready' or lec.current_version_id != v.id:
                raise AppError('E_TASK_STATE', '只能处理正在使用的讲义版本。')
            old = s.get(Task, v.review_task_id) if v.review_task_id else None
            if old is not None and old.status in ACTIVE:
                return self._view(s, v)
            if not self._pending_topics(s, vid):
                raise AppError('E_TASK_STATE', '没有待确认的说法。')
            self.lectures._reviewer(s, lec.course_id)                      # 没有可用的审稿模型时直接报错
            s.execute(update(ClaimProposal).where(ClaimProposal.version_id == vid, ClaimProposal.status == 'proposed')
                      .values(status='reverted', decided_at=utcnow()))    # 上一次没接受的意见作废
            now = utcnow()
            t = Task(kind=self.kind, status='queued', priority=1, progress_total=1, created_by=p.id, created_at=now, updated_at=now)
            s.add(t)
            s.flush()
            v.review_task_id = t.id
            self.lectures._log(s, p, 'lecture.review', f'lecture_version:{vid}', {'task': t.id})
            out = self._view(s, v)
        if self.runner:
            self.runner.notify(self.kind)
        return out

    def get(self, p, vid) -> dict:
        with self.db.tx() as s:
            v, _lec = self.lectures._version(s, p, vid)
            return self._view(s, v)

    def _target(self, s, pr):
        return s.get(Claim, pr.claim_id) if pr.claim_id else s.get(Misconception, pr.misconception_id)

    def _view(self, s, v) -> dict:
        t = s.get(Task, v.review_task_id) if v.review_task_id else None
        items, paras = [], {}
        if t is not None and t.status not in ACTIVE:      # 处理完一整批才给教师过目（U9-11 轮转后不出现半批）
            for pr in s.scalars(select(ClaimProposal).where(ClaimProposal.task_id == t.id).order_by(ClaimProposal.id)):
                c = self._target(s, pr)
                tp = s.get(Topic, c.topic_id)
                d = _l(pr.detail_json, {})
                if tp.section_id not in paras:
                    sec = s.get(Section, tp.section_id)
                    paras[tp.section_id] = SP.paragraphs(sec.text if sec else '')
                pp = paras[tp.section_id]
                src = [n for n in (_l(pr.src_json, None) or _l(c.src_json, []) or []) if isinstance(n, int) and 1 <= n <= len(pp)][:4]
                items.append({'id': pr.id, 'claim_id': c.id, 'kind': 'claim' if pr.claim_id else 'misconception', 'code': c.code,
                              'topic_id': tp.id, 'topic': tp.name, 'before': c.text, 'before_probe': getattr(c, 'probe', None),
                              'action': pr.action, 'outcome': pr.outcome, 'text': pr.text, 'probe': pr.probe, 'reason': pr.reason,
                              'why': d.get('why'), 'status': pr.status, 'to_status': d.get('status'), 'stale': bool(d.get('stale')),
                              'source': [{'n': n, 'text': pp[n - 1]} for n in src]})
        counts = {k: sum(1 for x in items if x['outcome'] == k and x['status'] != 'reverted')
                  for k in ('confirmed', 'rewritten', 'disabled', 'needs_you')}
        return {'version_id': v.id, 'pending': self._pending_count(s, v.id), 'counts': counts, 'items': items,
                'task': {'id': t.id, 'status': t.status, 'done': t.progress_done, 'total': t.progress_total} if t else None,
                'accepted': any(x['status'] == 'accepted' for x in items)}

    # ================================================================ 任务处理器
    def topic(self, task) -> str:
        return f'review:{self._vid(task.id)}'

    def _vid(self, task_id) -> int:
        with self.db.tx() as s:
            return s.scalar(select(LectureVersion.id).where(LectureVersion.review_task_id == task_id))

    def plan(self, task) -> list:
        vid = self._vid(task.id)
        with self.db.tx() as s:
            done = self._done(s, task.id)
            tids = self._pending_topics(s, vid)
        return [Item(t) for t in sorted(set(tids) | done, key=lambda x: (x not in done, x))]

    def _done(self, s, task_id) -> set:
        return set(s.scalars(select(Claim.topic_id).join(ClaimProposal, ClaimProposal.claim_id == Claim.id)
                             .where(ClaimProposal.task_id == task_id).distinct())) | \
            set(s.scalars(select(Misconception.topic_id).join(ClaimProposal, ClaimProposal.misconception_id == Misconception.id)
                          .where(ClaimProposal.task_id == task_id).distinct()))

    def done_keys(self, task) -> set:
        with self.db.tx() as s:
            return {('topic', t) for t in self._done(s, task.id)}

    def run_item(self, task, item: Item):
        vid = self._vid(task.id)
        with self.db.tx() as s:
            t = s.get(Topic, item.arg)
            sec = s.get(Section, t.section_id)
            lec = s.scalar(select(Lecture).join(LectureVersion, LectureVersion.lecture_id == Lecture.id).where(LectureVersion.id == vid))
            cfg = self.lectures._reviewer(s, lec.course_id)
            dom = domain_of(s.get(Course, lec.course_id))
            text = INJ.mask(sec.text or '', _l(sec.injection_ok_json, []))
            source = f'讲义《{lec.title}》{sec.title}'
            cache = _l(t.probe_cache_json, {})
            claims = {c.code: {'id': c.id, 'text': c.text, 'kind': c.kind, 'probe': c.probe, 'reason': c.reason,
                               'src': _l(c.src_json, []), 'stderr': (cache.get(c.code) or {}).get('stderr')}
                      for c in s.scalars(select(Claim).where(Claim.topic_id == t.id, Claim.status == 'pending').order_by(Claim.id))}
            mus = {m.code: {'id': m.id, 'text': m.text, 'reason': m.reason, 'src': _l(m.src_json, []), 'mu': True}
                   for m in s.scalars(select(Misconception).where(Misconception.topic_id == t.id, Misconception.status == 'pending')
                                      .order_by(Misconception.id))}
            exs = {e.code: {'excerpt': e.text, 'source': e.source}
                   for e in s.scalars(select(Excerpt).where(Excerpt.topic_id == t.id, Excerpt.status == 'active'))}
        paras = SP.paragraphs(text)
        numbered = KB.numbered(paras)
        chat = algorithms.llm_shim.chat
        rows = []
        every = {**claims, **mus}
        codes = list(every)
        with call_context('lecture', 2, task_id=task.id), algorithms.llm_shim.use(D.bind(algorithms.llm_shim.current(), dom)):
            for i in range(0, len(codes), RV.BATCH):
                part = {v: every[v] for v in codes[i:i + RV.BATCH]}
                props = RV.propose(chat, cfg, {v: c for v, c in part.items() if not c.get('mu')}, numbered, len(paras),
                                   dom.name, dom.has_code, mus={v: c for v, c in part.items() if c.get('mu')})
                for v, c in part.items():
                    pr = props.get(v)
                    if pr is None:
                        rows.append((c, {'action': 'keep', 'reason': '', 'src': []}, {'outcome': 'needs_you', 'why': '这一条没有拿到处理意见'}))
                        continue
                    docs = {d: x for d, x in exs.items() if d.rsplit('-', 1)[-1] in pr['src']} or exs
                    try:
                        res = RV.verify_proposal(chat, cfg, self.lectures._run, {'code': v, **c}, pr, numbered, text, docs, source, dom.name)
                    except Exception:
                        log.warning('一键处理：%s 验证出错', v, exc_info=True)
                        res = {'outcome': 'needs_you', 'why': '验证这条处理意见时出错'}
                    rows.append((c, pr, res))
        now = utcnow()
        with self.db.tx() as s:
            for c, pr, res in rows:
                detail = {k: res[k] for k in ('status', 'why', 'negation', 'judgement', 'cache') if res.get(k) is not None}
                s.add(ClaimProposal(task_id=task.id, version_id=vid, claim_id=None if c.get('mu') else c['id'],
                                    misconception_id=c['id'] if c.get('mu') else None, action=pr['action'], outcome=res['outcome'],
                                    text=res.get('text') if res.get('text') != c['text'] else None, probe=res.get('probe'),
                                    src_json=_j([int(x) for x in pr.get('src') or []]) if pr.get('src') else None,
                                    value=res.get('value'), reason=pr.get('reason') or None, detail_json=_j(detail),
                                    status='proposed', created_at=now))

    def finalize(self, task) -> dict:
        with self.db.tx() as s:
            v = s.get(LectureVersion, self._vid(task.id))
            return {'review': self._view(s, v)['counts']}

    # ================================================================ 接受与撤回
    def accept(self, p, vid, exclude: list[int]) -> dict:
        with self.db.tx() as s:
            v, lec = self.lectures._version(s, p, vid)
            t = s.get(Task, v.review_task_id) if v.review_task_id else None
            if t is None or t.status in ACTIVE:
                raise AppError('E_TASK_STATE', '处理还没有完成。')
            props = s.scalars(select(ClaimProposal).where(ClaimProposal.task_id == t.id, ClaimProposal.status == 'proposed')
                              .order_by(ClaimProposal.id)).all()
            now, n, topics = utcnow(), 0, set()
            for pr in props:
                if pr.outcome == 'needs_you':
                    continue
                if pr.id in exclude:
                    pr.status, pr.decided_by, pr.decided_at = 'reverted', p.id, now
                    continue
                c = self._target(s, pr)
                if c is None or c.status != 'pending':              # 这一条在此期间已被手动处理
                    d = _l(pr.detail_json, {})
                    pr.status, pr.decided_at, pr.detail_json = 'reverted', now, _j({**d, 'stale': True})
                    continue
                self._apply(s, p, pr, c, now)
                pr.status, pr.decided_by, pr.decided_at = 'accepted', p.id, now
                topics.add(c.topic_id)
                n += 1
            for tid in topics:
                self.lectures._refresh_summary(s, s.get(Topic, tid))
            if n:
                self.lectures._log(s, p, 'lecture.review.accept', f'lecture_version:{vid}', {'task': t.id, 'n': n})
                self.lectures._new_kb_version(s, lec.course_id, f'一键处理待确认 {n} 条', p.id, merge=False)
            return self._view(s, v)

    def _apply(self, s, p, pr, c, now):
        d = _l(pr.detail_json, {})
        if pr.outcome == 'confirmed':
            c.status, c.updated_by, c.updated_at = 'confirmed', p.id, now
            if pr.misconception_id and pr.src_json:                  # 误解：记下能纠正它的段落
                d['src_before'] = c.src_json
                pr.detail_json, c.src_json = _j(d), pr.src_json
            return
        if pr.outcome == 'disabled':
            c.status, c.updated_by, c.updated_at = 'disabled', p.id, now
            return
        t = s.get(Topic, c.topic_id)
        prep, cache = _l(t.prep_json, {}), _l(t.probe_cache_json, {})
        probe = pr.probe if d.get('status') == 'verified_exec' else None
        if d.get('negation'):
            prep.setdefault('negations', {})[c.code] = d['negation']
        if d.get('judgement'):
            prep.setdefault('doc_judgements', {})[c.code] = d['judgement']
        else:
            prep.get('doc_judgements', {}).pop(c.code, None)
        if probe and d.get('cache'):
            cache[c.code] = d['cache']
        else:
            cache.pop(c.code, None)
        t.prep_json, t.probe_cache_json = _j(prep), _j(cache)
        c.status, c.updated_by, c.updated_at = 'superseded', p.id, now
        new = Claim(topic_id=c.topic_id, code=c.code, text=pr.text or c.text, kind='exec' if probe else 'concept', probe=probe,
                    status=d.get('status') or 'confirmed', value=pr.value, reason=None, src_json=pr.src_json or c.src_json,
                    replaces_id=c.id, updated_by=p.id, created_at=now, updated_at=now)
        s.add(new)
        s.flush()
        pr.detail_json = _j({**d, 'new_claim_id': new.id})

    def revert(self, p, pid) -> dict:
        with self.db.tx() as s:
            pr = s.get(ClaimProposal, pid)
            if pr is None:
                raise AppError('E_NOT_FOUND')
            v, lec = self.lectures._version(s, p, pr.version_id)
            if pr.status == 'reverted':
                return self._view(s, v)
            now = utcnow()
            if pr.status == 'proposed':
                pr.status, pr.decided_by, pr.decided_at = 'reverted', p.id, now
                return self._view(s, v)
            c = self._target(s, pr)
            d = _l(pr.detail_json, {})
            if pr.outcome in ('confirmed', 'disabled'):
                if c.status != pr.outcome:
                    raise AppError('E_TASK_STATE', '这一条之后又被改动过，不能撤回。')
                c.status, c.updated_by, c.updated_at = 'pending', p.id, now
                if 'src_before' in d:
                    c.src_json = d['src_before']
            else:
                new = s.get(Claim, d.get('new_claim_id'))
                if new is None or new.status == 'superseded':
                    raise AppError('E_TASK_STATE', '这一条之后又被改动过，不能撤回。')
                new.status, new.updated_by, new.updated_at = 'superseded', p.id, now
                c.status, c.updated_by, c.updated_at = 'pending', p.id, now
                t = s.get(Topic, c.topic_id)
                cache = _l(t.probe_cache_json, {})
                cache.pop(c.code, None)
                t.probe_cache_json = _j(cache)
            pr.status, pr.decided_by, pr.decided_at = 'reverted', p.id, now
            self.lectures._refresh_summary(s, s.get(Topic, c.topic_id))
            self.lectures._log(s, p, 'lecture.review.revert', f'claim_proposal:{pr.id}', {'code': c.code})
            self.lectures._new_kb_version(s, lec.course_id, f'{c.code} 撤回一键处理', p.id)
            return self._view(s, v)
