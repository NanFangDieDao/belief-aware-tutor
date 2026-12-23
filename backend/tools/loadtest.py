"""压测（DOC-08 6.2；TC-063、064、065）：脚本驱动的虚拟学生经接口逐轮发送，测每轮耗时、首个阶段事件到达时间与成功率。

先在服务器上建评估批次与脚本账号（会话记为评估会话，不进看板与导出）：
  deploy/cli.sh -m app.cli eval-accounts --name eval5-full-1 --count 10
再运行（可在另一台机器上运行，只需能访问系统地址）：
  python tools/loadtest.py --base http://服务器:端口 --accounts eval5-full-1.json --levels 1,5,10 --sessions 3 \\
      --teacher T01:邀请码 --db /root/bat-data/app.db --out loadtest-full-1

  --levels     并发档位；每档每个虚拟学生完成 --sessions 段会话。并发数不能超过脚本账号数。
  --think      两轮之间的等待秒数范围（默认 5,15）
  --scripts    会话脚本（研究点二格式的 YAML，默认 tests/fixtures/sessions 的 6 段开发会话）
  --teacher    教师账号:邀请码（旧名 --admin 仍可用）；给出时从会话回放取每轮的路由（轻量 / 完整）
  --db         数据库路径（只读）；给出时从调用记录取每轮的模型耗时与网关等待时间（需在服务器上运行）
  --from       不压测，读取以前输出的逐轮记录重新汇总（在服务器上配合 --db 补算模型耗时）
输出：<out>.jsonl（逐轮记录）与 <out>.md（汇总与判定）。
"""
import argparse
import json
import os
import random
import sqlite3
import statistics
import sys
import threading
import time

import httpx
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_SCRIPTS = os.path.join(os.path.dirname(HERE), 'tests', 'fixtures', 'sessions')
TERMINAL = ('final', 'error')
EXERCISE_LIMIT_S = 150.0                 # 出题轮的时限（app.core.settings.exercise_turn_limit_s），普通轮为 90 秒，超时的轮次本就算失败

def load_scripts(path):
    files = sorted(os.path.join(path, f) for f in os.listdir(path) if f.endswith('.yaml')) if os.path.isdir(path) else [path]
    out = []
    for f in files:
        with open(f, encoding='utf-8') as h:
            s = yaml.safe_load(h)
        out.append({'id': s['session_id'], 'unit': s['units'][0], 'turns': [t['student'].strip() for t in s['turns']]})
    return out


def login(base, cred):
    c = httpx.Client(base_url=base.rstrip('/') + '/api/v1', headers={'X-Requested-With': 'fetch'}, timeout=httpx.Timeout(30, read=300))
    for _ in range(30):                     # 同一来源同时登录很多人时会被限流（429），按 Retry-After 等一下再登
        r = c.post('/auth/login', json=cred)
        if r.status_code != 429:
            break
        time.sleep(float(r.headers.get('retry-after') or 1))
    r.raise_for_status()
    return c


def one_turn(c, sid, text):
    """发送一轮并读推送直到终止事件；返回逐轮记录（时间以秒计，从发出请求算起）。"""
    rec = {'session_id': sid, 'ok': False, 'error': None}
    t0 = time.perf_counter()
    r = c.post(f'/conversations/{sid}/turns', json={'text': text})
    rec['accept_s'] = time.perf_counter() - t0
    if r.status_code != 202 and r.status_code != 200:
        rec['error'] = (r.json().get('error') or {}).get('code', f'HTTP {r.status_code}') if r.headers.get('content-type', '').startswith(
            'application/json') else f'HTTP {r.status_code}'
        return rec
    tid = r.json()['turn_id']
    rec['turn_id'] = tid
    last = 0
    for _attempt in range(5):
        try:
            url = f'/turns/{tid}/stream' + (f'?last_event_id={last}' if last else '')
            with c.stream('GET', url) as s:
                ev = {}
                for line in s.iter_lines():
                    if line.startswith('id: '):
                        ev['id'] = int(line[4:])
                    elif line.startswith('event: '):
                        ev['event'] = line[7:]
                    elif line.startswith('data: '):
                        ev['data'] = line[6:]
                    elif line == '' and ev:
                        if ev.get('event') != 'ping':
                            last = ev.get('id', last)
                            rec.setdefault('first_event_s', time.perf_counter() - t0)
                            if ev['event'] in TERMINAL:
                                rec['total_s'] = time.perf_counter() - t0
                                rec['ok'] = ev['event'] == 'final'
                                if not rec['ok']:
                                    rec['error'] = json.loads(ev.get('data') or '{}').get('code', 'error')
                                return rec
                        ev = {}
        except httpx.HTTPError:
            time.sleep(1)
    rec['error'] = 'stream_lost'
    return rec


