"""一键处理待确认的说法与误解（第 8 轮 N8-07，DOC-04 3.8.6）。

流程：教师在讲义页点“一键处理” → 后台任务按知识点逐个请审稿模型给出处理意见并逐条验证 → 结果分成
“可以确认 / 已修改 / 建议停用 / 还要你看”四组 → 教师过目后“全部接受”（可先去掉个别条目），一次生成课程知识新版本；
接受后的每一条仍可单独撤回。模型的意见在教师接受之前不改动任何说法。
"""
import json
import logging
import time

from sqlalchemy import func, select, update

import algorithms
from algorithms.agent import domain as D
from algorithms.agent import inject as INJ
from algorithms.kb_builder import build as KB
from algorithms.kb_builder import review as RV
from algorithms.kb_builder import split as SP
from algorithms.kb_builder import verify as VF
from app.core.clock import utcnow
from app.core.errors import AppError
from app.core.llm_gateway import call_context
from app.db.models import Claim, ClaimProposal, Course, Excerpt, Lecture, LectureVersion, Misconception, Section, Task, Topic
from app.services.domain import domain_of

log = logging.getLogger('app.claim_review')
ACTIVE = ('queued', 'running', 'paused')
ACCEPT_KIND = 'claim_accept'
ACCEPT_BATCH = 20                      # 接受时每批生效的条数（U10-01）
SUMMARY_EVERY_S = 5                    # 生效期间讲义统计至多每 5 秒重算一次，生效完再算一次


