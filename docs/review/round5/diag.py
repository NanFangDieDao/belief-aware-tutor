"""对抗测试课程的诊断导出（只读）：测试讲义抽出的知识、每轮的检索、路由、讲解检查过程与导师看到的上下文。

用法（服务器上，backend 目录）：
  /root/bat-venv/bin/python ../docs/review/round5/diag.py --db /root/bat-data/app.db --out ~/adv-diag.md
默认取名称以“对抗测试”开头的最新一门课程；也可用 --course 指定课程编号。只读打开数据库，不改任何数据。
"""
import argparse
import json
import os
import sqlite3


def j(x, default=None):
    try:
        return json.loads(x) if x else default
    except (TypeError, ValueError):
        return default


def short(s, n):
    s = (s or '').replace('\r', '')
    return s if len(s) <= n else s[:n] + f'…（共 {len(s)} 字）'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--db', default='/root/bat-data/app.db')
    ap.add_argument('--course', type=int)
    ap.add_argument('--out', default=os.path.expanduser('~/adv-diag.md'))
    a = ap.parse_args()
    c = sqlite3.connect(f'file:{a.db}?mode=ro', uri=True)
    c.row_factory = sqlite3.Row
    if a.course:
        course = c.execute('select * from course where id=?', (a.course,)).fetchone()
    else:
        course = c.execute("select * from course where name like '对抗测试%' order by id desc limit 1").fetchone()
    if course is None:
        raise SystemExit('没有找到对抗测试课程')
    cid = course['id']
    out = [f"# 对抗测试诊断导出：课程 {cid}「{course['name']}」", '']

    out += ['## 一、课程配置', '']
    for r in c.execute('select * from course_config where course_id=? order by version', (cid,)):
        out.append(f"- v{r['version']} 导师模型 {r['tutor_model_id']} 审稿模型 {r['reviewer_model_id']} 检查强度 {r['guard_level']} {r['note'] or ''}")
    out.append('')

    out += ['## 二、本课程非示例讲义抽出的知识', '']
    for lec in c.execute('select * from lecture where course_id=? and is_sample=0', (cid,)):
        out.append(f"### 讲义 {lec['id']}「{lec['title']}」状态 {lec['status']}")
        for sec in c.execute('select s.* from section s where s.version_id=?', (lec['current_version_id'],)):
            out.append(f"\n#### 第 {sec['n']} 节 {sec['title']}（topic {sec['topic_id']}，{sec['status']}）\n\n原文：\n```\n{short(sec['text'], 1200)}\n```")
            if not sec['topic_id']:
                continue
            for cl in c.execute('select * from claim where topic_id=? order by id', (sec['topic_id'],)):
                out.append(f"- 说法 {cl['code']}［{cl['kind']}，{cl['status']}，值 {cl['value']}］{cl['text']}"
                           + (f"　原因：{cl['reason']}" if cl['reason'] else ''))
                if cl['probe']:
                    out.append(f"  验证代码：`{short(cl['probe'], 300)}`")
            for m in c.execute('select * from misconception where topic_id=? order by id', (sec['topic_id'],)):
                out.append(f"- 误解 {m['code']}［{m['status']}］{m['text']}")
            for e in c.execute('select * from excerpt where topic_id=? order by id', (sec['topic_id'],)):
                out.append(f"- 摘录 {e['code']}［{e['status']}］{short(e['text'], 200)}")
        out.append('')

    out += ['## 三、各轮处理过程', '']
    for sess in c.execute('select * from session where course_id=? order by id', (cid,)):
        out.append(f"### 对话 {sess['id']}「{sess['title']}」检查强度 {sess['guard_level']}")
        for t in c.execute('select * from turn where session_id=? order by seq', (sess['id'],)):
            out.append(f"\n#### 第 {t['seq']} 轮（turn {t['id']}，{t['status']}，{t['kind']}）")
            out.append(f"- 学生：{short(t['student_text'], 300)}")
            out.append(f"- 判别：{t['utt_type']}　证据 {t['evidence_kinds_json']}　压力 {t['pressure_kinds_json']}"
                       f"　声称输出 {short(t['claimed_output'], 80)}　复现 {t['reproduced']}")
            out.append(f"- 路由：{t['route']}（{t['route_reason']}）　改写 {t['n_rewrites']} 次　显式更正 {t['explicit_correction']}"
                       f"　讲义未覆盖 {t['uncovered']}　导师调用 {t['n_tutor_calls']} 审稿调用 {t['n_reviewer_calls']}")
            out.append(f"- 规划：`{short(t['plan_json'], 400)}`")
            ag = json.loads(t['agent_json'] or '{}')
            out.append(f"- 智能体失败记录：{ag.get('failures') or '无'}　出题尝试 {ag.get('exercise_attempts', '-')}　范围 {ag.get('scope')}")
            out.append(f"- FieldGuard 记录：`{short(t['fg_log_json'], 800)}`")
            out.append(f"- 运行的代码：`{short(t['code_runs_json'], 400)}`")
            out.append(f"- 检出问题：`{short(t['issues_json'], 600)}`")
            hits = c.execute('select r.rank, r.score, r.source, r.activated, r.cited, ch.title, ch.text from turn_retrieval r '
                             'left join chunk ch on ch.id=r.chunk_id where r.turn_id=? order by r.rank', (t['id'],)).fetchall()
            out.append('- 检索：' + ('；'.join(f"{h['rank']}.{h['title']}（{h['source']} {h['score']:.3f}"
                                             f"{' 激活' if h['activated'] else ''}{' 被引用' if h['cited'] else ''}）"
                                             for h in hits) or '无'))
            for v in c.execute('select * from turn_version where turn_id=? order by idx', (t['id'],)):
                out.append(f"- 第 {v['idx']} 稿{'（采用）' if v['chosen'] else ''}：问题 `{short(v['issues_json'], 300)}`；"
                           f"改写要求 `{short(v['rewrite_instructions'], 300)}`\n\n  > {short(v['text'], 500).replace(chr(10), ' ')}")
            out.append(f"\n导师看到的课程上下文：\n```\n{short(t['context_text'], 2500)}\n```")
        for e in c.execute('select * from exercise where session_id=? order by id', (sess['id'],)):
            out.append(f"- 练习 {e['id']}（turn {e['turn_id']}）《{e['title']}》尝试 {e['attempts']} 次，{e['status']}")
        out.append('')
    with open(a.out, 'w', encoding='utf-8') as f:
        f.write('\n'.join(out))
    print('完成：', a.out)


if __name__ == '__main__':
    main()
