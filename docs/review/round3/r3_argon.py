"""未登录的并发错误登录：观察服务进程内存峰值与正常登录延迟（本地演示环境）。"""
import json, threading, time, httpx, os
D = json.load(open('/tmp/bat-demo2/demo.json'))
BASE = D['base'] + '/api/v1'
pid = int(os.popen("pgrep -f 'uvicorn app.main'").read().split()[0])
def rss():
    for l in open(f'/proc/{pid}/status'):
        if l.startswith('VmRSS'): return int(l.split()[1]) // 1024
peak = [rss()]; stop = [False]
def mon():
    while not stop[0]:
        peak[0] = max(peak[0], rss()); time.sleep(0.02)
threading.Thread(target=mon, daemon=True).start()
print('rss before MB', peak[0])
def bad(i):
    with httpx.Client(timeout=120) as c:
        for _ in range(5):
            c.post(BASE + '/auth/login', headers={'X-Requested-With': 'fetch'}, json={'login_name': ('T01', 'T02')[i % 2], 'invite_code': 'AAAA-AAAA'})
ts = [threading.Thread(target=bad, args=(i,)) for i in range(60)]
t0 = time.time(); [t.start() for t in ts]
time.sleep(1.0)
cred = {x['login_name']: x['invite_code'] for x in D['credentials']['teacher']}
t1 = time.time(); r = httpx.post(BASE + '/auth/login', headers={'X-Requested-With': 'fetch'}, json={'login_name': 'T01', 'invite_code': cred['T01']}, timeout=120)
print('legit login during attack', r.status_code, round(time.time() - t1, 2), 's')
[t.join() for t in ts]; stop[0] = True
print('attack 300 requests took', round(time.time() - t0, 1), 's; peak rss MB', peak[0])
