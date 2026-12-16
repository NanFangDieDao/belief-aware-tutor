"""收拾审查脚本在服务器上留下的测试数据（第 12 轮）。

adv_dialogues / adv_any_course / behaviors / practice_sample 每次运行都会新建测试课程、
测试学生批次（以及随批次新建的同名班级），这些会挤进课程页、模型“使用中”和学生页。

本脚本只认审查脚本起的名字：
  课程：对抗测试 / 近代史测试 / 物理测试 / 行为测试 + 空格 + 时间戳（如“对抗测试 1210-0029”）
  批次与班级：adv- / adv8- / beh- / review10-practice 开头
默认只列出，不改动；加 --apply 才归档课程、停用批次里的账号、删除只剩这些批次的同名班级。
归档可以在课程页“显示已归档的课程”里恢复；对话与学情数据都保留。

用法（服务器 /root/bat/backend 下）：
  /root/bat-venv/bin/python ../docs/review/round12/tidy_tests.py --teacher A01 --code <A01邀请码>
  /root/bat-venv/bin/python ../docs/review/round12/tidy_tests.py --teacher A01 --code <A01邀请码> --apply
"""
import argparse
import re
import sys

import httpx

COURSE = re.compile(r'^(对抗测试|近代史测试|物理测试|行为测试) \d{4}-\d{4,6}$')
BATCH = re.compile(r'^(adv-|adv8-|beh-|review10-practice)')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', default='http://127.0.0.1:8000')
    ap.add_argument('--teacher', required=True)
    ap.add_argument('--code', required=True)
    ap.add_argument('--apply', action='store_true')
    a = ap.parse_args()
    c = httpx.Client(base_url=a.base.rstrip('/') + '/api/v1', headers={'X-Requested-With': 'fetch'}, timeout=60)

    def req(m, path, **kw):
        r = c.request(m, path, **kw)
        if r.status_code >= 400:
            raise RuntimeError(f'{m} {path} -> {r.status_code} {r.text[:200]}')
        return r.json() if r.content else None

    req('POST', '/auth/login', json={'login_name': a.teacher, 'invite_code': a.code})
    courses = [x for x in req('GET', '/courses') if COURSE.match(x['name'])]
    keep = [x['name'] for x in req('GET', '/courses') if not COURSE.match(x['name'])]
    batches = [b for b in req('GET', '/invite-batches') if BATCH.match(b['batch']) and b['active'] > 0]
    print(f'保留的课程（{len(keep)}）：' + '、'.join(keep))
    print(f'要归档的测试课程（{len(courses)}）：' + ('、'.join(x['name'] for x in courses) or '无'))
    print(f'要停用的测试批次（{len(batches)}）：' + ('、'.join(f"{b['batch']}（{b['active']} 个）" for b in batches) or '无'))
    if not a.apply:
        print('\n只是列出，没有改动。确认无误后加 --apply 再运行一次。')
        return 0
    for x in courses:
        req('PATCH', f"/courses/{x['id']}", json={'archived': True})
    for b in batches:
        req('POST', f"/invite-batches/{b['batch']}/revoke")
    gone = 0
    for g in req('GET', '/groups')['groups']:
        if BATCH.match(g['name']) and not g.get('courses'):   # 只删已经没有在开课程的测试班级
            req('DELETE', f"/groups/{g['id']}")
            gone += 1
    print(f'完成：归档 {len(courses)} 门测试课程，停用 {len(batches)} 个测试批次，删除 {gone} 个测试班级。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
