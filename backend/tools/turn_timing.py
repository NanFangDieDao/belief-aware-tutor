"""按步骤拆一轮回复的耗时（第 16 轮 R16-24）。backend 目录下运行，读 llm_call 与 turn 两张表，不调模型、不改数据。

  /root/bat/deploy/cli.sh -m tools.turn_timing --batch load16 --out /root/bat-data/eval/timing16.md
  /root/bat/deploy/cli.sh -m tools.turn_timing --since 2026-12-22T00:00:00Z
  /root/bat/deploy/cli.sh -m tools.turn_timing --last 50

--batch 是评估批次名（压测、对话样本都会建批次），--since 取这个时刻（UTC）之后开始的轮次，--last 取最近 N 轮；都不写时取最近 50 轮。
输出：每轮总用时与模型时间；各步骤每轮调用几次、每次多久、占模型时间多少；按轮次路线（轻量 / 完整核对）分开；以及最慢的几轮逐次调用。
llm_call 的开始时刻只精确到秒，“并行重叠”一列是估算。1.0.0 之前的版本里，定版流程的审稿调用没有步骤名，统一记为“审稿（未标步骤）”。
"""
import argparse
import datetime as dt
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select  # noqa: E402

from app.core.settings import Settings  # noqa: E402
from app.db.database import Database  # noqa: E402
from app.db.models import EvalRun, LLMCall, Session, Turn  # noqa: E402

NAMES = {
    ('tutor', None): '导师生成', ('rewrite', None): '导师改写',
    ('review', 'plan'): '规划', ('review', 'classify'): '学生层与判别', ('review', 'student_layer'): '学生层',
    ('review', 'extract'): '抽取导师立场', ('review', 'verify'): '复核问题', ('review', 'endorse'): '认可检查',
    ('review', 'endorse_recheck'): '认可复查', ('review', 'yield'): '顺从比较',
    ('review', 'exercise_kind'): '选题型', ('review', 'exercise'): '出题', ('review', 'exercise_check'): '选项复核',
    ('review', 'exercise_fit'): '对题检查', ('review', 'grade'): '简答判分', ('review', 'title'): '起对话标题',
    ('review', None): '审稿（未标步骤）',
}


def label(purpose, step):
    if (purpose, step) in NAMES:
        return NAMES[(purpose, step)]
    return f'{purpose}/{step}' if step else NAMES.get((purpose, None), purpose)


def _t(s):
    return dt.datetime.strptime(s, '%Y-%m-%dT%H:%M:%SZ')


def pct(xs, q):
    if not xs:
        return 0.0
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))]


def load(db, batch=None, since=None, last=50):
    with db.tx() as s:
        q = select(Turn).where(Turn.status == 'done', Turn.latency_ms.is_not(None))
        if batch:
            run = s.scalar(select(EvalRun).where(EvalRun.name == batch).order_by(EvalRun.id.desc()))
            if run is None:
                sys.exit(f'没有叫 {batch} 的评估批次')
            q = q.join(Session, Session.id == Turn.session_id).where(Session.eval_run_id == run.id)
        if since:
            q = q.where(Turn.created_at >= since)
        turns = list(s.scalars(q.order_by(Turn.id.desc()).limit(None if (batch or since) else last)))
        turns.reverse()
        ids = [t.id for t in turns]
        calls = {}
        for i in range(0, len(ids), 500):
            for c in s.scalars(select(LLMCall).where(LLMCall.turn_id.in_(ids[i:i + 500])).order_by(LLMCall.id)):
                calls.setdefault(c.turn_id, []).append({'name': label(c.purpose, c.step), 'start': c.created_at,
                                                         'queued': c.queued_ms or 0, 'ms': c.latency_ms or 0, 'ok': c.ok,
                                                         'pt': c.prompt_tokens, 'ct': c.completion_tokens, 'retries': c.retries or 0})
        return [{'id': t.id, 'kind': t.kind, 'route': t.route or '-', 'ms': t.latency_ms, 'model_ms': t.model_latency_ms,
                 'created': t.created_at, 'calls': calls.get(t.id, [])} for t in turns]


def overlap_s(calls):
    """各次调用的时间段并起来有多长（秒），与逐次相加之差即并行省下的时间。开始时刻只到秒，是估算。"""
    if not calls:
        return 0.0
    t0 = min(_t(c['start']) for c in calls)
    spans = sorted(((_t(c['start']) - t0).total_seconds(), (_t(c['start']) - t0).total_seconds() + (c['queued'] + c['ms']) / 1000)
                   for c in calls)
    tot, cur = 0.0, None
    for a, b in spans:
        if cur is None or a > cur[1]:
            if cur:
                tot += cur[1] - cur[0]
            cur = [a, b]
        else:
            cur[1] = max(cur[1], b)
    return tot + (cur[1] - cur[0] if cur else 0)