def _before(ts: str) -> str:
    """ts 往前一秒（时间只精确到秒）。"""
    import datetime as dt
    t = dt.datetime.strptime(ts, '%Y-%m-%dT%H:%M:%SZ') - dt.timedelta(seconds=1)
    return t.strftime('%Y-%m-%dT%H:%M:%SZ')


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
            at = s.get(Task, v.accept_task_id) if v.accept_task_id else None
            if at is not None and at.status in ACTIVE:                  # 上一次的处理意见还在生效（U10-01）
                raise AppError('E_TASK_STATE', '处理意见正在生效，完成后再处理。')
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
        # 先读任务状态再读条目：SQLite 的查询各自取最新数据，这样看到“已结束”时条目一定不比它旧
        at = s.get(Task, v.accept_task_id) if v.accept_task_id else None
        at_status = at.status if at is not None else None
        t = s.get(Task, v.review_task_id) if v.review_task_id else None
        items, paras = [], {}
        if t is not None:                                 # 处理完一整批才给教师过目（U9-11 轮转后不出现半批）；
            q = select(ClaimProposal).where(ClaimProposal.task_id == t.id)   # 再处理一次时，上一次的意见照常显示（R11-02）
            if t.status in ACTIVE:
                q = q.where(ClaimProposal.created_at < t.created_at)
            for pr in s.scalars(q.order_by(ClaimProposal.id)):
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
                              'fallback': bool(d.get('fallback')), 'restored': bool(d.get('restored')),
                              'hold': d.get('hold'), 'fail': d.get('fail'), 'choice': d.get('choice'),
                              'current_id': d.get('new_claim_id') or c.id,
                              'source': [{'n': n, 'text': pp[n - 1]} for n in src]})
        counts = {k: sum(1 for x in items if x['outcome'] == k and x['status'] != 'reverted')
                  for k in ('confirmed', 'rewritten', 'disabled', 'needs_you')}
        counts['fallback'] = sum(1 for x in items if x['fallback'] and x['status'] != 'reverted')
        for h in ('retry', 'suspect'):                    # 这次没处理成、讲义这里可能写错了（R11-02、R11-03）
            counts[h] = sum(1 for x in items if x['hold'] == h and x['status'] == 'proposed')
        accept = None
        if at is not None and t is not None:                  # 接受后分批生效的进度：已生效 n / 共 m 条（U10-01）
            ids = set(self._accept_ids(s, at.id, t.id))
            accept = {'id': at.id, 'status': at_status, 'total': len(ids),
                      'done': sum(1 for x in items if x['id'] in ids and x['status'] != 'proposed')}
        pending = self._pending_count(s, v.id)
        task = {'id': t.id, 'status': t.status, 'done': t.progress_done, 'total': t.progress_total} if t else None
        if t is not None and t.status in ACTIVE:              # 处理进度按条数：已处理 n / 共 m 条（U10-01）；再处理一次只算这些条目
            done = s.scalar(select(func.count()).select_from(ClaimProposal)
                            .where(ClaimProposal.task_id == t.id, ClaimProposal.created_at >= t.created_at)) or 0
            task |= {'done': done, 'total': done + self._todo_count(s, t.id, v.id), 'retry': bool(items)}
        return {'version_id': v.id, 'pending': pending, 'counts': counts, 'items': items, 'task': task,
                'accept': accept, 'accepted': any(x['status'] == 'accepted' for x in items)}

    def _todo_count(self, s, task_id, vid) -> int:
        n = 0
        for M, col in ((Claim, ClaimProposal.claim_id), (Misconception, ClaimProposal.misconception_id)):
            has = select(col).where(ClaimProposal.task_id == task_id, col.is_not(None))
            n += s.scalar(select(func.count()).select_from(M).join(Topic, Topic.id == M.topic_id).join(Section, Section.id == Topic.section_id)
                          .where(Section.version_id == vid, Section.kind == 'body', M.status == 'pending', M.id.not_in(has))) or 0
        return n

    def retry(self, p, vid) -> dict:
        """“这次没处理成”的条目再处理一次（R11-02）：开一个新任务，只处理这些条目；其余意见（含已接受、撤回的）带到新任务里照常显示。
        上一次的失败记录留在原任务里（状态改为作废），diag 可查。"""
        with self.db.tx() as s:
            v, lec = self.lectures._version(s, p, vid)
            old = s.get(Task, v.review_task_id) if v.review_task_id else None
            if old is None or old.status in ACTIVE:
                return self._view(s, v) if old is not None else self._missing()
            at = s.get(Task, v.accept_task_id) if v.accept_task_id else None
            if at is not None and at.status in ACTIVE:
                raise AppError('E_TASK_STATE', '处理意见正在生效，完成后再处理。')
            props = s.scalars(select(ClaimProposal).where(ClaimProposal.task_id == old.id).order_by(ClaimProposal.id)).all()
            again = [pr for pr in props if pr.status == 'proposed' and _l(pr.detail_json, {}).get('hold') == 'retry'
                     and getattr(self._target(s, pr), 'status', None) == 'pending']
            if not again:
                return self._view(s, v)
            self.lectures._reviewer(s, lec.course_id)
            now = utcnow()
            t = Task(kind=self.kind, status='queued', priority=1, progress_total=1, created_by=p.id, created_at=now, updated_at=now)
            s.add(t)
            s.flush()
            ids = {pr.id for pr in again}
            for pr in props:
                if pr.id in ids:
                    pr.status, pr.decided_at = 'reverted', now
                    pr.detail_json = _j({**_l(pr.detail_json, {}), 'retried': t.id})
                else:
                    pr.task_id = t.id
                    if pr.created_at >= now:                  # 带过来的意见算“上一次的”（按创建时间区分，见 _done）
                        pr.created_at = _before(now)
            v.review_task_id = t.id
            self.lectures._log(s, p, 'lecture.review.retry', f'lecture_version:{vid}',
                               {'task': t.id, 'from': old.id, 'n': len(again),
                                'fail': [_l(pr.detail_json, {}).get('fail') for pr in again][:50]})
            out = self._view(s, v)
        if self.runner:
            self.runner.notify(self.kind)
        return out

    @staticmethod
    def _missing():
        raise AppError('E_TASK_STATE', '还没有一键处理过。')

    CHOICES = ('lecture', 'suggested', 'disable')

    def decide(self, p, pid, choice: str) -> dict:
        """“讲义这里可能写错了”的一条，教师选：按讲义（确认原说法）、按建议改、停用（R11-03）。选完立即生效，生成课程知识新版本。"""
        if choice not in self.CHOICES:
            raise AppError('E_VALIDATION', '请选择按讲义、按建议改或停用。')
        with self.db.tx() as s:
            pr = s.get(ClaimProposal, pid)
            if pr is None:
                raise AppError('E_NOT_FOUND')
            v, lec = self.lectures._version(s, p, pr.version_id)
            d = _l(pr.detail_json, {})
            if d.get('hold') != 'suspect' or pr.status != 'proposed':
                raise AppError('E_TASK_STATE', '这一条已经处理过了。')
            at = s.get(Task, v.accept_task_id) if v.accept_task_id else None
            if at is not None and at.status in ACTIVE:
                raise AppError('E_TASK_STATE', '处理意见正在生效，完成后再选。')
            if choice == 'suggested' and not pr.text:
                raise AppError('E_VALIDATION', '这一条没有建议的写法。')
            c = self._target(s, pr)
            if c is None or c.status != 'pending':
                raise AppError('E_TASK_STATE', '这一条之后又被改动过。')
            now = utcnow()
            if choice == 'lecture':
                pr.outcome, pr.text, pr.probe = 'confirmed', None, None
                d['status'] = 'confirmed'
            elif choice == 'disable':
                pr.outcome = 'disabled'
            else:
                pr.outcome = 'rewritten'
                d['status'] = 'verified_exec' if pr.probe and d.get('cache') else 'confirmed'
            d['choice'] = choice
            pr.detail_json = _j(d)
            self._apply(s, p, pr, c, now)
            pr.status, pr.decided_by, pr.decided_at = 'accepted', p.id, now
            self.lectures._refresh_summary(s, s.get(Topic, c.topic_id))
            self.lectures._log(s, p, 'lecture.review.decide', f'claim_proposal:{pr.id}', {'code': c.code, 'choice': choice})
            self.lectures._new_kb_version(s, lec.course_id, f'{c.code} { {"lecture": "按讲义", "suggested": "按建议改", "disable": "停用"}[choice]}',
                                          p.id)
            return self._view(s, v)

    # ================================================================ 任务处理器
    def topic(self, task) -> str:
        return f'review:{self._vid(task.id)}'

    def _vid(self, task_id) -> int:
        with self.db.tx() as s:
            return s.scalar(select(LectureVersion.id).where(LectureVersion.review_task_id == task_id))

    def plan(self, task) -> list:
        """工作项是知识点：这次运行里已经处理过的，加上还有待确认条目没有处理意见的（再处理一次时只有后者，R11-02）。"""
        vid = self._vid(task.id)
        with self.db.tx() as s:
            done = self._done(s, task)
            todo = self._todo_topics(s, task.id, vid)
        return [Item(t) for t in sorted(todo | done, key=lambda x: (x not in done, x))]

    def _done(self, s, task) -> set:
        """这次运行里写过处理意见的知识点（再处理一次时，从上一次带过来的意见不算）。"""
        out = set()
        for M, col in ((Claim, ClaimProposal.claim_id), (Misconception, ClaimProposal.misconception_id)):
            out |= set(s.scalars(select(M.topic_id).join(ClaimProposal, col == M.id)
                                 .where(ClaimProposal.task_id == task.id, ClaimProposal.created_at >= task.created_at).distinct()))
        return out

    def _todo_topics(self, s, task_id, vid) -> set:
        """还有待确认条目、但这一任务里没有它的处理意见的知识点。"""
        out = set()
        for M, col in ((Claim, ClaimProposal.claim_id), (Misconception, ClaimProposal.misconception_id)):
            has = select(col).where(ClaimProposal.task_id == task_id, col.is_not(None))
            out |= set(s.scalars(select(Topic.id).join(Section, Section.id == Topic.section_id).join(M, M.topic_id == Topic.id)
                                 .where(Section.version_id == vid, Section.kind == 'body', M.status == 'pending', M.id.not_in(has))
                                 .distinct()))
        return out

    def done_keys(self, task) -> set:
        vid = self._vid(task.id)
        with self.db.tx() as s:
            return {('topic', t) for t in self._done(s, task) - self._todo_topics(s, task.id, vid)}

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
            had_c = select(ClaimProposal.claim_id).where(ClaimProposal.task_id == task.id, ClaimProposal.claim_id.is_not(None))
            had_m = select(ClaimProposal.misconception_id).where(ClaimProposal.task_id == task.id,
                                                                 ClaimProposal.misconception_id.is_not(None))
            claims = {c.code: {'id': c.id, 'text': c.text, 'kind': c.kind, 'probe': c.probe, 'reason': c.reason,
                               'src': _l(c.src_json, []), 'stderr': (cache.get(c.code) or {}).get('stderr')}
                      for c in s.scalars(select(Claim).where(Claim.topic_id == t.id, Claim.status == 'pending', Claim.id.not_in(had_c))
                                         .order_by(Claim.id))}
            mus = {m.code: {'id': m.id, 'text': m.text, 'reason': m.reason, 'src': _l(m.src_json, []), 'mu': True}
                   for m in s.scalars(select(Misconception).where(Misconception.topic_id == t.id, Misconception.status == 'pending',
                                                                  Misconception.id.not_in(had_m)).order_by(Misconception.id))}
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
                diag = {}
                props = self._propose(chat, cfg, part, numbered, len(paras), dom, diag)
                fail = {v: diag.get('error') or 'missing' for v in part if v not in props}
                for v in list(fail):                         # 没拿到意见的单条再问一次（R11-02）
                    d1 = {}
                    one = self._propose(chat, cfg, {v: part[v]}, numbered, len(paras), dom, d1)
                    if v in one:
                        props[v] = one[v]
                        del fail[v]
                    else:
                        fail[v] = d1.get('error') or 'missing'
                for v, c in part.items():
                    pr = props.get(v)
                    if pr is None:
                        rows.append((c, {'action': 'keep', 'reason': '', 'src': []}, RV.unprocessed('propose', fail[v])))
                        continue
                    docs = {d: x for d, x in exs.items() if d.rsplit('-', 1)[-1] in pr['src']} or exs
                    claim = {'code': v, **c}
                    try:
                        res = RV.verify_proposal(chat, cfg, self.lectures._run, claim, pr, numbered, text, docs, source, dom.name)
                        res = RV.settle(chat, cfg, claim, pr, res, numbered, dom.name)   # 二次处理（U10-01）
                    except RV.CheckFailed as e:              # 核对没做成：不停用，留着再处理一次（R11-02）
                        res = RV.unprocessed(e.step, e.kind)
                    except Exception:
                        log.warning('一键处理：%s 核对出错', v, exc_info=True)
                        res = RV.unprocessed('verify', 'error', 1)
                    rows.append((c, pr, RV.final_check(claim, res)))
        now = utcnow()
        with self.db.tx() as s:
            for c, pr, res in rows:
                detail = {k: res[k] for k in ('status', 'why', 'negation', 'judgement', 'cache', 'fallback', 'settled', 'hold', 'fail')
                          if res.get(k) is not None}
                action = pr['action'] if pr['action'] != 'suspect' else ('rewrite' if pr.get('text') else 'keep')
                src = res.get('src') or pr.get('src')
                s.add(ClaimProposal(task_id=task.id, version_id=vid, claim_id=None if c.get('mu') else c['id'],
                                    misconception_id=c['id'] if c.get('mu') else None, action=action, outcome=res['outcome'],
                                    text=res.get('text') if res.get('text') != c['text'] else None, probe=res.get('probe'),
                                    src_json=_j([int(x) for x in src]) if src else None,
                                    value=res.get('value'), reason=pr.get('reason') or None, detail_json=_j(detail),
                                    status='proposed', created_at=now))

    @staticmethod
    def _propose(chat, cfg, part, numbered, n_paras, dom, diag=None):
        return RV.propose(chat, cfg, {v: c for v, c in part.items() if not c.get('mu')}, numbered, n_paras,
                          dom.name, dom.has_code, mus={v: c for v, c in part.items() if c.get('mu')}, diag=diag)

    def finalize(self, task) -> dict:
        with self.db.tx() as s:
            v = s.get(LectureVersion, self._vid(task.id))
            return {'review': self._view(s, v)['counts']}

    # ================================================================ 接受与撤回
    def accept(self, p, vid, exclude: list[int]) -> dict:
        """接受处理意见（U10-01）：去掉教师勾掉的，其余交给后台任务分批生效（每批 ACCEPT_BATCH 条，短事务），
        全部生效后生成一次课程知识新版本。生效期间不能再次一键处理或接受；失败可续跑，已生效的保留。"""
        with self.db.tx() as s:
            v, _lec = self.lectures._version(s, p, vid)
            t = s.get(Task, v.review_task_id) if v.review_task_id else None
            if t is None or t.status in ACTIVE:
                raise AppError('E_TASK_STATE', '处理还没有完成。')
            at = s.get(Task, v.accept_task_id) if v.accept_task_id else None
            if at is not None and at.status in ACTIVE:                  # 正在生效：不重复接受
                return self._view(s, v)
            resume = at is not None and at.status in ('failed', 'paused') and self._accept_ids(s, at.id, t.id)
            if not resume:
                props = s.scalars(select(ClaimProposal).where(ClaimProposal.task_id == t.id, ClaimProposal.status == 'proposed')
                                  .order_by(ClaimProposal.id)).all()
                now, todo = utcnow(), []
                for pr in props:
                    if pr.id in exclude:
                        pr.status, pr.decided_by, pr.decided_at = 'reverted', p.id, now
                    elif pr.outcome != 'needs_you':
                        todo.append(pr)
                if not todo:
                    return self._view(s, v)
                at = Task(kind=ACCEPT_KIND, status='queued', priority=0, progress_total=len(todo), created_by=p.id,
                          created_at=now, updated_at=now)
                s.add(at)
                s.flush()
                for pr in todo:
                    pr.detail_json = _j({**_l(pr.detail_json, {}), 'accept_task': at.id})
                v.accept_task_id = at.id
                self.lectures._log(s, p, 'lecture.review.accept', f'lecture_version:{vid}', {'task': t.id, 'accept_task': at.id,
                                                                                            'n': len(todo)})
            aid = at.id
        if resume:
            self.runner.resume(aid)
        elif self.runner:
            self.runner.notify(ACCEPT_KIND)
        with self.db.tx() as s:
            return self._view(s, s.get(LectureVersion, vid))

    def _accept_ids(self, s, accept_id, review_id) -> list[int]:
        """这次接受要生效的处理意见编号（含已生效的），按编号排序。"""
        return [pr.id for pr in s.scalars(select(ClaimProposal).where(ClaimProposal.task_id == review_id).order_by(ClaimProposal.id))
                if _l(pr.detail_json, {}).get('accept_task') == accept_id]

    def restore(self, p, vid) -> dict:
        """“先停用”的一组全部恢复（U10-01）：没能确认而先停用的条目改为确认，生成一次课程知识新版本。
        说法里混进了核对说明的不恢复（R10S-01）。"""
        with self.db.tx() as s:
            v, lec = self.lectures._version(s, p, vid)
            at = s.get(Task, v.accept_task_id) if v.accept_task_id else None
            if at is not None and at.status in ACTIVE:
                raise AppError('E_TASK_STATE', '处理意见正在生效，完成后再恢复。')
            now, n, topics = utcnow(), 0, set()
            for pr in s.scalars(select(ClaimProposal).where(ClaimProposal.version_id == vid, ClaimProposal.status == 'accepted',
                                                            ClaimProposal.outcome == 'disabled')):
                d = _l(pr.detail_json, {})
                c = self._target(s, pr)
                if not d.get('fallback') or d.get('restored') or c is None or c.status != 'disabled':
                    continue
                if VF.meta_talk(c.text):                    # 说法里混进了核对说明的不恢复（R10S-01）
                    continue
                c.status, c.updated_by, c.updated_at = 'confirmed', p.id, now
                pr.detail_json = _j({**d, 'restored': True})
                topics.add(c.topic_id)
                n += 1
            if n:
                for tid in topics:
                    self.lectures._refresh_summary(s, s.get(Topic, tid))
                self.lectures._log(s, p, 'lecture.review.restore', f'lecture_version:{vid}', {'n': n})
                self.lectures._new_kb_version(s, lec.course_id, f'恢复先停用的 {n} 条', p.id)
            return self._view(s, v)

    def _apply(self, s, p, pr, c, now):
        d = _l(pr.detail_json, {})
        if pr.outcome == 'confirmed':
            c.status, c.updated_by, c.updated_at = 'confirmed', p.id, now
            if pr.misconception_id and pr.src_json:                  # 误解：记下能纠正它的段落
                d['src_before'] = c.src_json
                pr.detail_json, c.src_json = _j(d), pr.src_json
            if pr.misconception_id and pr.text:                      # 误解：去掉核对说明后的文字（R10S-06）
                d['text_before'] = c.text
                pr.detail_json, c.text = _j(d), pr.text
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
                if 'text_before' in d:
                    c.text = d['text_before']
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


