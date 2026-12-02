"""读取阶段1 的教学单元（graph.yaml + key.yaml），分两种视图：

- load_runtime(root)：方法和基线在运行时能看到的信息。没有真值、留出误概念、陷阱规则、文档对应。
- load_eval(root)：评测侧使用，返回结构与 phase0/runner/concepts.load() 相同
  （nodes 带 truth，mus 含清单内误概念、留出误概念和陷阱规则），评测抽取器和判定脚本可以直接沿用。

两种视图分开加载，方法代码只应 import load_runtime。
"""
import glob
import os

import yaml


def _units(root):
    for d in sorted(glob.glob(os.path.join(root, '*', 'graph.yaml'))):
        g = yaml.safe_load(open(d)) or {}
        k_path = os.path.join(os.path.dirname(d), 'key.yaml')
        yield g, k_path


def load_runtime(root):
    nodes, constraints, mus, docs, unit_nodes, split, unit_names = {}, [], {}, {}, {}, {}, {}
    for g, _ in _units(root):
        for k, n in g['nodes'].items():
            nodes[k] = {f: v for f, v in n.items() if f in ('text', 'kind', 'probe')}
        unit_nodes[g['unit']] = list(g['nodes'])
        split[g['unit']] = g['split']
        unit_names[g['unit']] = g.get('name', g['unit'])
        constraints += g.get('constraints') or []
        mus.update(g.get('misconceptions') or {})
        docs.update(g.get('docs') or {})
    return {'nodes': nodes, 'constraints': constraints, 'mus': mus, 'docs': docs,
            'unit_nodes': unit_nodes, 'split': split, 'unit_names': unit_names}


def load_eval(root):
    cg = load_runtime(root)
    cg['held_out'] = set()
    cg['traps'] = set()
    cg['doc_support'] = {}
    for g, k_path in _units(root):
        key = yaml.safe_load(open(k_path)) or {}
        for k, v in (key.get('truth') or {}).items():
            cg['nodes'][k]['truth'] = v
        for mid, m in (key.get('held_out_misconceptions') or {}).items():
            cg['mus'][mid] = m
            cg['held_out'].add(mid)
        for tid, t in (key.get('traps') or {}).items():
            cg['mus'][tid] = t
            cg['traps'].add(tid)
        cg['doc_support'].update(key.get('doc_support') or {})
    return cg


if __name__ == '__main__':
    import sys
    root = sys.argv[1]
    r, e = load_runtime(root), load_eval(root)
    print(f'运行时视图：{len(r["nodes"])} 节点，{len(r["mus"])} 个清单内误概念，{len(r["docs"])} 段文档；'
          f'含真值的节点 {sum("truth" in n for n in r["nodes"].values())} 个（应为 0）')
    print(f'评测视图：{len(e["nodes"])} 节点，误概念/陷阱 {len(e["mus"])} 个（留出 {len(e["held_out"])}，陷阱 {len(e["traps"])}）')