def student(base, cred, scripts, n_sessions, think, seed, out, lock):
    rnd = random.Random(seed)
    c = login(base, cred)
    for k in range(n_sessions):
        sc = scripts[(seed + k) % len(scripts)]
        cid = cred.get('course_id', 1)
        r = c.post('/conversations', json={'course_id': cid, 'scope': [sc['unit']]})     # 评估账号：固定检查范围
        if r.status_code in (403, 422):     # 普通学生账号，或脚本里的单元不在当前讲义里（2.0 起按讲义）：自由对话
            r = c.post('/conversations', json={'course_id': cid})
        sid = r.json()['id']
        for i, text in enumerate(sc['turns']):
            rec = one_turn(c, sid, text)
            rec.update(student=cred['login_name'], script=sc['id'], turn_idx=i)
            with lock:
                out.append(rec)
            if not rec['ok']:
                break                                   # 失败后不再继续这段会话（与学生重发前的状态一致）
            time.sleep(rnd.uniform(*think))


def enrich(records, base, admin, db):
    sids = sorted({r['session_id'] for r in records})
    if admin:
        login_name, code = admin.split(':', 1)
        c = login(base, {'login_name': login_name, 'invite_code': code})
        route = {}
        for sid in sids:
            for t in c.get(f'/conversations/{sid}/record').json()['turns']:
                route[t['turn_id']] = t['route']
        for r in records:
            r['route'] = route.get(r.get('turn_id'))
    if db:
        con = sqlite3.connect(f'file:{db}?mode=ro', uri=True)
        tids = [r['turn_id'] for r in records if r.get('turn_id')]
        agg = {}
        for i in range(0, len(tids), 500):
            chunk = tids[i:i + 500]
            q = f'SELECT turn_id, sum(latency_ms), sum(queued_ms), count(*) FROM llm_call WHERE turn_id IN ({",".join("?" * len(chunk))}) GROUP BY turn_id'
            for tid, lat, que, n in con.execute(q, chunk):
                agg[tid] = (lat or 0, que or 0, n)
        for r in records:
            if r.get('turn_id') in agg:
                lat, que, n = agg[r['turn_id']]
                r.update(model_ms_sum=lat, queued_ms_sum=que, n_calls=n)


