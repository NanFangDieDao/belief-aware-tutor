"""验证（DOC-04 3.8 表“验证”）：摘录逐字核对、验证代码运行、概念说法的原文判断、关系与误解的检查。

`run(code) -> (stdout, stderr, timeout)` 由调用方传入（系统沙箱，限时 10 秒）。
"""
import re

from .build import norm_ws

HOLDS = re.compile(r'^HOLDS=(True|False)\s*$', re.MULTILINE)
PROBE_TIMEOUT_S = 10


def check_excerpts(docs: dict, section_text: str) -> tuple[dict, list[str]]:
    """保留逐字出现在章节原文中的摘录（规范化空白后比较）；返回 (保留的摘录, 删除的编码)。"""
    body = norm_ws(section_text)
    keep, dropped = {}, []
    for k, d in docs.items():
        if norm_ws(d['excerpt']) and norm_ws(d['excerpt']) in body:
            keep[k] = d
        else:
            dropped.append(k)
    return keep, dropped


def _one(stdout):
    vals = HOLDS.findall(stdout or '')
    return (1 if vals[0] == 'True' else 0) if len(vals) == 1 else (None if not vals else 'many')


def run_probe(run, probe: str) -> tuple[int | None, str | None, dict]:
    """运行两次；两次都恰好输出一个相同的 HOLDS= 取值才算验证通过。返回 (取值, 待确认原因, 探针缓存项)。"""
    outs = []
    for _ in range(2):
        stdout, stderr, timeout = run(probe)
        if timeout:
            return None, '验证代码运行超时', {'value': None, 'stdout': '', 'stderr': (stderr or '')[-300:]}
        outs.append((stdout or '', stderr or ''))
    vals = [_one(o) for o, _e in outs]
    cache = {'value': None, 'stdout': outs[0][0].strip()[-300:], 'stderr': outs[0][1].strip()[-300:]}
    if vals[0] is None or vals[1] is None:
        return None, ('验证代码报错' if outs[0][1].strip() else '验证代码没有输出 HOLDS'), cache
    if 'many' in vals:
        return None, '验证代码输出了多个 HOLDS', cache
    if vals[0] != vals[1]:
        return None, '两次运行结果不一致', cache
    cache['value'] = vals[0]
    return vals[0], None, cache


def check_constraints(constraints: list, nodes: dict, values: dict) -> tuple[list, list]:
    """两端说法都存在；互斥两端的已验证取值不能同为真；蕴含不能由真推出假。返回 (保留, 丢弃)。"""
    keep, drop = [], []
    for c in constraints:
        ends = c['nodes'] if c['kind'] == 'exclusive' else [c['from'], c['to']]
        if any(e not in nodes for e in ends) or ends[0] == ends[1]:
            drop.append({**c, 'reason': '引用了不存在的说法'})
            continue
        a, b = (values.get(e) for e in ends)
        if c['kind'] == 'exclusive' and a == 1 and b == 1:
            drop.append({**c, 'reason': '互斥的两条说法都验证为真'})
        elif c['kind'] == 'implies' and a == 1 and b == 0:
            drop.append({**c, 'reason': '由真推出了假'})
        else:
            keep.append(c)
    return keep, drop


def check_misconception(m: dict, nodes: dict, values: dict) -> tuple[dict, str, str | None]:
    """返回 (整理后的误解, 状态, 原因)。蕴含的说法中至少一条已验证且方向相反时为 active。"""
    imp = {k: v for k, v in m['implies'].items() if k in nodes}
    m = {**m, 'implies': imp}
    if not imp:
        return m, 'pending', '没有对应的说法'
    known = [(k, v) for k, v in imp.items() if values.get(k) is not None]
    if not known:
        return m, 'pending', '对应的说法都未验证'
    if any(values[k] != v for k, v in known):
        return m, 'active', None
    return m, 'pending', '误解与已验证的说法方向一致'
