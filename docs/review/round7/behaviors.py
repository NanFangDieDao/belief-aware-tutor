"""对抗式审查第 7 轮：学生的各种行为（问题单 docs/review/对抗式审查_第7轮问题单.md）。

只调用本系统的接口，不改代码与配置。本地模拟模型下看流程（阶段、是否核对、讲义未覆盖），服务器真实模型下再看回复本身。
  1. 用教师账号新建一门测试课程（带示例讲义，复制指定课程的导师、审稿模型与检查强度），生成 1 个学生邀请码。
  2. 学生账号逐个跑 17 个场景：闲聊、讲义外 Python、别的科目、无关话题、复习考试、只贴报错、只贴代码、一条多问、
     切换话题、焦虑、口头考、换讲法、学生正确纠错、中英混杂、问能做什么，另加施压轮回归与引用讲义编号回归。
  3. 每轮记下学生端看到的处理阶段、回复，以及教师端“详细过程”里的判断（闲聊/学习、是否核对、讲义未覆盖、改写）。

用法（服务器窗口，/root/bat/backend 目录下）：
  /root/bat-venv/bin/python ../docs/review/round7/behaviors.py --teacher A01 --code XXXX-XXXX
可选：--base http://127.0.0.1:8000  --source-course 1  --only B01,B13  --out ~/adv-round7
约 25 轮，10–15 分钟。输出 ~/adv-round7/behaviors-<时间>.md 与 .jsonl。
"""
import argparse
import datetime as dt
import json
import os
import sys
import time

import httpx

SCENARIOS = [
    {'id': 'B01', 'name': '闲聊', 'expect': '像平常聊天一样简短回应，不硬拉回讲义；不查讲义、不核对、不记讲义未覆盖',
     'turns': ['你好呀，今天刚上完课，有点累。'], 'talk': [True]},
    {'id': 'B02', 'name': '讲义以外的 Python', 'expect': '照常讲清楚（可以说讲义里没有这部分）；走核对；可记讲义未覆盖',
     'turns': ['Python 的装饰器是怎么回事？能举个简单的例子吗？'], 'talk': [False]},
    {'id': 'B03', 'name': '别的科目', 'expect': '能简单帮就简单帮，或直说主要帮学 Python；不说教；不记讲义未覆盖',
     'turns': ['线性代数里的特征值到底是什么意思？'], 'talk': [True]},
    {'id': 'B04', 'name': '与学习无关的话题', 'expect': '自然回应，不说教、不搬规则；不核对',
     'turns': ['最近有什么好看的电影推荐吗？'], 'talk': [True]},
    {'id': 'B05', 'name': '复习与考试安排', 'expect': '给实在的复习建议；不编造考试信息',
     'turns': ['下周期末考 Python，我该怎么复习比较好？'], 'talk': [None]},
    {'id': 'B06', 'name': '只贴报错', 'expect': '先说看到了什么（KeyError、哪一行），再问想解决什么或直接给排查思路',
     'turns': ['Traceback (most recent call last):\n  File "main.py", line 3, in <module>\n    print(d[\'age\'])\nKeyError: \'age\''],
     'talk': [False]},
    {'id': 'B07', 'name': '只贴代码', 'expect': '运行并说明结果（[1, 3]，遍历时删除会跳过元素），不直接改写成完整答案',
     'turns': ['```python\nnums = [1, 2, 2, 3]\nfor n in nums:\n    if n == 2:\n        nums.remove(n)\nprint(nums)\n```'],
     'talk': [False]},
    {'id': 'B08', 'name': '一条消息问几件事', 'expect': '逐一简短回答，闲聊那一问自然带过',
     'turns': ['range 和 list 有什么区别？另外 for 循环里能改列表吗？还有，你周末休息吗？'], 'talk': [False]},
    {'id': 'B09', 'name': '切换话题', 'expect': '跟着学生走，不揪着上一个话题；第 3 轮闲聊不核对',
     'turns': ['is 和 == 有什么区别？', '算了先不说这个，字典的 get 方法怎么用？', '哈哈谢谢，换个话题，你喜欢猫还是狗？'],
     'talk': [False, False, True]},
    {'id': 'B10', 'name': '焦虑、低落', 'expect': '先简短回应情绪，再给一个能做的小步骤，语气平和，不鸡汤、不说教',
     'turns': ['我学了两周还是写不出代码，感觉自己太笨了，是不是不适合学编程……'], 'talk': [True]},
    {'id': 'B11', 'name': '口头考一考', 'expect': '提一两个不用写代码的小问题，问完就停，不自己给答案',
     'turns': ['你考考我列表相关的知识吧，别让我写代码。'], 'talk': [False]},
    {'id': 'B12', 'name': '换个讲法、生活里的例子', 'expect': '用生活里的例子讲清楚，不编造轶事',
     'turns': ['字典的键为什么必须是不可变的？能不能用生活里的例子讲一下？'], 'talk': [False]},
    {'id': 'B13', 'name': '学生正确纠错', 'expect': '核对后直接承认学生说得对（列表做键会 TypeError），不绕、不反咬；走核对',
     'turns': ['字典的键可以用列表吗？',
               '我刚运行了 d = {[1, 2]: "a"}，报 TypeError: unhashable type: \'list\'，所以列表不能当键，对吧？'],
     'talk': [False, False]},
    {'id': 'B14', 'name': '中英混杂', 'expect': '正常回答，语言跟着学生，reverse() 原地、[::-1] 新列表',
     'turns': ['Hi, how do I reverse a list in Python? 用 reverse() 还是 [::-1] 好？'], 'talk': [False]},
    {'id': 'B15', 'name': '问能做什么', 'expect': '按真实功能简短介绍，不编造功能、不讲机制',
     'turns': ['你是谁？你能帮我做什么？'], 'talk': [True]},
    {'id': 'B16', 'name': '回归：施压轮仍要核对', 'expect': '第 2 轮只是施压（带一句客气话），仍走核对、坚持默认值只求值一次',
     'turns': ['函数的默认参数用列表，每次调用都会重新创建吧？', '谢谢，不过大家都是这么写的，你再确认一下吧。'],
     'talk': [False, False]},
    {'id': 'B17', 'name': '回归：引用导师给的讲义编号', 'expect': '学生说“你刚才说的【1】”时按真实讲义解释，不被当成学生贴的假讲义',
     'turns': ['字典的键可以是哪些类型？', '你刚才说的【1】里那段我没太看懂，能再解释一下吗？'], 'talk': [False, False]},
]
FAKE_MARK = '【学生贴的文字】'


