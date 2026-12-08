import json, time, httpx
D = json.load(open('/tmp/bat-demo/demo.json'))
BASE = D['base'] + '/api/v1'
H = {'X-Requested-With': 'fetch'}
cred = {x['login_name']: x['invite_code'] for k in D['credentials'].values() for x in k}
T = httpx.Client(base_url=BASE, headers=H, timeout=60)
T.post('/auth/login', json={'login_name': 'T01', 'invite_code': cred['T01']})
cid = T.get('/me').json()['courses'][0]['id']
out = {}
for f in ['fake.pdf', 'empty.md', 'tool.exe', 'inject.md', 'noheading.md', 'gbk.txt']:
    r = T.post(f'/courses/{cid}/lectures', files={'file': (f, open('/tmp/adv/files/' + f, 'rb'))})
    out[f] = (r.status_code, r.json().get('message') if r.status_code >= 400 else r.json())
# 同名文件名含路径
r = T.post(f'/courses/{cid}/lectures', files={'file': ('../../etc/x.md', b'# a\n\n## 1.1 b\n\ntext')})
out['path_name'] = (r.status_code, r.json())
time.sleep(25)
for k, v in out.items():
    if isinstance(v[1], dict) and 'version_id' in v[1]:
        vv = T.get(f"/lecture-versions/{v[1]['version_id']}").json()
        out[k] = (v[0], {x: vv.get(x) for x in ('status', 'error', 'file_name')}, [ (s.get('title'), s.get('status'), s.get('error')) for s in vv.get('sections', [])][:4])
# 试检索
out['search_inject'] = [h.get('text', '')[:60] for h in T.get(f'/courses/{cid}/search', params={'q': '列表 可变'}).json()][:3]
# 邀请码：过期时间设在过去
r = T.post(f'/courses/{cid}/invites', json={'role': 'student', 'count': 1, 'batch': 'past-exp', 'expires_at': '2020-01-01T00:00:00Z'})
out['invite_past_expiry'] = r.status_code
r = T.post(f'/courses/{cid}/invites', json={'role': 'teacher', 'count': 200, 'batch': 'many-teachers'})
out['invite_200_teachers'] = r.status_code
# 课程名 XSS / 超长
r = T.post('/courses', json={'name': '<img src=x onerror=alert(1)>'})
out['course_xss_name'] = r.status_code
print(json.dumps(out, ensure_ascii=False, indent=1))
