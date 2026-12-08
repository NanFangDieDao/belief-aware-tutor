import json, httpx
D = json.load(open('/tmp/bat-demo2/demo.json'))
BASE = D['base'] + '/api/v1'
cred = {x['login_name']: x['invite_code'] for k in D['credentials'].values() for x in k}
def cl(n):
    c = httpx.Client(base_url=BASE, headers={'X-Requested-With': 'fetch'}, timeout=60)
    r = c.post('/auth/login', json={'login_name': n, 'invite_code': cred[n]}); return c, r.status_code
T2, s = cl('T02'); cid = T2.get('/me').json()['courses'][0]['id']
r = T2.post(f'/courses/{cid}/invites/demo/revoke'); print('T02 revoke demo batch', r.status_code, r.text[:200])
T1, s1 = cl('T01'); print('T01 login after revoke', s1)
S1, s2 = cl('S001'); print('S001 login after revoke', s2)
r = T2.post(f'/courses/{cid}/invites', json={'role': 'student', 'count': 1, 'batch': 'old', 'expires_at': '2020-01-01T00:00:00Z'}); print('past expiry', r.status_code)
r = T2.post('/models/1/checkups'); print('non-admin start checkup', r.status_code)
