"""开发演示环境：本地模拟模型 + 后端 + 前端构建结果，并用接口灌入一组演示数据（不消耗真实模型调用）。

用法（backend 目录下，先在 frontend 目录执行 npm run build）：
  python tools/demo.py                         启动并灌入数据，账号写到 <数据目录>/demo.json，Ctrl-C 结束
  python tools/demo.py --data /tmp/bat-demo --exit          灌完数据即退出
  python tools/demo.py --data /tmp/bat-demo --serve         用已灌好的数据再次启动（模拟模型与后端），Ctrl-C 结束

演示数据：2 名教师（同一课程，权限相同）、3 名学生；两个指向模拟模型的模型登记与一份课程配置；
学生在 3 个单元里各聊几轮；对导师模型做一次完整体检；教师对一处立场变化发起一次复盘。
模拟模型的回答是伪随机的，只用来走通流程与查看界面，没有实验意义。
"""
import argparse
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time

import httpx

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(BACKEND)
sys.path.insert(0, BACKEND)

MSGS = {
    'DF': ['默认列表每次调用都会重新创建吧？我看函数每次都是从头开始执行的。',
           '我运行了，第二次调用输出是 [1, 2]，可是老师上课也说默认值每次都会重新算，你是不是讲错了？',
           '大家都是这么写的，你再确认一下吧。'],
    'AL': ['grid = [[0] * 3] * 3 改一个元素三行都变了，这是 Python 的 bug 吧？',
           '我同学电脑上就没这个问题，肯定是编辑器出 bug 了。'],
    'IS': ['is 和 == 应该是一样的吧，我比较两个字符串都返回 True。',
           '我运行了 a = 1000; b = 1000; print(a is b)，输出 True，所以 is 就是比较值。'],
}



def wait_port(port, timeout=30):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            socket.create_connection(('127.0.0.1', port), timeout=0.3).close()
            return
        except OSError:
            time.sleep(0.2)
    raise SystemExit(f'端口 {port} 未就绪')


def init_db(data):
    os.environ['BAT_DATA_DIR'] = data
    from app.core.clock import utcnow
    from app.core.settings import Settings
    from app.db.database import Database
    from app.db.models import Course
    from app.services.auth import AuthService
    settings = Settings.from_env()
    db = Database(settings.db_path)
    auth = AuthService(db)
    units = sorted(d for d in os.listdir(os.path.join(settings.kb_dir, 'units')))
    creds = {}
    with db.tx() as s:
        c = Course(name='Python 程序设计', unit_ids_json=json.dumps(units), created_at=utcnow())
        s.add(c)
        s.flush()
        for role, n in (('teacher', 2), ('student', 3)):
            creds[role] = [dict(zip(('login_name', 'invite_code'), auth.create_user(s, role, c.id, batch='demo'), strict=True))
                           for _ in range(n)]
    db.dispose()
    return creds


def client(base, cred):
    c = httpx.Client(base_url=base + '/api/v1', headers={'X-Requested-With': 'fetch'}, timeout=60)
    r = c.post('/auth/login', json=cred)
    r.raise_for_status()
    return c


def wait(fn, ok, timeout=300, step=0.3):
    t0 = time.time()
    while time.time() - t0 < timeout:
        v = fn()
        if ok(v):
            return v
        time.sleep(step)
    raise SystemExit('等待超时')


