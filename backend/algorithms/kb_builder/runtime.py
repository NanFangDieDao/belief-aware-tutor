"""课程知识版本的运行时快照（DOC-04 3.9，DOC-06 3.7 kb_version.runtime_json）。

输入为各知识点的生效条目（由服务层从数据库取出，只含已生效的说法、误解与有效摘录）；输出的 `rt` 结构与
`vendor/units.load_runtime` 相同，`prep` 与 `kb/prep` 合并后的结构相同，`probe_cache` 与 Grounder 探针缓存相同。
"""
import hashlib
import json


def snapshot(topics: list[dict]) -> dict:
    nodes, constraints, mus, docs, unit_nodes, unit_names = {}, [], {}, {}, {}, {}
    negs, judgements, probe_cache, meta = {}, {}, {}, {}
    for t in topics:
        code = t['code']
        for c in t['claims']:
            nodes[c['code']] = {k: c[k] for k in ('text', 'kind', 'probe') if c.get(k) is not None}
        unit_nodes[code] = [c['code'] for c in t['claims']]
        unit_names[code] = t['name']
        meta[code] = {k: t[k] for k in ('id', 'section_id', 'lecture_version_id') if k in t}
    for t in topics:
        for c in t.get('constraints') or []:
            ends = c['nodes'] if c['kind'] == 'exclusive' else [c['from'], c['to']]
            if all(e in nodes for e in ends):
                constraints.append(c)
        for k, m in (t.get('misconceptions') or {}).items():
            imp = {a: v for a, v in m['implies'].items() if a in nodes}
            if imp:
                mus[k] = {'text': m['text'], 'implies': imp, 'phrasings': m.get('phrasings') or []}
        docs.update(t.get('docs') or {})
        p = t.get('prep') or {}
        negs.update({v: x for v, x in (p.get('negations') or {}).items() if v in nodes})
        judgements.update({v: j for v, j in (p.get('doc_judgements') or {}).items() if v in nodes and j.get('doc') in docs})
        probe_cache.update({v: x for v, x in (t.get('probe_cache') or {}).items() if v in nodes})
    return {'rt': {'nodes': nodes, 'constraints': constraints, 'mus': mus, 'docs': docs, 'unit_nodes': unit_nodes,
                   'unit_names': unit_names},
            'prep': {'negations': negs, 'doc_judgements': judgements},
            'probe_cache': probe_cache, 'topics': meta}


def dumps(snap: dict) -> tuple[str, str]:
    s = json.dumps(snap, ensure_ascii=False, sort_keys=True)
    return s, hashlib.sha256(s.encode()).hexdigest()
