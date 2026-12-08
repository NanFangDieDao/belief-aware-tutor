import httpx, json
D=json.load(open('/tmp/bat-demo5/demo.json'))
cred={x['login_name']:x['invite_code'] for k in D['credentials'].values() for x in k}
s=httpx.Client(base_url=D['base']+'/api/v1',headers={'X-Requested-With':'fetch'},timeout=60)
s.post('/auth/login',json={'login_name':'S001','invite_code':cred['S001']})
conv=s.get('/conversations').json()
cid=(conv['items'] if isinstance(conv,dict) else conv)[0]['id']
for code in ['x = [1,2]\nprint(x[5])\n', 'def f(n):\n    return f(n+1)\nf(0)\n', 'print(undefined_name)\n', 'import os\nprint(os.listdir("/"))\n','while True: pass\n']:
    r=s.post(f'/conversations/{cid}/run',json={'code':code}).json()
    print('---',repr(code[:30])); print(r.get('stderr','')[-400:], r.get('limited'), r.get('stdout','')[:100])
