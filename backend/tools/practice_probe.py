"""逐节出题检查（R16-01，TC-223）：用课程配置的审稿模型给讲义每一节各出一道练一练，列出题型、题目与对题检查结果。

出题走的是学生端“练一练”的同一段代码（选题型 → 出题 → 对题检查 → 不对题换最接近的题型），
只是不经过对话：每节当成学生第一次在这一节练习。结果写成 Markdown 表格，交审查逐条核对题型与知识点是否对得上。

用法（服务器上，经 deploy/cli.sh 带上 .env 里的模型密钥）：
  /root/bat/deploy/cli.sh -m tools.practice_probe                                  # 列出课程，看编号
  /root/bat/deploy/cli.sh -m tools.practice_probe --course 1 --out /root/practice-probe.md
  /root/bat/deploy/cli.sh -m tools.practice_probe --course 1 --lecture 3 --limit 10   # 只看一份讲义的前 10 节

不写库、不建会话；只读取讲义章节与课程的模型配置。
"""
import argparse
import os
import statistics
import sys
import time

from sqlalchemy import select

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from algorithms import llm_ref                                  # noqa: E402
from algorithms import llm_shim as llm                          # noqa: E402
from algorithms.agent import practice as PR                     # noqa: E402
from algorithms.agent.orchestrator import make_fitting          # noqa: E402
from app.core.sandbox_client import SandboxClient, make_backend  # noqa: E402
from app.core.settings import BACKEND, Settings                 # noqa: E402
from app.db.database import Database                            # noqa: E402
from app.db.models import Chunk, Course, CourseConfig, Lecture, Model, Section  # noqa: E402
from app.services.domain import domain_of                       # noqa: E402
from app.services.guard import review_cfg                       # noqa: E402


def _course(s, ref):
    if ref.isdigit():
        return s.get(Course, int(ref))
    return s.scalar(select(Course).where(Course.name == ref))


def load(db, course_ref, lecture_id=None):
    """读出课程、领域、审稿模型配置与各节的讲义段落。"""
    with db.tx() as s:
        c = _course(s, course_ref)
        if c is None:
            sys.exit(f'找不到课程：{course_ref}')
        conf = s.scalar(select(CourseConfig).where(CourseConfig.course_id == c.id).order_by(CourseConfig.version.desc()).limit(1))
        if conf is None:
            sys.exit('这门课程还没有选模型')
        cfg = {**review_cfg(s.get(Model, conf.reviewer_model_id)), 'purpose': 'review'}
        q = select(Lecture).where(Lecture.course_id == c.id, Lecture.status == 'active', Lecture.current_version_id.is_not(None))
        if lecture_id:
            q = q.where(Lecture.id == lecture_id)
        sections = []
        for lec in s.scalars(q.order_by(Lecture.id)):
            for sec in s.scalars(select(Section).where(Section.version_id == lec.current_version_id, Section.kind == 'body')
                                 .order_by(Section.n)):
                paras = [ch.text for ch in s.scalars(select(Chunk).where(Chunk.section_id == sec.id).order_by(Chunk.n))]
                paras = [p for p in paras if (p or '').strip()] or [sec.text]
                sections.append({'lecture': lec.title, 'title': sec.title, 'paras': paras[:8]})
        return c.name, domain_of(c), cfg, sections


def probe(cfg, sandbox, domain, sec, request='来一道练习'):
    name = sec['title']
    paras = sec['paras']
    snippets = '\n\n'.join(paras)[:3000]
    pick = PR.pick_kinds(cfg, name, paras, request, domain, recent=[])
    kinds = PR.try_kinds(pick['kinds'])
    ex, meta, tried, used = make_fitting(cfg, sandbox, name, name, '基础', snippets, paras, request, domain, kinds, [])
    return {'pick': kinds, 'source': pick.get('source'), 'ex': ex, 'used': used, 'tried': tried, 'meta': meta}


def one_line(ex):
    t = ' '.join((ex.get('statement') or ex.get('title') or '').split())
    return (t[:70] + '…') if len(t) > 70 else t


def cell(x):
    return str(x).replace('|', '｜').replace('\n', ' ')


STEP_NAMES = {'exercise_kind': '选题型', 'exercise': '出题', 'exercise_fit': '对题检查', 'exercise_check': '选项复核'}


def timing(cost):
    """每节用时与模型调用次数的中位数、最大值，以及各步骤的总用时（R16-12）。"""
    if not cost:
        return []
    secs = [c[0] for c in cost]
    ns = [len(c[1]) for c in cost]
    by = {}
    for _t, calls in cost:
        for step, dt in calls:
            n, tot = by.get(step, (0, 0.0))
            by[step] = (n + 1, tot + dt)
    slow = sum(1 for x in secs if x > 40)
    return [f'- 每节用时：中位数 {statistics.median(secs):.1f} 秒，最长 {max(secs):.1f} 秒；超过 40 秒的 {slow} 节',
            f'- 每节模型调用：中位数 {statistics.median(ns):g} 次，最多 {max(ns)} 次',
            '- 各步骤：' + '，'.join(f'{STEP_NAMES.get(k, k)} {n} 次共 {tot:.0f} 秒（平均 {tot / n:.1f} 秒）'
                                    for k, (n, tot) in sorted(by.items(), key=lambda x: -x[1][1]))]


