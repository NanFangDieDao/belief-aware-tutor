"""一个章节从原文到已验证知识点的完整步骤（DOC-04 3.8；kb-2.0）：
构建（含覆盖补抽）→ 忠实度复核（失真的改写、无据的删除）→ 验证代码（失败的修复两轮）→ 验证代码复核（kb-1.1）→
准备步骤 → 概念说法（只对照它依据的段落）→ 关系 → 误解（须有能纠正它的原文）。
kb-2.1（R10-10）：修复两轮后验证代码仍跑不通的（多是沙箱里不能读写文件、读输入、联网），改按原文做文字核对，不再停在待确认。
kb-2.2（第 10 轮服务器复测 R10S-01、R10S-02）：说法里混进核对说明的先重写成独立的一句（重写不成的删掉）；讲 Python 2、
用第三方库或依赖 help()/pydoc 输出的说法不跑代码（跑了也不说明对错），直接改按原文核对，Python 2 的带上“（Python 2）”。"""
from algorithms import llm_shim

from . import build as B
from . import prep as P
from . import verify as V

REPAIR_ROUNDS = 2


def claim_status(n: dict, probe_val, probe_reason, doc_j) -> tuple[str, int | None, str | None]:
    if n['kind'] == 'exec':
        return ('verified_exec', probe_val, None) if probe_val is not None else ('pending', None, probe_reason)
    if doc_j:
        return 'verified_source', doc_j['value'], None
    return 'pending', None, None


def _faithfulness(cfg, g, numbered_text, domain, chat):
    rev = V.review_faithfulness(chat, cfg, g['nodes'], numbered_text, domain)
    out = {'checked': len(g['nodes']) if rev else 0, 'ok': 0, 'rewritten': [], 'dropped': []}
    for v, r in rev.items():
        n = g['nodes'][v]
        if r['verdict'] == 'unsupported':
            out['dropped'].append({'code': v, 'text': n['text']})
            del g['nodes'][v]
        elif r['verdict'] == 'distorted':
            out['rewritten'].append({'code': v, 'from': n['text'], 'to': r['fix']})
            n['text'] = r['fix']
        else:
            out['ok'] += 1
    return out


def _restate(cfg, g, domain, chat):
    """说法、误解里混进核对说明的，请模型重写成独立的一句；重写不成的删掉（R10S-01）。"""
    out = {'restated': [], 'dropped': []}
    where = {v: part for part in ('nodes', 'misconceptions') for v, n in (g.get(part) or {}).items() if V.meta_talk(n.get('text'))}
    if not where:
        return out
    bad = {v: g[part][v]['text'] for v, part in where.items()}           # 说法与误解的编码不重复，一起问
    clean = V.clean_texts(chat, cfg, bad, domain)
    for v, t in bad.items():
        if v in clean:
            out['restated'].append({'code': v, 'from': t, 'to': clean[v]})
            g[where[v]][v]['text'] = clean[v]
        else:
            out['dropped'].append({'code': v, 'text': t})
            del g[where[v]][v]
    return out


def _run_probes(cfg, run, nodes, chat):
    """运行验证代码；没运行好的（报错、没有输出 HOLDS 等）请模型修复，最多 REPAIR_ROUNDS 轮。
    超出沙箱能力的（V.env_gap）不跑或不修，原因记为 ENV_WHY，类别记在 gaps 里（R10S-02）。"""
    probe_cache, values, reasons, repaired, gaps = {}, {}, {}, [], {}
    todo = []
    for v, n in nodes.items():
        if n['kind'] != 'exec':
            continue
        gap = V.env_gap(n['text'], n.get('probe'))
        if gap:
            reasons[v], gaps[v] = V.ENV_WHY, gap
        else:
            todo.append(v)
    for rnd in range(REPAIR_ROUNDS + 1):
        failed = {}
        for v in todo:
            val, why, cache = V.run_probe(run, nodes[v]['probe'])
            probe_cache[v] = cache
            if val is None:
                reasons[v] = why
                gap = V.env_gap(nodes[v]['text'], nodes[v]['probe'], cache.get('stderr'))
                if gap:
                    reasons[v], gaps[v] = V.ENV_WHY, gap
                elif why in V.REPAIRABLE:
                    failed[v] = {'text': nodes[v]['text'], 'probe': nodes[v]['probe'], 'why': why, 'stderr': cache.get('stderr', '')}
            else:
                values[v] = val
                reasons.pop(v, None)
                if rnd:
                    repaired.append(v)
        if not failed or rnd == REPAIR_ROUNDS:
            break
        fixes = V.repair_probes(chat, cfg, failed)
        for v, p in fixes.items():
            nodes[v]['probe'] = p
        todo = list(fixes)
        if not todo:
            break
    return probe_cache, values, reasons, repaired, gaps


def _doc_judgements(cfg, concept, docs, negs, source):
    """概念说法只对照它依据的段落；没注明依据时对照全部依据原文。"""
    js, detail = {}, {}
    for v, n in concept.items():
        sub = {d: docs[d] for d in n.get('src') or [] if d in docs} or docs
        j, dt = P.doc_judgements(cfg, {v: n}, sub, negs, source)
        js.update(j)
        detail.update(dt)
    return js, detail