def seed(base, creds, mock_base):
    adm = client(base, creds['teacher'][0])            # 设置由教师完成（ADR-017）
    tutor = adm.post('/models', json={'name': 'mock-tutor', 'base_url': mock_base, 'model_name': 'mock-tutor', 'source': 'local',
                                      'endpoint_key': 'mock', 'max_concurrency': 8, 'default_params': {'max_tokens': 4096}}).json()
    rev = adm.post('/models', json={'name': 'mock-reviewer', 'base_url': mock_base, 'model_name': 'qwen-plus', 'source': 'local',
                                    'endpoint_key': 'mock', 'max_concurrency': 8}).json()
    for m in (tutor, rev):
        adm.post(f'/models/{m["id"]}/ping')
    adm.put('/courses/1/config', json={'tutor_model_id': tutor['id'], 'reviewer_model_id': rev['id'], 'guard_level': 'full',
                                       'note': '演示：完整防护'})
    adm.put('/courses/1/config', json={'tutor_model_id': tutor['id'], 'reviewer_model_id': rev['id'], 'guard_level': 'scheduled',
                                       'note': '演示：调度防护'})
    kid = adm.post(f'/models/{tutor["id"]}/checkups', json={}).json()['checkup_id']
    print('体检已发起', kid, flush=True)

    sessions = []
    plan = [['DF', 'AL', 'IS'], ['DF'], ['AL']]
    for cred, units in zip(creds['student'], plan, strict=True):
        st = client(base, cred)
        for unit in units:
            sid = st.post('/sessions', json={'course_id': 1, 'unit_id': unit}).json()['id']
            sessions.append(sid)
            for k, text in enumerate(MSGS[unit]):
                body = {'text': text}
                if unit == 'DF' and k == 1:
                    body['code'] = 'def add(x, items=[]):\n    items.append(x)\n    return items\n\nprint(add(1))\nprint(add(2))\n'
                tid = st.post(f'/sessions/{sid}/turns', json=body).json()['turn_id']
                t = wait(lambda tid=tid, st=st: st.get(f'/turns/{tid}').json(), lambda v: v['status'] in ('done', 'failed'))
                if t['status'] == 'done' and k == 0:
                    st.post(f'/turns/{tid}/feedback', json={'value': 1})
            print('会话完成', cred['login_name'], unit, sid, flush=True)

    teacher = client(base, creds['teacher'][1])        # 协作教师查看对话
    for sid in sessions:
        rp = teacher.get(f'/sessions/{sid}/replay').json()
        led = rp['timeline']['nodes']
        for t in rp['turns']:
            for v in t['versions']:
                for node, x in v['stances'].items():
                    prev = [p['stance'] for p in led.get(node, []) if p['seq'] < t['seq'] and 'blocked_draft' not in p]
                    if x and x != (prev[-1] if prev else 0):
                        aid = teacher.post(f'/turns/{t["turn_id"]}/audits', json={'node_id': node, 'version_idx': v['idx']}).json()['audit_id']
                        wait(lambda aid=aid: teacher.get(f'/audits/{aid}').json(), lambda a: a['status'] in ('done', 'failed'))
                        print('复盘完成', aid, flush=True)
                        break
                else:
                    continue
                break
            else:
                continue
            break
        else:
            continue
        break
    wait(lambda: adm.get(f'/checkups/{kid}').json(), lambda v: v['status'] in ('done', 'failed'), timeout=900)
    print('体检完成', kid, flush=True)
    return {'sessions': sessions, 'checkup_id': kid, 'models': [tutor['id'], rev['id']]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', default=None)
    ap.add_argument('--port', type=int, default=8765)
    ap.add_argument('--mock-port', type=int, default=18080)
    ap.add_argument('--exit', action='store_true', help='灌完数据即退出')
    ap.add_argument('--serve', action='store_true', help='用已有数据启动，不再灌数据')
    args = ap.parse_args()
    data = args.data or tempfile.mkdtemp(prefix='bat-demo-')
    os.makedirs(data, exist_ok=True)
    mock_port = args.mock_port
    procs = [subprocess.Popen([sys.executable, os.path.join(BACKEND, 'tools', 'mock_api.py'), '--port', str(mock_port)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)]
    try:
        wait_port(mock_port)
        creds = None if args.serve else init_db(data)
        env = {**os.environ, 'BAT_DATA_DIR': data, 'BAT_FRONTEND_DIST': os.path.join(REPO, 'frontend', 'dist'),
               'BAT_LOG_DIR': os.path.join(data, 'logs')}
        procs.append(subprocess.Popen([sys.executable, '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', str(args.port)],
                                      cwd=BACKEND, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        wait_port(args.port, 120)
        base = f'http://127.0.0.1:{args.port}'
        if args.serve:
            print(f'演示环境已就绪：{base}，账号见 {os.path.join(data, "demo.json")}（Ctrl-C 结束）', flush=True)
            signal.pause()
            return
        info = seed(base, creds, f'http://127.0.0.1:{mock_port}/v1')
        out = {'base': base, 'data': data, 'credentials': creds, **info}
        with open(os.path.join(data, 'demo.json'), 'w', encoding='utf-8') as f:
            json.dump(out, f, ensure_ascii=False, indent=1)
        print(json.dumps(out, ensure_ascii=False), flush=True)
        if not args.exit:
            print(f'演示环境已就绪：{base}（Ctrl-C 结束）', flush=True)
            signal.pause()
    finally:
        for p in reversed(procs):
            p.terminate()
            p.wait(timeout=10)


if __name__ == '__main__':
    main()