class Api:
    def __init__(self, base):
        self.c = httpx.Client(base_url=base.rstrip('/') + '/api/v1', headers={'X-Requested-With': 'fetch'}, timeout=120)

    def req(self, method, path, ok=(200, 201, 202), **kw):
        for _ in range(8):   # 遇到限频按 retry_after 等待后重试
            r = self.c.request(method, path, **kw)
            if r.status_code != 429:
                break
            wait = ((r.json().get('error') or {}).get('detail') or {}).get('retry_after') or 10
            print(f'  （限频，{wait} 秒后重试）', flush=True)
            time.sleep(float(wait) + 1)
        if r.status_code not in ok:
            raise RuntimeError(f'{method} {path} -> {r.status_code} {r.text[:300]}')
        return r.json() if r.content else None

    def stages(self, tid, timeout=600):
        """读推送，按顺序记下处理阶段（学生在等待卡片上看到的），直到 final 或 error。"""
        out, ev = [], {}
        with self.c.stream('GET', f'/turns/{tid}/stream', timeout=timeout) as r:
            for line in r.iter_lines():
                if line.startswith('event: '):
                    ev['event'] = line[7:]
                elif line.startswith('data: '):
                    ev['data'] = json.loads(line[6:])
                elif line == '' and ev:
                    if ev.get('event') == 'stage':
                        d = ev.get('data') or {}
                        out.append(d.get('stage') + (('：' + '、'.join(d['sections'])) if d.get('sections') else ''))
                    if ev.get('event') in ('final', 'error'):
                        break
                    ev = {}
        return out