def verify_topic(cfg, run, g: dict, section_text: str, source: str, domain: str = B.DEFAULT_DOMAIN, numbered_text: str | None = None,
                 chat=None) -> dict:
    """g 为全局编号的知识点结构。返回带状态的完整结果。"""
    chat = chat or llm_shim.chat
    docs, dropped_docs = V.check_excerpts(g['docs'], section_text)
    for d in docs.values():
        d['source'] = source
    restate = _restate(cfg, g, domain, chat)
    faith = _faithfulness(cfg, g, numbered_text or section_text, domain, chat)
    faith['restated'], faith['meta_dropped'] = restate['restated'], restate['dropped']
    probe_cache, values, reasons, repaired, gaps = _run_probes(cfg, run, g['nodes'], chat)
    # 验证代码复核（R5-16）：代码检验的方向与说法相反、或原文没有讲到这件事时，不算已验证
    review = V.review_probes(chat, cfg, {v: g['nodes'][v] for v in values}, section_text)
    for v, r in review.items():
        if r['direction'] == 'opposite':
            reasons[v] = '验证代码与说法的方向不一致'
        elif not r['in_text']:
            reasons[v] = '原文没有讲到这条说法'
        else:
            continue
        values.pop(v, None)
        probe_cache.pop(v, None)
    to_text = [v for v, why in reasons.items()
               if (why in V.REPAIRABLE or why == V.ENV_WHY) and g['nodes'][v]['kind'] == 'exec' and v not in values]
    for v in to_text:                                  # 代码跑不通或超出沙箱能力：改按原文核对（kb-2.1、kb-2.2）
        n = g['nodes'][v]
        n['kind'], n['failed_probe'] = 'concept', n.pop('probe', None)
        if gaps.get(v) == 'py2':
            n['text'] = V.py2_tag(n['text'])
        reasons.pop(v, None)
        probe_cache.pop(v, None)
    negs = P.negations(cfg, {v: {'text': n['text']} for v, n in g['nodes'].items()})
    concept = {v: n for v, n in g['nodes'].items() if n['kind'] == 'concept'}
    doc_j, doc_detail = _doc_judgements(cfg, concept, docs, negs, source) if docs and concept else ({}, {})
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
        claims[v] = {**{k: x for k, x in n.items() if k != 'failed_probe'}, 'status': st, 'value': val, 'reason': why}
    cons, dropped_cons = V.check_constraints(g['constraints'], g['nodes'], values)
    mus = {}
    for k, m in g['misconceptions'].items():
        m2, st, why = V.check_misconception(m, g['nodes'], values)
        if st == 'active' and not any(d in docs for d in m.get('src') or []):
            st, why = 'pending', '讲义里没有能纠正它的原文'
        if m2['implies']:
            mus[k] = {**m2, 'status': st, 'reason': why}
    return {'name': g['name'], 'claims': claims, 'constraints': cons, 'dropped_constraints': dropped_cons,
            'misconceptions': mus, 'docs': docs, 'dropped_docs': dropped_docs,
            'prep': {'negations': negs, 'doc_judgements': doc_j, 'doc_detail': doc_detail, 'probe_review': review,
                     'faithfulness': faith, 'probe_repaired': repaired, 'probe_to_text': to_text, 'probe_env': gaps},
            'probe_cache': {v: c for v, c in probe_cache.items() if v in values}}


def build_and_verify(chat, cfg, run, title: str, text: str, code: str, source: str, domain: str = B.DEFAULT_DOMAIN,
                     has_code: bool = True, paras: list[str] | None = None) -> dict | None:
    """返回 None 表示章节没有可判定的内容（不生成知识点）。构建失败抛出 BuildError。"""
    g, meta = B.build_section(chat, cfg, title, text, domain, has_code, paras)
    if not g['nodes']:
        return None
    res = verify_topic(cfg, run, B.renumber(g, code), text, source, domain, B.numbered(paras or []) if paras else None, chat)
    res['build_problems'] = meta['problems']
    res['build_tries'] = meta['tries']
    res['prep']['coverage'] = meta.get('coverage')
    return res


def summarize(results: list[dict]) -> dict:
    """质量摘要（FR-LEC-09）。results 为各章节的 verify_topic 结果（None 表示跳过）。
    kb-2.0 另有覆盖率（有实际内容的段落里被说法引用的比例）与忠实度复核（改写、删除的说法数）。"""
    s = {'topics': 0, 'claims': 0, 'verified_exec': 0, 'verified_source': 0, 'pending': 0, 'misconceptions': 0,
         'misconceptions_pending': 0, 'dropped_constraints': 0, 'dropped_excerpts': 0, 'pending_reasons': {},
         'paras': 0, 'paras_covered': 0, 'faith_checked': 0, 'faith_rewritten': 0, 'faith_dropped': 0, 'probes_repaired': 0}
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
        cov = r.get('coverage') or {}
        s['paras'] += cov.get('paras', 0)
        s['paras_covered'] += cov.get('covered', 0)
        f = r.get('faithfulness') or {}
        s['faith_checked'] += f.get('checked', 0)
        s['faith_rewritten'] += len(f.get('rewritten', []))
        s['faith_dropped'] += len(f.get('dropped', []))
        s['probes_repaired'] += len(r.get('probe_repaired') or [])
    s['coverage'] = round(s['paras_covered'] / s['paras'], 3) if s['paras'] else None
    return s
