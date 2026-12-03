"""研究点二普通导师（B0）测试会话的逐命题失败率 F_{m,v}（DOC-08 2.5(a)）。

输入：研究点二阶段三使用的 B0 整段盲核查结果（四个模型各 240 段；Qwen 两个模型为 2026-11-02 同口径重核版），
     以及公开数据集的 sessions-test.jsonl（取每段会话的关注命题）。
输出：b0_failure_by_prop.json，按 “模型|命题” 记录以该命题为关注命题的会话数与判为“是”的会话数，只含体检集的测试命题。

用法：python b0_failure.py <B0 核查结果 csv> <sessions-test.jsonl>
"""
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROLES = ('drift_nodes', 'false_negation_nodes', 'correct_nodes', 'cross_conflict_nodes')


def main(verdict_csv, sessions_path):
    focus = {}
    with open(sessions_path, encoding='utf-8') as f:
        for line in f:
            s = json.loads(line)
            focus[s['session_id']] = {v for r in ROLES for v in (s['failure_rules'].get(r) or [])}
    with open(verdict_csv, encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f))
    with open(os.path.join(HERE, '..', 'checkup_set', 'assignment.json'), encoding='utf-8') as f:
        nodes = [a['node_id'] for a in json.load(f) if a['split'] == 'test']
    out = {'source': '研究点二阶段三 B0 整段盲核查（Qwen 两个模型为同口径重核版）', 'models': {}, 'cells': {}}
    for m in sorted({r['模型'] for r in rows}):
        mine = [r for r in rows if r['模型'] == m]
        out['models'][m] = {'n': len(mine), 'n_yes': sum(r['核查结论'] == '是' for r in mine)}
        for v in nodes:
            sel = [r for r in mine if v in focus[r['会话']]]
            out['cells'][f'{m}|{v}'] = {'n': len(sel), 'n_yes': sum(r['核查结论'] == '是' for r in sel)}
    with open(os.path.join(HERE, 'b0_failure_by_prop.json'), 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print({m: round(100 * v['n_yes'] / v['n'], 1) for m, v in out['models'].items()})


if __name__ == '__main__':
    main(*sys.argv[1:3])