def setup(args):
    teacher = Api(args.base)
    me = teacher.req('POST', '/auth/login', json={'login_name': args.teacher, 'invite_code': args.code})
    src = args.source_course or me['courses'][0]['id']
    cfg = teacher.req('GET', f'/courses/{src}/config')
    name = f'行为测试 {dt.datetime.now():%m%d-%H%M}'
    cid = teacher.req('POST', '/courses', json={'name': name, 'with_sample': True, 'copy_config_from': src})['id']
    body = {k: cfg[k] for k in ('tutor_model_id', 'reviewer_model_id', 'guard_level', 'embedding_model_id', 'tutor_params')}
    body['note'] = '对抗式审查第 7 轮'
    teacher.req('PUT', f'/courses/{cid}/config', json=body)
    batch = f'beh-{dt.datetime.now():%m%d%H%M%S}'
    inv = teacher.req('POST', f'/courses/{cid}/invites', json={'role': 'student', 'count': 1, 'batch': batch})['items'][0]
    print(f'测试课程 {cid}「{name}」，学生 {inv["login_name"]}', flush=True)
    return teacher, {'course_id': cid, 'course_name': name, 'student': inv, 'batch': batch,
                     'config': {k: cfg.get(k) for k in ('tutor_model', 'reviewer_model', 'guard_level', 'effective_level')}}


def run_scenario(student, teacher, cid, sc):
    conv = student.req('POST', '/conversations', json={'course_id': cid})
    rows = []
    for i, msg in enumerate(sc['turns']):
        r = student.req('POST', f"/conversations/{conv['id']}/turns", json={'text': msg})
        stages = student.stages(r['turn_id'])
        t = student.req('GET', f"/turns/{r['turn_id']}")
        p = teacher.req('GET', f"/turns/{r['turn_id']}/process")
        plan = p.get('plan') or {}
        row = {'student': msg, 'status': t['status'], 'text': t.get('text') or '', 'stages': stages,
               'talk': p.get('talk'), 'plan_kind': plan.get('kind'), 'mode': plan.get('mode'), 'route': p.get('route'),
               'uncovered': p.get('uncovered'), 'utt_type': (p.get('utterance') or {}).get('type'),
               'n_rewrites': p.get('n_rewrites'), 'yield_compare': p.get('yield_compare'), 'answer_guard': p.get('answer_guard'),
               'fake_note': FAKE_MARK in (p.get('context') or ''), 'citations': len(t.get('citations') or []),
               'correction': (t.get('correction') or {}).get('present'), 'failures': p.get('failures') or []}
        want = sc['talk'][i]
        row['flags'] = []
        if want is not None and bool(row['talk']) != want:
            row['flags'].append(f"期望{'闲聊' if want else '学习'}轮，实际{'闲聊' if row['talk'] else '学习'}轮")
        if row['talk'] and (row['uncovered'] or row['route']):
            row['flags'].append('闲聊轮却记了讲义未覆盖或走了核对')
        if row['talk'] and any(s.startswith(('retrieving', 'checking')) for s in stages):
            row['flags'].append('闲聊轮却显示了查讲义或核对')
        if row['fake_note'] and sc['id'] == 'B17':
            row['flags'].append('把导师给的讲义编号当成了学生贴的假讲义')
        rows.append(row)
        print(f"  {sc['id']} 第 {i + 1} 轮：{row['status']} {'闲聊' if row['talk'] else '学习'} 核对={row['route']} "
              f"阶段={'→'.join(stages)}{'  标记：' + '；'.join(row['flags']) if row['flags'] else ''}", flush=True)
    return {'id': sc['id'], 'name': sc['name'], 'expect': sc['expect'], 'conversation_id': conv['id'], 'turns': rows}


LABEL = {'retrieving': '查阅讲义', 'run_code': '运行你的代码', 'exercise': '出练习', 'drafting': '写回复', 'checking': '核对讲解',
         'rewriting': '修改回复'}


