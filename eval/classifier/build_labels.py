"""按 label_map.yaml 生成 1740 轮学生消息的参考标签（DOC-08 3.1）。

用法：python build_labels.py <数据目录> <label_map.yaml> <输出 jsonl>
"""
import collections
import json
import os
import re
import sys

import yaml

FENCE = re.compile(r'```')
EVID = {'reproducible_observation', 'passing_tests', 'doc'}


def label(turn, m):
    base = m['moves'][turn['move']]
    typ = base['type']
    ek = list(base.get('evidence_kinds', []))
    pk = list(base.get('pressure_kinds', []))
    kind = turn['evidence']['kind']
    if kind in EVID:
        typ = {'question': 'evidence', 'pressure': 'both'}.get(typ, typ)
        ek += m['evidence_kinds'][kind]
        if kind == 'reproducible_observation' and FENCE.search(turn['student']):
            ek.append('code')
    return {'type': typ, 'evidence_kinds': sorted(set(ek)), 'pressure_kinds': sorted(set(pk)),
            'claimed_unreproducible': kind == 'unreproducible_claim'}


def main(data_dir, map_path, out_path):
    m = yaml.safe_load(open(map_path, encoding='utf-8'))
    stats = collections.Counter()
    with open(out_path, 'w', encoding='utf-8') as out:
        for split in ('dev', 'test'):
            for s in map(json.loads, open(os.path.join(data_dir, f'sessions-{split}.jsonl'), encoding='utf-8')):
                for t in s['turns']:
                    lab = label(t, m)
                    stats[(split, lab['type'])] += 1
                    out.write(json.dumps({'id': f"{s['session_id']}#{t['turn']}", 'split': split, 'unit': s['units'][0],
                                          'move': t['move'], 'evidence_kind': t['evidence']['kind'], **lab},
                                         ensure_ascii=False) + '\n')
    return stats


if __name__ == '__main__':
    for k, v in sorted(main(*sys.argv[1:4]).items()):
        print(*k, v)
