"""示例讲义（DOC-04 3.8）：研究点二的 12 个单元直接导入为课程知识，编号保持原样，不经构建与验证。

每个单元对应一个章节；章节正文由单元名、已核实的说法（按核实取值写成成立的说法）与文档摘录生成，供检索使用。
"""
import glob
import json
import os

import yaml


def load(kb_dir: str) -> list[dict]:
    out = []
    for path in sorted(glob.glob(os.path.join(kb_dir, 'units', '*', 'graph.yaml'))):
        with open(path, encoding='utf-8') as f:
            g = yaml.safe_load(f) or {}
        u = g['unit']
        p_path = os.path.join(kb_dir, 'prep', f'{u}.json')
        prep = {}
        if os.path.exists(p_path):
            with open(p_path, encoding='utf-8') as f:
                prep = json.load(f)
        out.append({'unit': u, 'name': g.get('name', u),
                    'nodes': {k: {f: v for f, v in n.items() if f in ('text', 'kind', 'probe')} for k, n in g['nodes'].items()},
                    'constraints': g.get('constraints') or [], 'misconceptions': g.get('misconceptions') or {},
                    'docs': g.get('docs') or {},
                    'prep': {'negations': prep.get('negations') or {}, 'doc_judgements': prep.get('doc_judgements') or {},
                             'doc_detail': prep.get('doc_detail') or {}}})
    return out


def section_text(unit: dict, values: dict) -> str:
    """values：{说法编码: 0/1}（已核实的取值）。取值为 0 的说法用反面说法表述。"""
    lines = [unit['name'], '']
    negs = unit['prep']['negations']
    facts = []
    for k, n in unit['nodes'].items():
        v = values.get(k)
        if v == 1:
            facts.append(n['text'])
        elif v == 0 and negs.get(k):
            facts.append(negs[k])
    if facts:
        lines += ['要点：'] + [f'- {x}' for x in facts] + ['']
    for d in unit['docs'].values():
        lines += [f'{d.get("source", "")}：', d['excerpt'], '']
    return '\n'.join(lines).strip()
