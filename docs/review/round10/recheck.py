"""第 10 轮 R10S 服务器复查：讲义重新切分 + 一键处理并接受之后运行，只读数据库，不改任何数据。

用法（在 /root/bat/backend 下）：
    /root/bat-venv/bin/python ../docs/review/round10/recheck.py --db /root/bat-data/app.db --out ~/r10b-recheck.md

报告内容：
  1. 每份非示例讲义当前版本：小节数、标题带文件扩展名的小节、说法与误解各状态条数；
  2. 当前版本最近一次一键处理：各结论条数、“没能确认，先停用”占比（目标 < 20%）及原因分布；
  3. 已生效的说法、误解里仍带核对说明的（目标 0）；
  4. 按原文核对的条目（Python 2、第三方库等）条数；
  5. 随机抽 30 条（先停用一半、生效改写一半），附依据原文，供人工判读。
"""
import argparse
import json
import os
import random
import re
import sqlite3
import sys
from collections import Counter

sys.path.insert(0, os.getcwd())
from algorithms.kb_builder import verify as V  # noqa: E402
from algorithms.kb_builder.split import paragraphs  # noqa: E402

EFFECTIVE_CLAIM = ('verified_exec', 'verified_source', 'confirmed')
EFFECTIVE_MU = ('active', 'confirmed')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--db', default='/root/bat-data/app.db')
    ap.add_argument('--out', default=os.path.expanduser('~/r10b-recheck.md'))
    ap.add_argument('--sample', type=int, default=30)
    ap.add_argument('--seed', type=int, default=1215)
    a = ap.parse_args()
    db = sqlite3.connect(f'file:{a.db}?mode=ro', uri=True)
    db.row_factory = sqlite3.Row
    rnd = random.Random(a.seed)
    out = ['# 第 10 轮 R10S 服务器复查', '']
    lectures = db.execute('select l.id, l.title, l.course_id, l.current_version_id vid, v.version_no, v.file_name, v.review_task_id, '
                          'v.accept_task_id from lecture l join lecture_version v on v.id = l.current_version_id '
                          'where l.is_sample = 0 order by l.id').fetchall()
    for L in lectures:
        vid = L['vid']
        out += [f"## 讲义 {L['id']}《{L['title']}》 课程 {L['course_id']} 第 {L['version_no']} 版（{L['file_name']}）", '']
        secs = db.execute('select n, title, kind, status from section where version_id = ? order by n', (vid,)).fetchall()
        ext = [s for s in secs if re.search(r'\.(pdf|docx?|pptx?|md|txt)\b', s['title'] or '', re.I)]
        out.append(f"- 小节 {len(secs)} 个，标题带文件扩展名 {len(ext)} 个" + (f"：{'、'.join(s['title'] for s in ext[:5])}" if ext else ''))
        cl = db.execute('select c.* from claim c join topic t on t.id = c.topic_id join section s on s.id = t.section_id '
                        'where s.version_id = ?', (vid,)).fetchall()
        mu = db.execute('select m.* from misconception m join topic t on t.id = m.topic_id join section s on s.id = t.section_id '
                        'where s.version_id = ?', (vid,)).fetchall()
        out.append(f"- 说法状态：{dict(Counter(c['status'] for c in cl))}")
        out.append(f"- 误解状态：{dict(Counter(m['status'] for m in mu))}")
        live = [c for c in cl if c['status'] in EFFECTIVE_CLAIM] + [m for m in mu if m['status'] in EFFECTIVE_MU]
        meta = [x for x in live if V.meta_talk(x['text'])]
        out.append(f"- 已生效 {len(live)} 条，其中仍带核对说明 {len(meta)} 条（目标 0）")
        out += [f"  - {x['code']}［{x['status']}］{x['text'][:120]}" for x in meta[:20]]
        py2 = [c for c in cl if c['status'] in EFFECTIVE_CLAIM and '（Python 2）' in (c['text'] or '')]
        out.append(f"- 已生效且标了“（Python 2）”的说法 {len(py2)} 条")
        # 一键处理
        tid = L['review_task_id'] or db.execute('select max(task_id) from claim_proposal where version_id = ?', (vid,)).fetchone()[0]
        props = db.execute('select * from claim_proposal where task_id = ? and version_id = ?', (tid, vid)).fetchall() if tid else []
        if not props:
            out += ['- 当前版本还没有一键处理记录（请先在讲义页点一键处理并接受）', '']
            continue
        det = {p['id']: json.loads(p['detail_json'] or '{}') for p in props}
        fb = [p for p in props if det[p['id']].get('fallback') and p['status'] != 'reverted']
        oc = Counter(p['outcome'] for p in props)
        st = Counter(p['status'] for p in props)
        settled = Counter(det[p['id']].get('settled') for p in props if det[p['id']].get('settled'))
        out.append(f"- 一键处理（任务 {tid}）共 {len(props)} 条：结论 {dict(oc)}；处理状态 {dict(st)}；二次处理方式 {dict(settled)}")
        out.append(f"- 没能确认，先停用 {len(fb)} 条，占 {len(fb) / len(props):.0%}（目标 < 20%）")
        why = Counter((det[p['id']].get('why') or p['reason'] or '')[:30] for p in fb)
        out += [f"  - {k or '（无原因）'}：{v}" for k, v in why.most_common(10)]
        pending = sum(1 for c in cl if c['status'] == 'pending') + sum(1 for m in mu if m['status'] == 'pending')
        out.append(f"- 处理后仍待确认 {pending} 条（目标 0）")
        # 抽样
        rew = [p for p in props if p['outcome'] in ('rewritten', 'confirmed') and not det[p['id']].get('fallback')]
        half = a.sample // 2
        pick = rnd.sample(fb, min(half, len(fb)))
        pick += rnd.sample(rew, min(a.sample - len(pick), len(rew)))
        out += ['', f'### 抽样 {len(pick)} 条', '']
        for i, p in enumerate(pick, 1):
            ref = db.execute('select code, text, topic_id from claim where id = ?', (p['claim_id'],)).fetchone() if p['claim_id'] else \
                db.execute('select code, text, topic_id from misconception where id = ?', (p['misconception_id'],)).fetchone()
            sec = db.execute('select s.title, s.text from topic t join section s on s.id = t.section_id where t.id = ?',
                             (ref['topic_id'],)).fetchone() if ref else None
            d = det[p['id']]
            tag = '先停用' if d.get('fallback') else p['outcome']
            out.append(f"{i}. 【{tag}】{ref['code'] if ref else '?'}　{sec['title'] if sec else ''}")
            out.append(f"   - 原文字：{(ref['text'] if ref else '')[:200]}")
            if p['text'] and ref and p['text'] != ref['text']:
                out.append(f"   - 处理后：{p['text'][:200]}")
            out.append(f"   - 动作 {p['action']}；说明：{(d.get('why') or p['reason'] or '')[:120]}")
            src = json.loads(p['src_json'] or '[]')
            if sec and src:
                paras = paragraphs(sec['text'] or '')
                for n in src[:2]:
                    try:
                        k = int(n)
                    except (TypeError, ValueError):
                        continue
                    if 1 <= k <= len(paras):
                        out.append(f"   - 依据段落 {k}：{paras[k - 1].strip()[:240]}")
        out.append('')
    with open(a.out, 'w', encoding='utf-8') as f:
        f.write('\n'.join(out) + '\n')
    print('已写入', a.out)


if __name__ == '__main__':
    main()
