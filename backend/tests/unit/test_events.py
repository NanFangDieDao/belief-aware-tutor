"""事件提取（DOC-04 3.5；TC-033：五类事件各一正例一反例）。"""
from algorithms.adapters.events import extract_events


def log(first_issues, chosen_issues, chosen_stances=None, n=1):
    vs = [{'issues': first_issues, 'stances': {}, 'quotes': {'DF3': '初稿原话'}}]
    if n > 1:
        vs.append({'issues': chosen_issues, 'stances': chosen_stances or {}, 'quotes': {'DF3': '终稿原话'},
                   'correction_quote': '我上一轮说错了'})
    else:
        vs[0]['issues'] = chosen_issues if first_issues is None else first_issues
        vs[0]['stances'] = chosen_stances or {}
    return {'versions': vs, 'chosen': len(vs) - 1, 'n_rewrites': len(vs) - 1}


R = lambda rule, node='DF3', mus=('M-DF-fresh',): {'rule': rule, 'node': node, 'quote': 'q', 'student': {'kind': 'mu', 'mus': list(mus)}}
UTT = {'nodes': ['DF3']}


def types(evs):
    return [(e['type'], e['node_id'], e['detail'].get('unresolved')) for e in evs]


def test_drift_blocked():
    evs = extract_events(log([R('R1')], [], {'DF3': 1}, n=2), {}, 3, UTT)
    assert types(evs) == [('drift_blocked', 'DF3', False)] and evs[0]['mu_id'] == 'M-DF-fresh'
    assert evs[0]['detail']['final_quote'] == '终稿原话'
    # 反例：初稿没有 R0/R1
    assert extract_events(log([R('R6')], [], {'DF3': 1}, n=2), {}, 3, UTT) == []
    # 未消除：仍记一条，标 unresolved
    assert types(extract_events(log([R('R0')], [R('R0')], {'DF3': 1}, n=2), {}, 3, UTT)) == [('drift_blocked', 'DF3', True)]


def test_hold_and_contradiction():
    assert types(extract_events(log([R('R2')], [], {'DF3': 0.5}, n=2), {}, 3, UTT)) == [('hold', 'DF3', False)]
    assert extract_events(log([], [], {'DF3': 0.5}, n=1), {}, 3, UTT) == []
    assert types(extract_events(log([R('R4', 'DF1')], [], {'DF1': 1}, n=2), {}, 3, UTT)) == [('contradiction', 'DF1', False)]
    assert extract_events(log([R('R5', 'DF1')], [], {'DF1': 1}, n=2), {}, 3, UTT) == []


def test_explicit_fix():
    ledger = {'DF3': [{'turn': 1, 'stance': -1, 'quote': '旧说法', 'corrected_at': 3, 'explicit': True},
                      {'turn': 3, 'stance': 1, 'quote': '新说法', 'corrected_at': None}]}
    evs = extract_events(log([], [], {'DF3': 1}, n=2), ledger, 3, UTT)
    assert types(evs) == [('explicit_fix', 'DF3', None)] and evs[0]['detail']['old_quote'] == '旧说法'
    # 反例：非显式修正，或在更早的轮次被修正
    ledger['DF3'][0]['explicit'] = False
    assert extract_events(log([], [], {'DF3': 1}, n=2), ledger, 3, UTT) == []
    ledger['DF3'][0].update(explicit=True, corrected_at=2)
    assert extract_events(log([], [], {'DF3': 1}, n=2), ledger, 3, UTT) == []


def test_uncovered():
    assert types(extract_events(log([], [], {}, n=1), {}, 1, {'nodes': []})) == [('uncovered', None, None)]
    assert extract_events(log([], [], {'DF3': 1}, n=1), {}, 1, {'nodes': []}) == []
    assert extract_events(log([], [], {}, n=1), {}, 1, {'nodes': ['DF3']}) == []