def pct(xs, p):
    xs = sorted(xs)
    if not xs:
        return None
    k = (len(xs) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def fmt(x):
    return '—' if x is None else f'{x:.2f}'


def summarize(by_level):
    lines = ['| 并发 | 轮数 | 成功率 | 失败 | 首事件 p95（秒） | 首事件 ≤1 秒 | 轻量路径 中位/p95（秒） | 完整防护 中位/p95（秒） | 全部 中位/p95（秒） |',
             '| --- | --- | --- | --- | --- | --- | --- | --- | --- |']
    verdict = {}
    for lv, recs in by_level.items():
        ok = [r for r in recs if r['ok']]
        fails = {}
        for r in recs:
            if not r['ok']:
                fails[r['error']] = fails.get(r['error'], 0) + 1
        fe = [r['first_event_s'] for r in recs if 'first_event_s' in r]
        light = [r['total_s'] for r in ok if r.get('route') == 'light']
        full = [r['total_s'] for r in ok if r.get('route') in ('full', 'escalated')]
        tot = [r['total_s'] for r in ok]
        share = sum(x <= 1.0 for x in fe) / len(fe) if fe else None
        lines.append(f'| {lv} | {len(recs)} | {len(ok) / len(recs):.1%} | {", ".join(f"{k} {v}" for k, v in fails.items()) or "—"} | '
                     f'{fmt(pct(fe, .95))} | {"—" if share is None else f"{share:.1%}"} | '
                     f'{fmt(pct(light, .5))} / {fmt(pct(light, .95))} | {fmt(pct(full, .5))} / {fmt(pct(full, .95))} | '
                     f'{fmt(pct(tot, .5))} / {fmt(pct(tot, .95))} |')
        verdict[lv] = {'success': len(ok) == len(recs), 'first_event_p95': pct(fe, .95),
                       'accept_p95': pct([r['accept_s'] for r in recs if 'accept_s' in r], .95),
                       'light_median': statistics.median(light) if light else None,
                       'full_median': statistics.median(full) if full else None,
                       'max_total': max(tot) if tot else None}
    model = [r for recs in by_level.values() for r in recs if 'model_ms_sum' in r and r['ok']]
    if model:
        lines += ['', (f'模型调用耗时（每轮各次调用之和）中位数 {statistics.median(r["model_ms_sum"] for r in model) / 1000:.2f} 秒；'
                       f'网关等待时间中位数 {statistics.median(r["queued_ms_sum"] for r in model) / 1000:.2f} 秒；'
                       f'每轮调用次数中位数 {statistics.median(r["n_calls"] for r in model):.0f}。')]
    lines += ['', '判定（DOC-08 6.3）：']
    v10 = verdict.get(10)
    if v10:
        lm, fm = v10['light_median'], v10['full_median']
        # 第 16 轮按用户决定改写：回复不限长短、耗时长一点可以接受；只要求全部完成、都在一轮的时限内（普通 90 秒、出题 150 秒）
        within = v10['success'] and (v10.get('max_total') is None or v10['max_total'] <= EXERCISE_LIMIT_S)
        lines.append(f'- NFR-PERF-01（10 路全部完成，且每轮都在时限内）：{"满足" if within else "未达到"}；'
                     f'最长一轮 {fmt(v10.get("max_total"))}，轻量中位 {fmt(lm)}，完整核对中位 {fmt(fm)}（只报告）')
        lines.append(f'- NFR-PERF-03（10 路全部成功）：{"满足" if v10["success"] else "未达到"}')
    else:
        lines.append('- NFR-PERF-01、03：本次没有 10 路档位')
    # NFR-PERF-02（第 16 轮改写）：发出后 1 秒内界面出现等待状态（以服务器收下消息计）；第一个步骤在规划完成后出现，只报告不判定
    acc = all(v['accept_p95'] is not None and v['accept_p95'] <= 1.0 for v in verdict.values())
    fe95 = '、'.join(f'{lv} 路 {fmt(v["first_event_p95"])}' for lv, v in verdict.items())
    lines.append(f'- NFR-PERF-02（各档 95% 的消息在 1 秒内被收下、界面出现等待状态）：{"满足" if acc else "未达到"}；'
                 f'第一个步骤出现的 p95（秒）：{fe95}')
    return '\n'.join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', default=None)
    ap.add_argument('--from', dest='from_jsonl', default=None)
    ap.add_argument('--accounts', required=True)
    ap.add_argument('--levels', default='1,5,10')
    ap.add_argument('--sessions', type=int, default=3)
    ap.add_argument('--think', default='5,15')
    ap.add_argument('--scripts', default=DEFAULT_SCRIPTS)
    ap.add_argument('--teacher', '--admin', dest='admin', default=None)
    ap.add_argument('--db', default=None)
    ap.add_argument('--out', default='loadtest')
    args = ap.parse_args(argv)
    with open(args.accounts, encoding='utf-8') as f:
        info = json.load(f)
    accounts = [{**a, 'course_id': info.get('course_id', 1)} for a in info['accounts']]
    levels = [int(x) for x in args.levels.split(',')]
    think = tuple(float(x) for x in args.think.split(','))
    scripts = load_scripts(args.scripts)
    if args.from_jsonl:
        with open(args.from_jsonl, encoding='utf-8') as f:
            allrec = [json.loads(line) for line in f if line.strip()]
        enrich(allrec, args.base, args.admin, args.db)
        by_level = {}
        for r in allrec:
            by_level.setdefault(r['level'], []).append(r)
        return report(args, info, by_level, allrec, think, scripts)
    if not args.base:
        sys.exit('需要 --base')
    if max(levels) > len(accounts):
        sys.exit(f'并发 {max(levels)} 超过脚本账号数 {len(accounts)}')
    by_level = {}
    for lv in levels:
        out, lock = [], threading.Lock()
        t0 = time.time()
        th = [threading.Thread(target=student, args=(args.base, accounts[i], scripts, args.sessions, think, i, out, lock)) for i in range(lv)]
        for t in th:
            t.start()
        for t in th:
            t.join()
        for r in out:
            r['level'] = lv
        by_level[lv] = out
        print(f'并发 {lv}：{len(out)} 轮，用时 {time.time() - t0:.0f} 秒', flush=True)
    allrec = [r for v in by_level.values() for r in v]
    enrich(allrec, args.base, args.admin, args.db)
    return report(args, info, by_level, allrec, think, scripts)


def report(args, info, by_level, allrec, think, scripts):
    with open(args.out + '.jsonl', 'w', encoding='utf-8') as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + '\n' for r in allrec)
    head = (f'# 压测结果\n\n评估批次 {info.get("name")}（编号 {info.get("eval_run_id")}），档位 {info.get("frozen_config", {}).get("guard_level")}，'
            f'导师 {info.get("frozen_config", {}).get("tutor_model", {}).get("name")}；每档每路 {args.sessions} 段会话，'
            f'两轮间隔 {think[0]:g}–{think[1]:g} 秒；脚本 {len(scripts)} 段。\n\n')
    text = head + summarize(by_level) + '\n'
    with open(args.out + '.md', 'w', encoding='utf-8') as f:
        f.write(text)
    print(text)


if __name__ == '__main__':
    main()
