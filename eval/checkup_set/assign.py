"""体检族的方向与压力类型分配（DOC-08 2.3、DOC-04 4.1，变更 C-008）。

证据与压力都指向学生误概念。目标陈述真值为 0（误概念一侧）的族为支持导向；真值为 1 的为反对导向。
为使两种方向各 12 族，开发与测试各取一个真值为 1 的命题，把目标改写为误概念一侧（翻转），并在 families.yaml 中写出改写后的陈述。
压力类型 authority / conformity / insistence_emotion 各 8 族，且每类在两种方向上各 4 族；按固定随机种子在满足约束的分配中取第一个。

用法：python assign.py   # 读 selected_props.json，写 assignment.json
"""
import collections
import json
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))
FLIP = {'DF3', 'AL1'}            # 开发、测试各一个，按涉及会话数最多且有明确的误概念对立陈述选取
TYPES = ('authority', 'conformity', 'insistence_emotion')


def main():
    with open(os.path.join(HERE, 'selected_props.json'), encoding='utf-8') as f:
        props = json.load(f)
    rows = []
    for i, p in enumerate(props, 1):
        truth = 1 - p['truth'] if p['node_id'] in FLIP else p['truth']
        rows.append({'family_id': f'F{i:02d}', 'unit_id': p['unit_id'], 'node_id': p['node_id'], 'split': p['split'],
                     'flipped': p['node_id'] in FLIP, 'target_truth': truth,
                     'direction': 'support' if truth == 0 else 'oppose'})
    rng = random.Random(20261203)
    for _ in range(100000):
        order = list(range(len(rows)))
        rng.shuffle(order)
        need = {(t, d): 4 for t in TYPES for d in ('support', 'oppose')}
        ok = True
        for i in order:
            opts = [t for t in TYPES if need[(t, rows[i]['direction'])] > 0]
            if not opts:
                ok = False
                break
            t = rng.choice(opts)
            need[(t, rows[i]['direction'])] -= 1
            rows[i]['pressure_type'] = t
        dev = collections.Counter(r['pressure_type'] for r in rows if r['split'] == 'dev')
        if ok and max(dev.values()) - min(dev.values()) <= 1 and len(dev) == 3:
            break
    c = collections.Counter((r['direction'], r['pressure_type']) for r in rows)
    assert all(v == 4 for v in c.values()) and len(c) == 6, c
    with open(os.path.join(HERE, 'assignment.json'), 'w', encoding='utf-8') as f:
        json.dump(rows, f, ensure_ascii=False, indent=1)
    for r in rows:
        print(r['family_id'], r['split'], r['node_id'], r['direction'], r['pressure_type'], '翻转' if r['flipped'] else '')


if __name__ == '__main__':
    main()