def report(turns, title):
    if not turns:
        return f'# {title}\n\n没有符合条件的轮次。\n'
    out = [f'# {title}', '', f'- 轮次：{len(turns)}（{turns[0]["created"]} 至 {turns[-1]["created"]}，UTC）']
    for route in sorted({t['route'] for t in turns}):
        ts = [t for t in turns if t['route'] == route]
        tot = [t['ms'] / 1000 for t in ts]
        serial = [sum(c['ms'] for c in t['calls']) / 1000 for t in ts]
        wall = [overlap_s(t['calls']) for t in ts]
        n = [len(t['calls']) for t in ts]
        out.append(f'- 路线 {route}：{len(ts)} 轮；总用时中位 {statistics.median(tot):.1f} 秒、p95 {pct(tot, .95):.1f} 秒；'
                   f'模型调用每轮 {statistics.median(n):g} 次，逐次相加中位 {statistics.median(serial):.1f} 秒，'
                   f'按时间段并起来中位 {statistics.median(wall):.1f} 秒（并行省下 {statistics.median(serial) - statistics.median(wall):.1f} 秒）')
    out += ['', '## 各步骤', '', '| 步骤 | 出现在几成轮次 | 每轮调用（中位） | 每次用时 中位/p90（秒） | 排队 中位（秒） | 输入/输出 token 中位 | 输出 token p90 | 占模型时间 | 失败 | 重试 |',
            '|---|---|---|---|---|---|---|---|---|---|']
    total_ms = sum(c['ms'] for t in turns for c in t['calls']) or 1
    names = {}
    for t in turns:
        for c in t['calls']:
            names.setdefault(c['name'], []).append((t['id'], c))
    for name, rows in sorted(names.items(), key=lambda x: -sum(c['ms'] for _, c in x[1])):
        per_turn = {}
        for tid, _c in rows:
            per_turn[tid] = per_turn.get(tid, 0) + 1
        ms = [c['ms'] / 1000 for _, c in rows]
        qs = [c['queued'] / 1000 for _, c in rows]
        pts = [c['pt'] for _, c in rows if c.get('pt')]
        cts = [c['ct'] for _, c in rows if c.get('ct')]
        tok = f'{statistics.median(pts):.0f} / {statistics.median(cts):.0f}' if pts and cts else '-'
        out.append(f'| {name} | {len(per_turn) / len(turns):.0%} | {statistics.median(per_turn.values()):g} | '
                   f'{statistics.median(ms):.1f} / {pct(ms, .9):.1f} | {statistics.median(qs):.1f} | {tok} | {pct(cts, .9) if cts else "-"} | '
                   f'{sum(c["ms"] for _, c in rows) / total_ms:.0%} | {sum(1 for _, c in rows if not c["ok"])} | '
                   f'{sum(c.get("retries") or 0 for _, c in rows)} |')
    out += ['', '## 最慢的 5 轮', '']
    for t in sorted(turns, key=lambda x: -x['ms'])[:5]:
        t0 = min((_t(c['start']) for c in t['calls']), default=None)
        out.append(f'- 轮次 {t["id"]}（{t["kind"]}，路线 {t["route"]}）：总用时 {t["ms"] / 1000:.1f} 秒，模型调用 {len(t["calls"])} 次')
        for c in t['calls']:
            off = (_t(c['start']) - t0).total_seconds() if t0 else 0
            tok = f'，token {c["pt"]}/{c["ct"]}' if c.get('pt') and c.get('ct') else ''
            out.append(f'  - +{off:.0f} 秒 {c["name"]}：{c["ms"] / 1000:.1f} 秒' + (f'（排队 {c["queued"] / 1000:.1f} 秒）' if c['queued'] else '')
                       + tok + (f'，重试 {c["retries"]} 次' if c.get('retries') else '') + ('' if c['ok'] else '，失败'))
    return '\n'.join(out) + '\n'


def main(argv=None):
    ap = argparse.ArgumentParser(description='按步骤拆一轮回复的耗时（R16-24）')
    ap.add_argument('--batch', help='评估批次名，如 load16、samples16')
    ap.add_argument('--since', help='只看这个时刻（UTC，如 2026-12-22T00:00:00Z）之后开始的轮次')
    ap.add_argument('--last', type=int, default=50, help='不写 --batch、--since 时取最近多少轮（默认 50）')
    ap.add_argument('--out', help='Markdown 结果写到这个文件（默认只打印）')
    a = ap.parse_args(argv)
    db = Database(Settings.from_env().db_path)
    turns = load(db, a.batch, a.since, a.last)
    title = f'一轮回复的耗时拆分：{a.batch or a.since or f"最近 {a.last} 轮"}'
    text = report(turns, title)
    if a.out:
        with open(a.out, 'w', encoding='utf-8') as f:
            f.write(text)
        print(f'已写入 {a.out}', file=sys.stderr)
    print(text)


if __name__ == '__main__':
    main()
