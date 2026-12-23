import httpx, time, json
D=json.load(open('/tmp/bat-demo5/demo.json'))
cred={x['login_name']:x['invite_code'] for k in D['credentials'].values() for x in k}
B='http://127.0.0.1:8765/api/v1'; H={'X-Requested-With':'fetch'}
t=httpx.Client(base_url=B,headers=H,timeout=60); t.post('/auth/login',json={'login_name':'T01','invite_code':cred['T01']})
cs=t.get('/me').json()['courses']; print('teacher courses',cs)
cid=[c['id'] for c in cs if '数据结构' in c['name']][0]
r=t.post(f'/courses/{cid}/invites',json={'role':'student','count':1,'batch':'ds3'}); print('invite',r.status_code,r.text[:200])
acc=r.json()['items'][0]
s=httpx.Client(base_url=B,headers=H,timeout=60)
print('login', s.post('/auth/login',json={'login_name':acc['login_name'],'invite_code':acc['invite_code']}).status_code)
r=s.post('/conversations',json={'course_id':cid}); print('newconv',r.status_code,r.text[:300])
if r.status_code<300:
    conv=r.json()['id']
    print('sugg', r.json().get('suggestions'))
    r=s.post(f'/conversations/{conv}/messages',json={'text':'链表和数组有什么区别？'}); print('send',r.status_code,r.text[:300])
    time.sleep(20)
    v=s.get(f'/conversations/{conv}').json(); tt=v['turns'][-1] if v['turns'] else None
    print('turn', json.dumps(tt,ensure_ascii=False)[:600])
