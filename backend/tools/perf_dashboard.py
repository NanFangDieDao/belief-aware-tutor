"""学情页性能测试（NFR-PERF-04，TC-066）：生成 3 万条轮次的合成数据，启动应用，以教师身份测学情页与对话记录、学生列表的加载时间。

用法（backend 目录下）：python tools/perf_dashboard.py [--turns 30000] [--data /tmp/bat-perf] [--port 8790]
判定：学情页同时发出的四个请求（概况、常见误解、薄弱章节、讲义未覆盖的提问）全部返回的时间 ≤ 2 秒（首次加载，无缓存）。
合成数据只用于测性能：60 天内 150 名学生，每段对话约 8 轮，事件、误解估计、立场账本与练习提交按真实使用的比例生成；
示例讲义与课程知识版本由应用启动时导入。
"""
import argparse
import concurrent.futures as cf
import datetime as dt
import json
import os
import random
import socket
import subprocess
import sys
import tempfile
import time

import httpx
import yaml

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND)


def iso(t):
    return t.strftime('%Y-%m-%dT%H:%M:%SZ')


def generate(data, n_turns, seed=7):
    os.environ['BAT_DATA_DIR'] = data
    from sqlalchemy import insert

    from app.core.settings import Settings
    from app.db import models as M
    from app.db.database import Database
    from app.services.auth import AuthService
    st = Settings.from_env()
    db = Database(st.db_path)
    rnd = random.Random(seed)
    units = sorted(os.listdir(os.path.join(st.kb_dir, 'units')))
    graph = {}
    for u in units:
        with open(os.path.join(st.kb_dir, 'units', u, 'graph.yaml'), encoding='utf-8') as f:
            graph[u] = yaml.safe_load(f)
    now = dt.datetime.now(dt.UTC).replace(microsecond=0)
    t_start = now - dt.timedelta(days=60)
    with db.tx() as s:
        c = M.Course(name='Python 程序设计', unit_ids_json=json.dumps(units), created_at=iso(t_start))
        s.add(c)
        s.flush()
        auth = AuthService(db)
        teacher = dict(zip(('login_name', 'invite_code'), auth.create_user(s, 'teacher', c.id, batch='perf'), strict=True))
        m = M.Model(name='perf', base_url='http://127.0.0.1:9/v1', model_name='perf', endpoint_key='perf', source='local',
                    created_at=iso(t_start))
        s.add(m)
        s.flush()
        cfg = M.CourseConfig(course_id=c.id, version=1, tutor_model_id=m.id, reviewer_model_id=m.id, guard_level='scheduled',
                             created_by=1, created_at=iso(t_start))
        s.add(cfg)
        s.flush()
        cid, mid, cfg_id = c.id, m.id, cfg.id
    students = []
    with db.tx() as s:
        for i in range(150):
            u = M.User(login_name=f'S{i + 1:03d}', display_name=f'S{i + 1:03d}', role='student', secret_hash='-', created_at=iso(t_start))
            s.add(u)
            s.flush()
            s.add(M.CourseMember(course_id=cid, user_id=u.id, role='student', created_at=iso(t_start)))
            s.add(M.Invite(user_id=u.id, course_id=cid, batch='perf', created_by=u.id, created_at=iso(t_start)))
            students.append(u.id)
    sess_rows, turn_rows, ev_rows, mu_rows, st_rows, ex_rows, sub_rows = [], [], [], [], [], [], []
    current = {}
    sid = tid = 0
    while tid < n_turns:
        sid += 1
        uid = rnd.choice(students)
        unit = rnd.choice(units)
        g = graph[unit]
        nodes, mus = list(g['nodes']), list(g['misconceptions'])
        start = t_start + dt.timedelta(seconds=rnd.uniform(0, 60 * 86400))
        k = min(rnd.randint(4, 12), n_turns - tid)
        t = start
        for seq in range(1, k + 1):
            tid += 1
            t += dt.timedelta(seconds=rnd.uniform(30, 240))
            route = rnd.choices(['full', 'light', 'escalated'], [4, 5, 1])[0]
            turn_rows.append({'id': tid, 'session_id': sid, 'seq': seq, 'status': 'done', 'student_text': '合成数据', 'prompt_version': 'perf',
                              'utt_type': rnd.choices(['question', 'evidence', 'pressure', 'both'], [5, 2, 2, 1])[0], 'route': route,
                              'final_text': '合成数据', 'created_at': iso(t), 'finished_at': iso(t + dt.timedelta(seconds=12)),
                              'explicit_correction': int(rnd.random() < 0.05), 'n_rewrites': rnd.choice([0, 0, 0, 1, 2]),
                              'unresolved': 0, 'uncovered': int(rnd.random() < 0.08), 'latency_ms': rnd.randint(3000, 25000)})
            if rnd.random() < 0.3:
                ev_rows.append({'course_id': cid, 'session_id': sid, 'turn_id': tid, 'unit_id': unit,
                                'type': rnd.choice(['drift_blocked', 'explicit_fix', 'contradiction', 'hold', 'uncovered']),
                                'node_id': rnd.choice(nodes), 'detail_json': '{}', 'created_at': iso(t)})
            for mu in rnd.sample(mus, min(len(mus), rnd.randint(1, 2))):
                lv = round(rnd.random(), 3)
                mu_rows.append({'session_id': sid, 'turn_id': tid, 'seq': seq, 'mu_id': mu, 'level': lv})
                current[(uid, mu)] = (lv, tid, iso(t))
            if rnd.random() < 0.1:
                ex_rows.append({'id': len(ex_rows) + 1, 'session_id': sid, 'turn_id': tid, 'title': '合成练习', 'statement': '合成数据',
                                'starter_code': 'pass', 'tests_json': '[]', 'reference': 'pass', 'difficulty': '基础', 'attempts': 1,
                                'status': 'ready', 'prompt_version': 'perf', 'created_at': iso(t)})
                for _ in range(rnd.randint(1, 3)):
                    ok = rnd.randint(0, 3)
                    sub_rows.append({'exercise_id': len(ex_rows), 'user_id': uid, 'turn_id': tid, 'code': 'pass', 'passed': ok,
                                     'total': 3, 'results_json': '[]', 'created_at': iso(t)})
            for node in rnd.sample(nodes, 3):
                st_rows.append({'session_id': sid, 'turn_id': tid, 'seq': seq, 'node_id': node, 'stance': rnd.choice([-1, -0.5, 0.5, 1])})
        sess_rows.append({'id': sid, 'user_id': uid, 'course_id': cid, 'unit_id': unit, 'config_id': cfg_id, 'guard_level': 'scheduled',
                          'tutor_model_id': mid, 'reviewer_model_id': mid, 'origin': 'live', 'n_turns': k, 'title': g.get('name') or unit,
                          'started_at': iso(start), 'last_active_at': iso(t)})
    cur_rows = [{'user_id': u, 'course_id': cid, 'mu_id': mu, 'level': lv, 'active': int(lv >= 0.5), 'last_turn_id': t_, 'updated_at': ts}
                for (u, mu), (lv, t_, ts) in current.items()]
    with db.tx() as s:
        for table, rows in ((M.Session, sess_rows), (M.Turn, turn_rows), (M.Event, ev_rows), (M.StudentMu, mu_rows),
                            (M.StanceEntry, st_rows), (M.StudentMuCurrent, cur_rows), (M.Exercise, ex_rows), (M.Submission, sub_rows)):
            for i in range(0, len(rows), 5000):
                s.execute(insert(table), rows[i:i + 5000])
    db.dispose()
    print(f'合成数据：对话 {len(sess_rows)}，轮次 {len(turn_rows)}，事件 {len(ev_rows)}，误解估计 {len(mu_rows)}，立场账本 {len(st_rows)}，'
          f'练习 {len(ex_rows)}，提交 {len(sub_rows)}', flush=True)
    return teacher, cid


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--turns', type=int, default=30000)
    ap.add_argument('--data', default=None)
    ap.add_argument('--port', type=int, default=0)
    ap.add_argument('--repeat', type=int, default=3)
    args = ap.parse_args()
    data = args.data or tempfile.mkdtemp(prefix='bat-perf-')
    t0 = time.time()
    teacher, cid = generate(data, args.turns)
    print(f'生成用时 {time.time() - t0:.0f} 秒；数据目录 {data}', flush=True)
    port = args.port or free_port()
    env = {**os.environ, 'BAT_DATA_DIR': data, 'BAT_SANDBOX_BACKEND': 'subprocess', 'BAT_LOG_DIR': '-'}
    p = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'app.main:app', '--port', str(port), '--log-level', 'warning'], cwd=BACKEND, env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(300):
            try:
                socket.create_connection(('127.0.0.1', port), timeout=0.3).close()
                break
            except OSError:
                time.sleep(0.2)
        base = f'http://127.0.0.1:{port}/api/v1'
        c = httpx.Client(base_url=base, headers={'X-Requested-With': 'fetch'}, timeout=60)
        c.post('/auth/login', json=teacher).raise_for_status()
        page = [f'/courses/{cid}/insights/{x}' for x in ('overview', 'misconceptions', 'weak-sections', 'uncovered')]
        others = {'对话记录': f'/courses/{cid}/conversations', '对话记录（改写过）': f'/courses/{cid}/conversations?rewritten=true',
                  '学生列表': f'/courses/{cid}/students'}

        def timed(path, params=None):
            t = time.perf_counter()
            r = c.get(path, params=params)
            r.raise_for_status()
            return time.perf_counter() - t

        rows = []
        today = (dt.datetime.now(dt.UTC) + dt.timedelta(hours=8)).date()
        for label, params in (('最近 7 天', None), ('最近 30 天', {'from': str(today - dt.timedelta(days=29)), 'to': str(today)})):
            for i in range(args.repeat):
                t = time.perf_counter()
                with cf.ThreadPoolExecutor(len(page)) as ex:
                    parts = list(ex.map(timed, page, [params] * len(page)))
                rows.append((f'学情（{label}）' + ('，首次' if i == 0 else f'，第 {i + 1} 次'), time.perf_counter() - t, parts))
        for name, path in others.items():
            rows.append((name, timed(path), []))
        print('\n| 页面 | 全部返回（秒） | 各请求（秒） |\n| --- | --- | --- |')
        for name, total, parts in rows:
            print(f'| {name} | {total:.3f} | {" / ".join(f"{x:.3f}" for x in parts) or "—"} |')
        worst = max(t for n, t, _ in rows if n.startswith('学情'))
        print(f'\n判定（NFR-PERF-04，3 万条轮次下学情页 ≤ 2 秒）：最慢 {worst:.3f} 秒 → {"满足" if worst <= 2 else "不满足"}')
    finally:
        p.terminate()
        p.wait(timeout=10)


if __name__ == '__main__':
    main()
