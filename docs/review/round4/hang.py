import httpx, time, json, os, signal, subprocess
D=json.load(open('/tmp/bat-demo5/demo.json'))
cred={x['login_name']:x['invite_code'] for k in D['credentials'].values() for x in k}
s=httpx.Client(base_url=D['base']+'/api/v1',headers={'X-Requested-With':'fetch'},timeout=60)
print(s.post('/auth/login',json={'login_name':'S002','invite_code':cred['S002']}).status_code, flush=True)
conv=s.post('/conversations',json={'course_id':1}).json()['id']
mp=int(subprocess.check_output(['pgrep','-f','tools/mock_api.py']).split()[0])
os.kill(mp, signal.SIGSTOP)
t0=time.time()
try:
    r=s.post(f'/conversations/{conv}/turns',json={'text':'浅拷贝和深拷贝有什么区别？','code':None}); print('send',r.status_code,flush=True)
    while time.time()-t0<1500:
        v=s.get(f'/conversations/{conv}').json(); t=v['turns'][-1] if v['turns'] else {}
        if t.get('status') not in ('queued','running'):
            print('ended', round(time.time()-t0), t.get('status'), json.dumps(t.get('error'),ensure_ascii=False), flush=True); break
        time.sleep(10)
    else:
        print('still running after', round(time.time()-t0), flush=True)
finally:
    os.kill(mp, signal.SIGCONT)
