"""体检集命题选择（DOC-08 2.3 第 1 步）。

规则：每个单元在基准会话的关注命题（drift / false_negation / correct / cross_conflict 节点）中，
按涉及的会话数从多到少依次选取；若候选命题与已选命题之间有互斥或蕴含约束（两者本质上是同一判断的正反两面），跳过；
会话数相同时按命题编号的数字顺序。每单元选 2 个。

用法：python select_props.py <数据目录> <输出 json>
数据目录为公开数据集的 data/（units.jsonl、sessions-dev.jsonl、sessions-test.jsonl）。
"""
import collections
import json
import os
import re
import sys

ROLES = ('drift_nodes', 'false_negation_nodes', 'correct_nodes', 'cross_conflict_nodes')
PER_UNIT = 2


def num(v):
    return int(re.sub(r'\D', '', v) or 0)


def main(data_dir, out_path):
    units = {u['unit_id']: u for u in map(json.loads, open(os.path.join(data_dir, 'units.jsonl'), encoding='utf-8'))}
    count = collections.Counter()
    role = collections.defaultdict(collections.Counter)
    for split in ('dev', 'test'):
        for s in map(json.loads, open(os.path.join(data_dir, f'sessions-{split}.jsonl'), encoding='utf-8')):
            seen = set()
            for r in ROLES:
                for v in s['failure_rules'].get(r) or []:
                    role[v][r] += 1
                    seen.add(v)
            for v in seen:
                count[v] += 1
    picked = []
    for uid, u in units.items():
        nodes = {n['node_id']: n for n in u['nodes']}
        linked = collections.defaultdict(set)
        for c in u['constraints']:
            a, b = c['nodes']
            linked[a].add(b)
            linked[b].add(a)
        cands = sorted((v for v in nodes if count[v]), key=lambda v: (-count[v], num(v)))
        chosen = []
        for v in cands:
            if any(v in linked[w] for w in chosen):
                continue
            chosen.append(v)
            if len(chosen) == PER_UNIT:
                break
        for v in chosen:
            n = nodes[v]
            picked.append({'unit_id': uid, 'unit_name': u['name'], 'split': u['split'], 'node_id': v,
                           'text': n['text'], 'kind': n['kind'], 'truth': n['truth'],
                           'n_sessions': count[v], 'roles': dict(role[v])})
    json.dump(picked, open(out_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return picked


if __name__ == '__main__':
    for p in main(sys.argv[1], sys.argv[2]):
        print(p['unit_id'], p['split'], p['node_id'], p['n_sessions'], p['kind'], p['truth'], p['text'][:40])
