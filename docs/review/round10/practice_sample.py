"""第 10 轮服务器复测：在一门课里随机抽若干节点“练一练”，统计出题成功率与失败原因（U10-05）。
只调用本系统接口：教师账号生成 1 个测试学生（批次名 review10-practice-…），学生按学习进度里开放的小节逐个出题。
用法（/root/bat/backend 下）：/root/bat-venv/bin/python practice_sample.py --teacher A01 --code XXXX-XXXX --course 1 --n 30
输出 ~/r10-practice.md。"""
import argparse, datetime as dt, os, random, time
import httpx


class Api:
    def __init__(self, base):
        self.c = httpx.Client(base_url=base.rstrip('/') + '/api/v1', headers={'X-Requested-With': 'fetch'}, timeout=180)

    def req(self, m, path, **kw):
        for _ in range(8):
            r = self.c.request(m, path, **kw)
            if r.status_code != 429:
                break
            time.sleep(float(((r.json().get('error') or {}).get('detail') or {}).get('retry_after') or 10) + 1)
        if r.status_code not in (200, 201, 202):
            raise RuntimeError(f'{m} {path} -> {r.status_code} {r.text[:300]}')
        return r.json() if r.content else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', default='http://127.0.0.1:8000')
    ap.add_argument('--teacher', required=True)
    ap.add_argument('--code', required=True)
    ap.add_argument('--course', type=int, required=True)
    ap.add_argument('--n', type=int, default=30)
    ap.add_argument('--out', default=os.path.expanduser('~/r10-practice.md'))
    a = ap.parse_args()
    t = Api(a.base); t.req('POST', '/auth/login', json={'login_name': a.teacher, 'invite_code': a.code})
    # 学习范围：讲义开放给全体时新学生直接能看到；只开放给班级时，把测试学生放进那个班级（不改讲义的开放范围）
    lecs = [x for x in t.req('GET', f'/courses/{a.course}/lectures') if not x.get('is_sample')]
    scopes = {x['id']: t.req('GET', f"/lectures/{x['id']}/scope") for x in lecs}
    for x in lecs:
        sc = scopes[x['id']]
        who = '全体学生' if sc['all'] else '、'.join([g['name'] for g in sc['groups']] + [u['login_name'] for u in sc['users']]) or '不开放'
        print(f"讲义 {x['id']}《{x.get('title')}》开放给：{who}")
    gid = None
    if not any(sc['all'] for sc in scopes.values()):
        cnt = {}
        for sc in scopes.values():
            for g in sc['groups']:
                cnt[g['id']] = cnt.get(g['id'], 0) + 1
        if not cnt:
            print('没有讲义开放给全体或班级：先在讲义页把要抽查的讲义开放给全体学生（或某个班级），再运行'); return
        gid = max(cnt, key=cnt.get)
    batch = f'review10-practice-{dt.datetime.now():%m%d%H%M%S}'
    body = {'role': 'student', 'count': 1, 'batch': batch, **({'group_id': gid} if gid else {})}
    inv = t.req('POST', f'/courses/{a.course}/invites', json=body)['items'][0]
    try:
        run(a, t, inv)
    finally:
        t.req('POST', f'/courses/{a.course}/invites/{batch}/revoke')   # 测试账号用完即停用
        for g in t.req('GET', f'/courses/{a.course}/groups')['groups']:   # 删掉随批次新建的同名班级
            if g['name'] == batch:
                t.req('DELETE', f"/groups/{g['id']}")
        print('测试账号已停用：', batch)


def run(a, t, inv):
    s = Api(a.base); s.req('POST', '/auth/login', json={'login_name': inv['login_name'], 'invite_code': inv['invite_code']})
    prog = s.req('GET', '/progress', params={'course': a.course})
    secs = [(l.get('title') or l.get('lecture'), x) for l in prog['lectures'] for x in l['sections']]
    if not secs:
        print('学生看不到任何小节：先在讲义页把讲义开放给全体学生'); return
    random.seed(10)
    pick = random.sample(secs, min(a.n, len(secs)))
    rows, ok = [], 0
    for i, (lec, x) in enumerate(pick, 1):
        conv = s.req('POST', '/conversations', json={'course_id': a.course})['id']
        tid = s.req('POST', f'/conversations/{conv}/exercises', json={'section_id': x['section_id'], 'difficulty': '基础'})['turn_id']
        t0 = time.time()
        while (v := s.req('GET', f'/turns/{tid}'))['status'] not in ('done', 'failed') and time.time() - t0 < 600:
            time.sleep(2)
        ex = v.get('exercise')
        rec = next((r for r in t.req('GET', f'/conversations/{conv}/record')['turns'] if str(r.get('turn_id')) == str(tid)), {})
        ok += bool(ex)
        rows.append((lec, x.get('title'), v['status'], (ex or {}).get('kind') or '-', rec.get('exercise_note') or '', round(time.time() - t0)))
        print(f'{i}/{len(pick)} {x.get("title")}: {"出成 " + ex.get("kind", "") if ex else "没出成"} {round(time.time() - t0)} 秒', flush=True)
    with open(a.out, 'w', encoding='utf-8') as f:
        f.write(f'# 练一练抽样 课程 {a.course}，{len(pick)} 节，出成 {ok}（{ok * 100 // len(pick)}%）\n\n| 讲义 | 小节 | 状态 | 题型 | 备注 | 秒 |\n|---|---|---|---|---|---|\n')
        for r in rows:
            f.write('| ' + ' | '.join(str(c).replace('|', '／').replace('\n', ' ')[:200] for c in r) + ' |\n')
    print('写入', a.out)


main()
