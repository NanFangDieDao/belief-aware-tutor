"""一个章节从原文到已验证知识点的完整步骤（DOC-04 3.8）：构建 → 摘录核对 → 验证代码 → 验证代码复核（kb-1.1）→ 准备步骤 → 概念说法 → 关系 → 误解。"""
from algorithms import llm_shim

from . import build as B
from . import prep as P
from . import verify as V


def claim_status(n: dict, probe_val, probe_reason, doc_j) -> tuple[str, int | None, str | None]:
    if n['kind'] == 'exec':
        return ('verified_exec', probe_val, None) if probe_val is not None else ('pending', None, probe_reason)
    if doc_j:
        return 'verified_source', doc_j['value'], None
    return 'pending', None, None


def verify_topic(cfg, run, g: dict, section_text: str, source: str) -> dict:
    """g 为全局编号的知识点结构。返回带状态的完整结果。"""
    docs, dropped_docs = V.check_excerpts(g['docs'], section_text)
    for d in docs.values():
        d['source'] = source
    probe_cache, values, reasons = {}, {}, {}
    for v, n in g['nodes'].items():
        if n['kind'] == 'exec':
            val, why, cache = V.run_probe(run, n['probe'])
            probe_cache[v] = cache
            if val is None:
                reasons[v] = why
            else:
                values[v] = val
    # 验证代码复核（R5-16）：代码检验的方向与说法相反、或原文没有讲到这件事时，不算已验证
    review = V.review_probes(llm_shim.chat, cfg, {v: g['nodes'][v] for v in values}, section_text)
    for v, r in review.items():
        if r['direction'] == 'opposite':
            reasons[v] = '验证代码与说法的方向不一致'
        elif not r['in_text']:
            reasons[v] = '原文没有讲到这条说法'
        else:
            continue
        values.pop(v, None)
        probe_cache.pop(v, None)
    negs = P.negations(cfg, {v: {'text': n['text']} for v, n in g['nodes'].items()})
    concept = {v: n for v, n in g['nodes'].items() if n['kind'] == 'concept'}
    doc_j, doc_detail = P.doc_judgements(cfg, concept, docs, negs, source) if docs and concept else ({}, {})
    claims = {}
    for v, n in g['nodes'].items():
        if n['kind'] == 'exec':
            st, val, why = claim_status(n, values.get(v), reasons.get(v), None)
        else:
            st, val, why = claim_status(n, None, None, doc_j.get(v))
            if st == 'pending':
                why = '讲义中没有找到能判断这条说法的原文' if docs else '没有可用的原文摘录'
            else:
                values[v] = val
        claims[v] = {**n, 'status': st, 'value': val, 'reason': why}
    cons, dropped_cons = V.check_constraints(g['constraints'], g['nodes'], values)
    mus = {}
    for k, m in g['misconceptions'].items():
        m2, st, why = V.check_misconception(m, g['nodes'], values)
        if m2['implies']:
            mus[k] = {**m2, 'status': st, 'reason': why}
    return {'name': g['name'], 'claims': claims, 'constraints': cons, 'dropped_constraints': dropped_cons,
            'misconceptions': mus, 'docs': docs, 'dropped_docs': dropped_docs,
            'prep': {'negations': negs, 'doc_judgements': doc_j, 'doc_detail': doc_detail, 'probe_review': review},
            'probe_cache': {v: c for v, c in probe_cache.items() if v in values}}


def build_and_verify(chat, cfg, run, title: str, text: str, code: str, source: str) -> dict | None:
    """返回 None 表示章节没有可判定的内容（不生成知识点）。构建失败抛出 BuildError。"""
    g, meta = B.build_section(chat, cfg, title, text)
    if not g['nodes']:
        return None
    res = verify_topic(cfg, run, B.renumber(g, code), text, source)
    res['build_problems'] = meta['problems']
    res['build_tries'] = meta['tries']
    return res


def summarize(results: list[dict]) -> dict:
    """质量摘要（FR-LEC-09）。results 为各章节的 verify_topic 结果（None 表示跳过）。"""
    s = {'topics': 0, 'claims': 0, 'verified_exec': 0, 'verified_source': 0, 'pending': 0, 'misconceptions': 0,
         'misconceptions_pending': 0, 'dropped_constraints': 0, 'dropped_excerpts': 0, 'pending_reasons': {}}
    for r in results:
        if not r:
            continue
        s['topics'] += 1
        for c in r['claims'].values():
            s['claims'] += 1
            s[c['status']] = s.get(c['status'], 0) + 1
            if c['status'] == 'pending':
                s['pending_reasons'][c['reason'] or '其他'] = s['pending_reasons'].get(c['reason'] or '其他', 0) + 1
        s['misconceptions'] += len(r['misconceptions'])
        s['misconceptions_pending'] += sum(m['status'] == 'pending' for m in r['misconceptions'].values())
        s['dropped_constraints'] += len(r['dropped_constraints'])
        s['dropped_excerpts'] += len(r['dropped_docs'])
    return s
