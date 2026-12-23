"""第 8 轮 N8-05 学习范围的接口实测（本地演示数据，demo.json 路径改成 /tmp/r8b.json 所在处）。"""
import httpx, time, json
B = 'http://127.0.0.1:8765/api/v1'
cred = json.load(open('/tmp/r8b.json'))['credentials']
def cli(k, i):
    c = httpx.Client(base_url=B, headers={'X-Requested-With': 'fetch'}, timeout=120)
    r = c.post('/auth/login', json=cred[k][i]); assert r.status_code == 200, r.text
    return c, r.json()
T, me = cli('teacher', 0); cid = me['courses'][0]['id']
g = T.get(f'/courses/{cid}/groups').json(); print('groups at start', [(x['name'], x['members']) for x in g['groups']], [s['login_name'] for s in g['students']])
sid = {s['login_name']: s['id'] for s in g['students']}
ga = T.post(f'/courses/{cid}/groups', json={'name': '甲班'}).json(); gid_a = next(x['id'] for x in ga['groups'] if x['name'] == '甲班')
gb = T.post(f'/courses/{cid}/groups', json={'name': '乙班'}).json(); gid_b = next(x['id'] for x in gb['groups'] if x['name'] == '乙班')
T.patch(f'/groups/{gid_a}', json={'add': [sid['S001']]}); T.patch(f'/groups/{gid_b}', json={'add': [sid['S002']]})
lecs = {}
for name in ['B_无书签PDF_Python讲义.pdf', 'H_近代史Word_反对外国侵略.docx']:
    up = T.post(f'/courses/{cid}/lectures', files={'file': (name, open('/tmp/r8corpus/' + name, 'rb').read())}).json()
    while T.get(f"/lecture-versions/{up['version_id']}").json()['status'] not in ('ready', 'failed'): time.sleep(2)
    lecs[name[0]] = up['lecture_id']
    print(name, 'scope after import', T.get(f"/lectures/{up['lecture_id']}/scope").json())
ls = T.get(f'/courses/{cid}/lectures').json()
print('lectures', [(l.get('id'), l.get('title'), l.get('scope') or l.get('open_to')) for l in (ls if isinstance(ls, list) else ls.get('items', ls.get('lectures', [])))])
sample = [l['id'] for l in (ls if isinstance(ls, list) else ls.get('items', ls.get('lectures', []))) if l.get('is_sample')]
print('sample', sample, [T.get(f'/lectures/{x}/scope').json() for x in sample])
for x in sample: T.put(f'/lectures/{x}/scope', json={})
T.put(f"/lectures/{lecs['B']}/scope", json={'groups': [gid_a]}); T.put(f"/lectures/{lecs['H']}/scope", json={'groups': [gid_b]})
def prog(k, i):
    S, _ = cli('student', i); p = S.get('/progress', params={'course_id': cid}).json()
    return S, [(l['title'], len(l['sections'])) for l in p.get('lectures', [])]
S1, p1 = prog('student', 0); S2, p2 = prog('student', 1); S3, p3 = prog('student', 2)
print('S001', p1); print('S002', p2); print('S003', p3)
# 建议问题与检索
conv = S1.post('/conversations', json={'course_id': cid}).json()
print('S001 suggestions', [s['text'][:30] for s in conv.get('suggestions', [])])
r = S1.post(f"/conversations/{conv['id']}/turns", json={'text': '鸦片战争和洋务运动是怎么回事？'}).json()
while S1.get(f"/turns/{r['turn_id']}").json()['status'] not in ('done', 'failed'): time.sleep(1)
pr = T.get(f"/turns/{r['turn_id']}/process").json()
print('S001 retrieval lectures', sorted({x['lecture'] for x in pr['retrieval']}), 'scope active', [x['name'] for x in pr['scope']['active']])
# 范围外章节出题
p_full = S2.get('/progress', params={'course_id': cid}).json()
hsec = p_full['lectures'][0]['sections'][0]['section_id'] if p_full.get('lectures') else None
r = S1.post(f"/conversations/{conv['id']}/exercises", json={'section_id': hsec}); print('S001 exercise on H section ->', r.status_code, r.text[:120])
# 改范围立即生效
T.put(f"/lectures/{lecs['H']}/scope", json={'all': True})
print('S001 after H->all', prog('student', 0)[1], 'S003', prog('student', 2)[1])
json.dump({'cid': cid, 'lecs': lecs, 'groups': [gid_a, gid_b], 'conv': conv['id']}, open('/tmp/r8scope.json', 'w'))
