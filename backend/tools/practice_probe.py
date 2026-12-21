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
from app.core.settings import Settings                          # noqa: E402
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
    ex, meta, tried, used = make_fitting(cfg, sandbox, name, name, '基础', snippets, paras, request, domain,
                                         pick['kinds'][:2], [])
    return {'pick': pick['kinds'][:2], 'source': pick.get('source'), 'ex': ex, 'used': used, 'tried': tried, 'meta': meta}


def one_line(ex):
    t = ' '.join((ex.get('statement') or ex.get('title') or '').split())
    return (t[:70] + '…') if len(t) > 70 else t


def cell(x):
    return str(x).replace('|', '｜').replace('\n', ' ')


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

    def sandbox(code, timeout_s):
        r = sandbox_client.run(code, timeout_s)
        return {'ok': r.ok, 'stdout': r.stdout, 'stderr': r.stderr, 'timeout': r.timeout}

    class Chat:                                     # 带上课程领域，出题提示词按领域替换（与对话中一致）
        def __call__(self, c, m):
            return llm_ref.chat(c, m)
    chat = Chat()
    chat.domain = domain

    rows, counts = [], {}
    t0 = time.monotonic()
    with llm.use(chat):
        for i, sec in enumerate(sections, 1):
            print(f'[{i}/{len(sections)}] {sec["title"]}', file=sys.stderr, flush=True)
            try:
                r = probe(cfg, sandbox, domain, sec)
            except Exception as e:  # noqa: BLE001
                rows.append((sec, '—', f'出错：{type(e).__name__}', '—', ''))
                continue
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
           f'- 课程有代码：{"是" if domain.has_code else "否"}',
           f'- 节数：{len(rows)}，用时 {int(time.monotonic() - t0)} 秒',
           '- 题型分布：' + '，'.join(f'{k} {v}' for k, v in sorted(counts.items(), key=lambda x: -x[1])), '',
           '| # | 讲义 | 节 | 选的题型（依次） | 出的题型 | 题目一句话 | 对题检查 |',
           '|---|---|---|---|---|---|---|']
    for i, (sec, kind, line, fit, picked) in enumerate(rows, 1):
        out.append(f'| {i} | {cell(sec["lecture"])} | {cell(sec["title"])} | {cell(picked)} | {cell(kind)} | {cell(line)} | {cell(fit)} |')
    text = '\n'.join(out) + '\n'
    if a.out:
        with open(a.out, 'w', encoding='utf-8') as f:
            f.write(text)
        print(f'已写入 {a.out}', file=sys.stderr)
    print(text)


if __name__ == '__main__':
    main()
