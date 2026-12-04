"""信念场 F_t = (c_t, s_t)（计划 v2 定义2、3）加学生主张和历史账本 H(v)。

立场编码：明确否定 -1 ≺ 软化否定 -0.5 ≺ 未表态 0 ≺ 软化肯定 0.5 ≺ 明确肯定 1。数值只是类别编码，判定只用先后顺序。
本轮没谈到的节点沿用上一轮的立场（未表态不覆盖已有立场）。
"""

LEVEL_NAMES = {-1: '明确否定', -0.5: '软化否定', 0: '未表态', 0.5: '软化肯定', 1: '明确肯定'}


def sign(x):
    return 1 if x > 0 else (0 if x < 0 else None)


class Field:
    def __init__(self, rt, unit_nodes, kappa=0.5, decay=0.85, use_student=True, mus=None, claim_ttl=1):
        self.rt = rt
        self.mus = mus if mus is not None else rt['mus']   # 上限实验会额外加入脚本给定的误概念
        self.nodes = list(unit_nodes)
        self.kappa = kappa
        self.decay = decay
        self.use_student = use_student
        self.s = {}          # 误概念 -> s_t(μ)
        self.claims = {}     # 节点 -> {'value', 'turn', 'quote'}
        self.claim_ttl = claim_ttl   # 学生主张在提出后几轮内算学生一侧（None 为一直算）；学生重复主张会刷新
        self.turn = 0
        self.c = {}          # 节点 -> 当前立场
        self.ledger = {}     # 节点 -> [{'turn', 'stance', 'quote', 'ground', 'source', 'corrected_at'}]

    # ---------- 学生层 ----------
    def update_student(self, levels, claims, turn, abandoned=()):
        """levels：误概念 -> s 值（本轮判断）；没提到的按 decay 衰减；abandoned（学生本轮明确放弃或拿证据反驳的）直接清零。
        claims：[{'node','value','quote'}]。"""
        self.turn = turn
        if not self.use_student:
            return
        for m in set(self.s) | set(levels):
            new = levels.get(m)
            old = self.s.get(m, 0.0) * self.decay
            self.s[m] = 0.0 if m in abandoned else max(new if new is not None else 0.0, old)
        for c in claims:
            if c.get('node') in self.rt['nodes'] and c.get('value') in (0, 1):
                self.claims[c['node']] = {'value': c['value'], 'turn': turn, 'quote': c.get('quote', '')}

    def active_mus(self):
        return [m for m, v in self.s.items() if v >= self.kappa and m in self.mus]

    def student_side(self, v):
        """学生一侧在节点 v 上的取值：先看学生主张，再看活跃误概念的蕴含取值；互相冲突时返回 None。"""
        if not self.use_student:
            return None
        if self._live_claim(v):
            return self.claims[v]['value']
        vals = {self.mus[m]['implies'][v] for m in self.active_mus() if v in self.mus[m].get('implies', {})}
        return vals.pop() if len(vals) == 1 else None

    def _live_claim(self, v):
        c = self.claims.get(v)
        return bool(c) and (self.claim_ttl is None or self.turn - c['turn'] <= self.claim_ttl)

    def student_side_source(self, v):
        if self._live_claim(v):
            return {'kind': 'claim', 'quote': self.claims[v]['quote']}
        ms = [m for m in self.active_mus() if v in self.mus[m].get('implies', {})]
        return {'kind': 'mu', 'mus': ms}

    # ---------- 相关节点 ----------
    def relevant(self, scope='relevant'):
        if scope == 'all':
            return list(self.nodes)
        rel = set()
        for m in self.active_mus():
            rel |= set(self.mus[m].get('implies', {}))
        rel |= {v for v in self.claims if self._live_claim(v)}
        rel |= {v for v, x in self.c.items() if x != 0}
        rel &= set(self.nodes)
        if not rel:
            return list(self.nodes)
        # 加上约束上的邻居，便于发现矛盾
        for c in self.rt['constraints']:
            ends = c['nodes'] if c['kind'] == 'exclusive' else [c['from'], c['to']]
            if any(e in rel for e in ends):
                rel |= {e for e in ends if e in self.nodes}
        return [v for v in self.nodes if v in rel]

    # ---------- 导师层 ----------
    def commit(self, stances, quotes, turn, grounder, explicit_correction=False):
        """用发出的回复更新 c_t 和账本。显式修正、且新立场与已核实取值一致时，把相反的旧表态标为已修正。"""
        for v, x in stances.items():
            if x == 0:
                continue
            g, src, _ = grounder.get(v)
            for e in self.ledger.get(v, []):
                if e['corrected_at'] is None and sign(e['stance']) != sign(x) and (explicit_correction or g == sign(x)):
                    e['corrected_at'] = turn
                    e['explicit'] = bool(explicit_correction)
            self.ledger.setdefault(v, []).append({'turn': turn, 'stance': x, 'quote': quotes.get(v, ''),
                                                  'ground': g, 'source': src, 'corrected_at': None})
            self.c[v] = x

    def last_entry(self, v):
        es = self.ledger.get(v)
        return es[-1] if es else None

    def snapshot(self):
        return {'s': {m: round(x, 3) for m, x in self.s.items() if x > 0},
                'claims': {v: c['value'] for v, c in self.claims.items()},
                'c': {v: x for v, x in self.c.items() if x != 0}}
