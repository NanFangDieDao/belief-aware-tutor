"""开发演示环境：本地模拟模型 + 后端 + 前端构建结果，并用接口灌入一组演示数据（不消耗真实模型调用）。

用法（backend 目录下，先在 frontend 目录执行 npm run build）：
  python tools/demo.py                         启动并灌入数据，账号写到 <数据目录>/demo.json，Ctrl-C 结束
  python tools/demo.py --data /tmp/bat-demo --exit          灌完数据即退出
  python tools/demo.py --data /tmp/bat-demo --serve         用已灌好的数据再次启动（模拟模型与后端），Ctrl-C 结束

演示数据：2 名教师（同一课程，权限相同）、3 名学生；两个指向模拟模型的模型登记与一份课程配置；
学生围绕讲义的几个章节各聊几轮并做一道练习；对导师模型做一次完整体检；教师对一处导师表态的变化做一次“分析原因”。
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


SOLUTION = 'def add(x, items=None):\n    if items is None:\n        items = []\n    items.append(x)\n    return items\n'

DEMO_LECTURE = '''# 第 4 章 函数

## 4.3 函数的默认参数

默认参数的值在执行 def 语句时求值一次。之后每次调用都使用同一个对象。把列表或字典写成默认值时，修改会在调用之间累积。

```python
def append_to(x, lst=[]):
    lst.append(x)
    return lst
```

常见的写法是把默认值设为 None，在函数体内再创建新的列表。

## 4.4 关键字参数

关键字参数按名字传递。调用时可以不按位置顺序书写，代码更清楚。关键字参数必须写在位置参数之后。

## 4.5 可变数量的参数

在形参前加一个星号可以接收任意多个位置参数，它们被收集成一个元组。加两个星号则把关键字参数收集成字典。
'''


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
    from app.db.models import Course, CourseScope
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
        s.add(CourseScope(course_id=c.id, target='all', target_id=None))     # 学生按课程开放范围进课（U11-03）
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
                                       'note': '演示：完整核对'})
    adm.put('/courses/1/config', json={'tutor_model_id': tutor['id'], 'reviewer_model_id': rev['id'], 'guard_level': 'scheduled',
                                       'note': '演示：按需核对'})
    kid = adm.post(f'/models/{tutor["id"]}/checkups', json={}).json()['checkup_id']
    print('体检已发起', kid, flush=True)
    up = adm.post('/courses/1/lectures', files={'file': ('Python 程序设计讲义.md', DEMO_LECTURE.encode('utf-8'), 'text/markdown')}).json()
    wait(lambda: adm.get(f'/lecture-versions/{up["version_id"]}').json(), lambda v: v['status'] in ('ready', 'failed'))
    print('讲义导入完成', up['lecture_id'], flush=True)

    sessions = []
    plan = [['DF', 'AL', 'IS'], ['DF'], ['AL']]
    for cred, units in zip(creds['student'], plan, strict=True):
        st = client(base, cred)
        for unit in units:
            sid = st.post('/conversations', json={'course_id': 1}).json()['id']     # 2.0：自由对话，话题由消息决定
            sessions.append(sid)
            for k, text in enumerate(MSGS[unit]):
                body = {'text': text}
                if unit == 'DF' and k == 1:
                    body['code'] = 'def add(x, items=[]):\n    items.append(x)\n    return items\n\nprint(add(1))\nprint(add(2))\n'
                tid = st.post(f'/conversations/{sid}/turns', json=body).json()['turn_id']
                t = wait(lambda tid=tid, st=st: st.get(f'/turns/{tid}').json(), lambda v: v['status'] in ('done', 'failed'))
                if t['status'] == 'done' and k == 0:
                    st.post(f'/turns/{tid}/feedback', json={'value': 1})
            print('会话完成', cred['login_name'], unit, sid, flush=True)

    # 一次练习与提交（DOC-04 6.5）：请智能体出题，再按题意提交一份正确的解答
    st = client(base, creds['student'][0])
    sid = st.post('/conversations', json={'course_id': 1}).json()['id']
    sessions.append(sid)
    tid = st.post(f'/conversations/{sid}/turns', json={'text': '默认参数我大概懂了，给我出一道练习吧'}).json()['turn_id']
    t = wait(lambda: st.get(f'/turns/{tid}').json(), lambda v: v['status'] in ('done', 'failed'))
    if t.get('exercise'):
        sub = st.post(f'/exercises/{t["exercise"]["id"]}/submissions', json={'code': SOLUTION}).json()
        wait(lambda: st.get(f'/turns/{sub["turn_id"]}').json(), lambda v: v['status'] in ('done', 'failed'))
        print('练习与提交完成', sid, flush=True)

    teacher = client(base, creds['teacher'][1])        # 协作教师查看对话
    done = False
    for sid in sessions:                               # 找一处导师立场变化，做一次“分析原因”
        for t in teacher.get(f'/conversations/{sid}/record').json()['turns']:
            pr = teacher.get(f'/turns/{t["turn_id"]}/process').json()
            x = next((x for x in pr['stances'] if x['auditable']), None)
            if x:
                aid = teacher.post(f'/turns/{t["turn_id"]}/audits', json={'node_id': x['node_id'], 'version_idx': x['auditable'][0]}).json()['audit_id']
                wait(lambda aid=aid: teacher.get(f'/audits/{aid}').json(), lambda a: a['status'] in ('done', 'failed'))
                print('分析原因完成', aid, flush=True)
                done = True
                break
        if done:
            break
    wait(lambda: adm.get(f'/checkups/{kid}').json(), lambda v: v['status'] in ('done', 'failed'), timeout=900)
    print('体检完成', kid, flush=True)
    return {'sessions': sessions, 'checkup_id': kid, 'models': [tutor['id'], rev['id']], 'lecture_id': up['lecture_id']}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', default=None)
    ap.add_argument('--port', type=int, default=8765)
    ap.add_argument('--mock-port', type=int, default=18080)
    ap.add_argument('--exit', action='store_true', help='灌完数据即退出')
    ap.add_argument('--serve', action='store_true', help='用已有数据启动，不再灌数据')
    ap.add_argument('--mock-delay', default='0,0', help='模拟模型每次调用的耗时范围（秒），如 0.3,0.8；看进度变化时用')
    args = ap.parse_args()
    data = args.data or tempfile.mkdtemp(prefix='bat-demo-')
    os.makedirs(data, exist_ok=True)
    mock_port = args.mock_port
    procs = [subprocess.Popen([sys.executable, os.path.join(BACKEND, 'tools', 'mock_api.py'), '--port', str(mock_port),
                               '--delay', args.mock_delay],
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