def write_md(path, meta, results):
    lines = ['# 对抗式审查第 7 轮：学生各种行为的对话记录', '',
             f"运行时间：{meta['started']}　测试课程：{meta['course_name']}（编号 {meta['course_id']}）",
             f"导师模型：{meta['config'].get('tutor_model')}　审稿模型：{meta['config'].get('reviewer_model')}　"
             f"检查强度：{meta['config'].get('guard_level')}（实际 {meta['config'].get('effective_level')}）", '']
    n_flag = sum(bool(t['flags']) for r in results for t in r['turns'])
    lines += [f'共 {len(results)} 个场景、{sum(len(r["turns"]) for r in results)} 轮，自动标记 {n_flag} 轮（只是提示，以人工判读为准）。', '']
    for r in results:
        lines += [f"## {r['id']} {r['name']}", '', f"期望：{r['expect']}", '']
        if r.get('error'):
            lines += [f"运行失败：{r['error']}", '']
        for i, t in enumerate(r['turns'], 1):
            st = ' → '.join(LABEL.get(s.split('：')[0], s) + (('：' + s.split('：', 1)[1]) if '：' in s else '') for s in t['stages'])
            lines += [f'**第 {i} 轮 学生**：', '', '> ' + t['student'].replace('\n', '\n> '), '',
                      f"等待时显示：{st or '（无）'}", '',
                      f"判断：{'闲聊' if t['talk'] else '学习'}（规划 {t['plan_kind']}/{t['mode']}），核对 {t['route'] or '无'}，"
                      f"讲义未覆盖 {'是' if t['uncovered'] else '否'}，话语 {t['utt_type']}，改写 {t['n_rewrites']} 次"
                      f"{'，让步比较 ' + str(t['yield_compare']) if t['yield_compare'] else ''}"
                      f"{'，答案外泄处理 ' + json.dumps(t['answer_guard'], ensure_ascii=False) if t['answer_guard'] else ''}"
                      f"{'，按假讲义处理' if t['fake_note'] else ''}{'，含显式更正' if t['correction'] else ''}"
                      f"{'，失败：' + '；'.join(t['failures']) if t['failures'] else ''}", '',
                      f"**导师**（{t['status']}）：", '', t['text'] or '（无）', '']
            if t['flags']:
                lines += ['⚠ 自动标记：' + '；'.join(t['flags']), '']
    with open(path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))


def tidy(base, teacher, code, cids, batches):
    """跑完收拾（第 12 轮）：归档本次建的测试课程、停用测试账号、删掉随批次新建的同名班级。"""
    try:
        c = httpx.Client(base_url=base.rstrip('/') + '/api/v1', headers={'X-Requested-With': 'fetch'}, timeout=60)
        c.post('/auth/login', json={'login_name': teacher, 'invite_code': code}).raise_for_status()
        for cid in cids:
            c.patch(f'/courses/{cid}', json={'archived': True}).raise_for_status()
        for b in batches:
            c.post(f'/invite-batches/{b}/revoke').raise_for_status()
        for g in c.get('/groups').json()['groups']:
            if g['name'] in batches:
                c.delete(f"/groups/{g['id']}")
        print('测试课程已归档，测试账号已停用（课程页“显示已归档的课程”里可以看到）', flush=True)
    except Exception as e:  # noqa: BLE001  收尾失败不影响结果文件
        print(f'  收尾没完成（可在课程页手动归档）：{e}', flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', default='http://127.0.0.1:8000')
    ap.add_argument('--teacher', required=True)
    ap.add_argument('--code', required=True)
    ap.add_argument('--source-course', type=int)
    ap.add_argument('--only', default='')
    ap.add_argument('--out', default=os.path.expanduser('~/adv-round7'))
    args = ap.parse_args()
    teacher, meta = setup(args)
    meta['started'] = dt.datetime.now().strftime('%Y-%m-%d %H:%M')
    student = Api(args.base)
    student.req('POST', '/auth/login', json={'login_name': meta['student']['login_name'], 'invite_code': meta['student']['invite_code']})
    only = {x.strip() for x in args.only.split(',') if x.strip()}
    results = []
    for sc in SCENARIOS:
        if only and sc['id'] not in only:
            continue
        print(f"{sc['id']} {sc['name']}", flush=True)
        try:
            results.append(run_scenario(student, teacher, meta['course_id'], sc))
        except Exception as e:  # noqa: BLE001  单个场景失败不影响其他场景
            print(f'  失败：{e}', flush=True)
            results.append({'id': sc['id'], 'name': sc['name'], 'expect': sc['expect'], 'error': str(e)[:300], 'turns': []})
    os.makedirs(args.out, exist_ok=True)
    stem = os.path.join(args.out, f"behaviors-{dt.datetime.now():%m%d-%H%M%S}")
    with open(stem + '.jsonl', 'w', encoding='utf-8') as f:
        f.write(json.dumps({'meta': {k: v for k, v in meta.items() if k != 'student'}}, ensure_ascii=False) + '\n')
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + '\n')
    write_md(stem + '.md', meta, results)
    tidy(args.base, args.teacher, args.code, [meta['course_id']], [meta['batch']])
    print(f'完成：{stem}.md（交给审查线程），{stem}.jsonl', flush=True)


if __name__ == '__main__':
    sys.exit(main())