def main(argv=None):
    ap = argparse.ArgumentParser(description='逐节出题检查')
    ap.add_argument('--course', help='课程编号或课程名；不写时列出课程')
    ap.add_argument('--lecture', type=int, help='只看这一份讲义（讲义编号）')
    ap.add_argument('--limit', type=int, help='只看前 N 节')
    ap.add_argument('--out', help='Markdown 结果写到这个文件（默认只打印）')
    a = ap.parse_args(argv)

    settings = Settings.from_env()
    db = Database(settings.db_path)
    if not a.course:
        with db.tx() as s:
            for c in s.scalars(select(Course).order_by(Course.id)):
                n = len(list(s.scalars(select(Lecture.id).where(Lecture.course_id == c.id, Lecture.status == 'active'))))
                print(f'{c.id}\t{c.name}\t讲义 {n} 份')
        return
    cname, domain, cfg, sections = load(db, a.course, a.lecture)
    if a.limit:
        sections = sections[:a.limit]
    sandbox_client = SandboxClient(make_backend(settings.sandbox_backend), 1, settings.sandbox_queue_timeout_s,
                                   settings.sandbox_timeout_s)
    # 应用启动时会先做沙箱自检、通过后才放行运行代码；探针原来漏了这一步，编程题全都“暂时不能运行代码”（R16-23）
    rep = sandbox_client.self_test(BACKEND)
    print(f'沙箱自检（{rep.backend}）：{"通过" if rep.ok else "未通过"}', file=sys.stderr, flush=True)

    def sandbox(code, timeout_s):
        r = sandbox_client.run(code, timeout_s)
        return {'ok': r.ok, 'stdout': r.stdout, 'stderr': r.stderr, 'timeout': r.timeout}

    class Chat:                                     # 带上课程领域，出题提示词按领域替换（与对话中一致）；逐次记下调用的步骤和用时（R16-12）
        def __init__(self):
            self.calls = []

        def __call__(self, c, m):
            t = time.monotonic()
            try:
                return llm_ref.chat(c, m)
            finally:
                self.calls.append((c.get('step') or '其他', time.monotonic() - t))
    chat = Chat()
    chat.domain = domain

    rows, counts, cost = [], {}, []
    t0 = time.monotonic()
    with llm.use(chat):
        for i, sec in enumerate(sections, 1):
            print(f'[{i}/{len(sections)}] {sec["title"]}', file=sys.stderr, flush=True)
            chat.calls, ts = [], time.monotonic()
            try:
                r = probe(cfg, sandbox, domain, sec)
            except Exception as e:  # noqa: BLE001
                rows.append((sec, '—', '出错：' + ('模型调用超时' if 'timeout' in type(e).__name__.lower() else str(e)[:80] or '模型调用失败'), '—', ''))
                continue
            finally:
                cost.append((time.monotonic() - ts, list(chat.calls)))
            ex = r['ex']
            if ex is None:
                fit = '没出成：' + '；'.join(f'{PR.KIND_NAMES.get(k, k)}（{why[:60]}）' for k, why in r['tried'])
                rows.append((sec, '不出题', '导师改为讲解', fit, '、'.join(PR.KIND_NAMES.get(k, k) for k in r['pick'])))
                counts['不出题'] = counts.get('不出题', 0) + 1
                continue
            kind = PR.KIND_NAMES.get(r['used'], r['used'])
            fit = '通过' if not r['tried'] else '通过（先出的' + PR.KIND_NAMES.get(r['tried'][0][0], '') + '没用上：' + r['tried'][0][1][:60] + '）'
            rows.append((sec, kind, one_line(ex), fit, '、'.join(PR.KIND_NAMES.get(k, k) for k in r['pick'])))
            counts[kind] = counts.get(kind, 0) + 1

    out = [f'# 逐节出题检查：{cname}', '',
           f'- 模型：{cfg["model"]}（课程配置的审稿模型）',
           f'- 课程有代码：{"是" if domain.has_code else "否"}；沙箱自检：{"通过" if rep.ok else "未通过"}（{rep.backend}）',
           f'- 节数：{len(rows)}，用时 {int(time.monotonic() - t0)} 秒',
           '- 题型分布：' + '，'.join(f'{k} {v}' for k, v in sorted(counts.items(), key=lambda x: -x[1])),
           *timing(cost), '',
           '| # | 讲义 | 节 | 选的题型（依次） | 出的题型 | 题目一句话 | 对题检查 | 用时（秒） | 模型调用 |',
           '|---|---|---|---|---|---|---|---|---|']
    for i, (sec, kind, line, fit, picked) in enumerate(rows, 1):
        sec_t, calls = cost[i - 1] if i <= len(cost) else (0, [])
        out.append(f'| {i} | {cell(sec["lecture"])} | {cell(sec["title"])} | {cell(picked)} | {cell(kind)} | {cell(line)} | {cell(fit)} '
                   f'| {sec_t:.1f} | {len(calls)} |')
    text = '\n'.join(out) + '\n'
    if a.out:
        with open(a.out, 'w', encoding='utf-8') as f:
            f.write(text)
        print(f'已写入 {a.out}', file=sys.stderr)
    print(text)


if __name__ == '__main__':
    main()
