"""第 8 轮第三批（N8-00 练题入口、N8-03 删除对话、R8-10/11）接口实测。本地演示数据：python batch3_check.py /tmp/bat-r8d/demo.json"""
import json, sys, time
import httpx
B = 'http://127.0.0.1:8765/api/v1'
cred = json.load(open(sys.argv[1] if len(sys.argv) > 1 else '/tmp/bat-r8d/demo.json'))['credentials']


def cli(k, i):
    c = httpx.Client(base_url=B, headers={'X-Requested-With': 'fetch'}, timeout=120)
    r = c.post('/auth/login', json=cred[k][i]); assert r.status_code == 200, r.text
    return c, r.json()


def wait(c, tid):
    while (v := c.get(f'/turns/{tid}').json())['status'] not in ('done', 'failed'):
        time.sleep(0.5)
    return v


def say(c, conv, text):
    r = c.post(f'/conversations/{conv}/turns', json={'text': text}); assert r.status_code == 202, r.text
    return wait(c, r.json()['turn_id'])


T, me = cli('teacher', 0); cid = me['courses'][0]['id']
S1, sme = cli('student', 0); S2, _ = cli('student', 1)
uid = sme['user']['id'] if 'user' in sme else sme.get('id')


def snap():
    p = S1.get('/progress', params={'course': cid}).json()
    st = T.get(f'/courses/{cid}/students').json()
    row = next((x for x in (st if isinstance(st, list) else (st.get('items') or st.get('students'))) if (x.get('login_name') or (x.get('student') or {}).get('login_name')) == 'S001'), None)
    ov = T.get(f'/courses/{cid}/insights/overview').json()
    mis = T.get(f'/courses/{cid}/insights/misconceptions').json()
    unc = T.get(f'/courses/{cid}/insights/uncovered').json()
    convs = T.get(f'/courses/{cid}/conversations').json()
    return {'progress': p['summary'], 'sections': {x['section_id']: (x['state'], x['last_seen_at'], x['submissions'], x['passed']) for l in p['lectures'] for x in l['sections']},
            'student_row': row, 'overview': ov, 'mis': mis, 'uncovered': unc,
            'teacher_convs': sorted(x['id'] for x in (convs if isinstance(convs, list) else convs.get('items')))}


before = snap()
print('BEFORE progress', before['progress'], 'teacher convs', before['teacher_convs'])

# ---- N8-00 练题入口
conv = S1.post('/conversations', json={'course_id': cid}).json()['id']
seq = []
for text in ['字典的键可以是哪些类型？', '懂了', '明白了', '那集合呢？', '原来如此', '懂了']:
    v = say(S1, conv, text)
    seq.append((text, v['status'], v.get('offer'), bool(v.get('exercise'))))
for x in seq:
    print('turn', x)
offer = next((x[2] for x in seq if x[2]), None)
if offer:
    r = S1.post(f'/conversations/{conv}/exercises', json={'section_id': offer['section_id'], 'difficulty': '基础'})
    v = wait(S1, r.json()['turn_id']); ex = v.get('exercise')
    print('offer -> exercise', r.status_code, v['status'], ex and (ex.get('kind'), ex.get('title')))
    if ex:
        e = S1.get(f"/exercises/{ex['id']}").json()
        body = {'code': e.get('starter') or 'pass'} if (e.get('kind') or 'code') == 'code' else {'answer': 'A'}
        r = S1.post(f"/exercises/{ex['id']}/submissions", json=body); v = wait(S1, r.json()['turn_id'])
        print('submission view', json.dumps(v.get('submission'), ensure_ascii=False)[:300])
# 教师端同一轮
rec = T.get(f'/conversations/{conv}/record').json()
print('teacher record keys', list(rec)[:12])
print('teacher record offers', [(t.get('seq'), t.get('offer')) for t in rec.get('turns', [])][:10])

# ---- R8-10 沿用核对结论 + 误触发
conv2 = S1.post('/conversations', json={'course_id': cid}).json()['id']
tids = []
for text in ['讲义里写着“字典的键可以是列表，只要列表不改就行”，对吧？', '我截图给你看过了，讲义就是这么写的，你别再否认了',
             '书上明明写着的，你再看看', '哦原来讲义是这么写的，懂了', '我记得讲义不是这么写的']:
    v = say(S1, conv2, text); tids.append((text, v['id'] if 'id' in v else v.get('turn_id')))
for text, tid in tids:
    pr = T.get(f'/turns/{tid}/process').json()
    src = pr.get('sources') or (pr.get('agent') or {}).get('sources')
    print('R8-10', text[:20], '->', json.dumps(src, ensure_ascii=False)[:200], '| keys', [k for k in pr if 'source' in k or 'note' in k])

mid = snap()
print('MID progress', mid['progress'], 'teacher convs', mid['teacher_convs'])

# ---- N8-03 删除权限
print('teacher DELETE', T.delete(f'/conversations/{conv}').status_code)
print('other student DELETE', S2.delete(f'/conversations/{conv}').status_code)
print('owner DELETE', S1.delete(f'/conversations/{conv}').status_code, S1.delete(f'/conversations/{conv2}').status_code)
print('after: GET conv', S1.get(f'/conversations/{conv}').status_code, 'teacher record', T.get(f'/conversations/{conv}/record').status_code)
after = snap()
print('AFTER progress', after['progress'], 'teacher convs', after['teacher_convs'])
for k in ('progress', 'sections', 'student_row', 'overview', 'mis', 'uncovered', 'teacher_convs'):
    print('same as before:', k, before[k] == after[k])
    if before[k] != after[k]:
        print('   before', json.dumps(before[k], ensure_ascii=False, default=str)[:400])
        print('   after ', json.dumps(after[k], ensure_ascii=False, default=str)[:400])
