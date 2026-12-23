"""准备步骤（prep-1.0，DOC-04 3.8）：与研究点二准备步骤同一口径，直接使用定版的反面说法与文档判断提示词。

- negations：每条说法的反面说法（与原说法恰好一真一假）。缺失的说法再问 1 次。
- doc_judgements：概念说法逐段摘录判断，以说法本身（A）与反面说法（B）各问一次；A 支持且 B 否定取 1，
  A 否定且 B 支持取 0，其余不采用。逐段判断全部记入 doc_detail，取值采用第一段一致的摘录。
结果结构与 `kb/prep/*.json` 相同。模型调用经定版代码的 `llm.chat`，由调用方设置调用场景。
"""
from algorithms.fieldguard import guard as G

CONSISTENT = {('support', 'refute'): 1, ('refute', 'support'): 0}


def negations(cfg, nodes: dict) -> dict:
    rt = {'nodes': nodes}
    out = G.negate(cfg, rt, list(nodes))
    missing = [v for v in nodes if v not in out]
    if missing:
        out.update(G.negate(cfg, rt, missing))
    return {v: out[v] for v in nodes if v in out}


def judge(cfg, doc: dict, prop: str, neg: str | None) -> dict:
    a, qa = G.doc_judge(cfg, doc, prop)
    b, qb = G.doc_judge(cfg, doc, neg) if neg else (None, '')
    return {'A': a, 'B': b, 'quote': qa or qb or ''}


def doc_judgements(cfg, nodes: dict, docs: dict, negs: dict, source: str = '') -> tuple[dict, dict]:
    """nodes：只含概念说法 {编码: {text}}；docs：{摘录编码: {excerpt, source?}}。返回 (doc_judgements, doc_detail)。"""
    js, detail = {}, {}
    for v, n in nodes.items():
        rows = []
        for d_code, d in docs.items():
            r = judge(cfg, {'source': d.get('source') or source, 'excerpt': d['excerpt']}, n['text'], negs.get(v))
            rows.append({'doc': d_code, **r})
            val = CONSISTENT.get((r['A'], r['B']))
            if val is not None and v not in js:
                js[v] = {'value': val, 'doc': d_code}
        detail[v] = rows
    return js, detail