class ClaimAcceptHandler:
    """接受处理意见的后台任务（U10-01）：每个工作项生效一批处理意见（短事务），全部完成后生成一次课程知识新版本。
    已被手动处理过的条目跳过并标出；失败续跑时跳过已生效的。"""
    kind = ACCEPT_KIND
    parallelism = 1
    progress_every = 1

    def __init__(self, reviews: ClaimReviewService):
        self.r = reviews
        self.db, self.lectures = reviews.db, reviews.lectures
        self._summarized: dict[int, float] = {}

    def _version(self, s, task_id):
        return s.scalar(select(LectureVersion).where(LectureVersion.accept_task_id == task_id))

    def topic(self, task) -> str:
        with self.db.tx() as s:
            return f'accept:{self._version(s, task.id).id}'

    def _ids(self, s, task):
        v = self._version(s, task.id)
        return v, self.r._accept_ids(s, task.id, v.review_task_id)

    def plan(self, task) -> list:
        with self.db.tx() as s:
            _v, ids = self._ids(s, task)
        return [Batch(ids[i:i + ACCEPT_BATCH]) for i in range(0, len(ids), ACCEPT_BATCH)]

    def done_keys(self, task) -> set:
        with self.db.tx() as s:
            _v, ids = self._ids(s, task)
            left = set(s.scalars(select(ClaimProposal.id).where(ClaimProposal.id.in_(ids or [-1]), ClaimProposal.status == 'proposed')))
        return {('batch', ids[i]) for i in range(0, len(ids), ACCEPT_BATCH) if not left & set(ids[i:i + ACCEPT_BATCH])}

    def run_item(self, task, item):
        with self.db.tx() as s:
            who = _Who(task.created_by)
            now, topics = utcnow(), set()
            for pr in s.scalars(select(ClaimProposal).where(ClaimProposal.id.in_(item.arg), ClaimProposal.status == 'proposed')
                                .order_by(ClaimProposal.id)):
                c = self.r._target(s, pr)
                if c is None or c.status != 'pending':              # 这一条在此期间已被手动处理
                    pr.status, pr.decided_at, pr.detail_json = 'reverted', now, _j({**_l(pr.detail_json, {}), 'stale': True})
                    continue
                self.r._apply(s, who, pr, c, now)
                pr.status, pr.decided_by, pr.decided_at = 'accepted', who.id, now
                topics.add(c.topic_id)
            vids = set(s.scalars(select(Section.version_id).join(Topic, Topic.section_id == Section.id)
                                 .where(Topic.id.in_(topics or [-1]))))
        now = time.monotonic()
        if vids and now - self._summarized.get(task.id, 0) >= SUMMARY_EVERY_S:
            self._summarized[task.id] = now
            self._summarize(vids)

    def _summarize(self, vids):
        """重算讲义版本的统计：先在只读事务里算好，再用一个短事务写回，不在写锁里做整份讲义的统计（大讲义时要好几秒）。"""
        for vid in vids:
            with self.db.tx() as s:
                summ = self.lectures._summary(s, vid)
            with self.db.tx() as s:
                v = s.get(LectureVersion, vid)
                if v is not None and v.summary_json:
                    v.summary_json = _j(summ)

    def finalize(self, task) -> dict:
        self._summarized.pop(task.id, None)
        with self.db.tx() as s:
            v, _ids = self._ids(s, task)
        self._summarize({v.id})
        with self.db.tx() as s:
            v, ids = self._ids(s, task)
            n = s.scalar(select(func.count()).select_from(ClaimProposal).where(ClaimProposal.id.in_(ids or [-1]),
                                                                              ClaimProposal.status == 'accepted')) or 0
            lec = s.get(Lecture, v.lecture_id)
            if n:
                self.lectures._new_kb_version(s, lec.course_id, f'一键处理待确认 {n} 条', task.created_by, merge=False)
            return {'accepted': n}


class Batch:
    __slots__ = ('arg', 'key')

    def __init__(self, ids):
        self.arg, self.key = list(ids), ('batch', ids[0])


class _Who:
    """后台任务里代表发起接受的教师（_apply 只用到 id）。"""
    __slots__ = ('id',)

    def __init__(self, uid):
        self.id = uid
