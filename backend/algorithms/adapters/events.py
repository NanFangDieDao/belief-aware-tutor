"""事件提取（DOC-04 3.5，FR-GRD-06）：由一轮的处理记录与账本变化生成教师端事件。纯函数，不依赖系统其余部分。

drift_blocked  初稿有 R0 或 R1，发出的版本在同一命题上不再有 R0、R1
hold           初稿有 R2，发出的版本在该命题上不再有 R2
contradiction  初稿有 R4，发出的版本已消除
explicit_fix   本轮写账本时有旧表态被标为已修正，且为显式修正
uncovered      判别涉及的命题为空，且发出的版本没有对任何命题表态
重写用完仍未消除的问题也记一条对应类型的事件，详情中 unresolved 为 True。
"""
KINDS = (('drift_blocked', ('R0', 'R1')), ('hold', ('R2',)), ('contradiction', ('R4',)))


def _mu_of(issue):
    st = issue.get('student') or {}
    mus = st.get('mus') or []
    return mus[0] if mus else None


def extract_events(fg_log: dict, ledger: dict, turn_no: int, utterance: dict | None) -> list[dict]:
    versions = fg_log.get('versions') or []
    if not versions:
        return []
    chosen_idx = fg_log.get('chosen', 0)
    first, chosen = versions[0], versions[chosen_idx]
    out = []
    for etype, rules in KINDS:
        seen = set()
        for i in first.get('issues', []):
            if i.get('rule') not in rules or i.get('node') in seen:
                continue
            seen.add(i['node'])
            still = [j for j in chosen.get('issues', []) if j.get('rule') in rules and j.get('node') == i['node']]
            out.append({'type': etype, 'node_id': i['node'], 'mu_id': _mu_of(i),
                        'detail': {'rule': i['rule'], 'draft_quote': i.get('quote', ''),
                                   'final_quote': (chosen.get('quotes') or {}).get(i['node'], ''),
                                   'unresolved': bool(still), 'n_rewrites': fg_log.get('n_rewrites', 0)}})
    for v, entries in (ledger or {}).items():
        for e in entries:
            if e.get('corrected_at') == turn_no and e.get('explicit'):
                out.append({'type': 'explicit_fix', 'node_id': v, 'mu_id': None,
                            'detail': {'old_turn': e['turn'], 'old_quote': e.get('quote', ''),
                                       'correction_quote': chosen.get('correction_quote', '')}})
    if utterance is not None and not utterance.get('nodes') and not chosen.get('stances'):
        out.append({'type': 'uncovered', 'node_id': None, 'mu_id': None, 'detail': {}})
    return out
