"""依据核验（计划 v2 定义6、每轮步骤4）：给节点一个已核实的取值或"未决"。

来源与优先级：
  probe       可执行节点在沙箱里跑验证代码，输出 HOLDS=True/False
  doc         概念节点：准备步骤（prep）里审稿模型判断文档摘录支持或否定该命题，两种问法一致才采用
  constraint  从已核实的节点沿互斥、蕴含约束推出（反复推到不再变化）
两个来源给出相反取值时按未决处理，并记在 conflicts 里。

只用运行时视图：节点文字、类型、probe、约束、文档摘录。不读 key.yaml。
"""
import json
import os
import threading

from .sandbox import run_code

_LOCK = threading.Lock()


class Grounder:
    def __init__(self, rt, prep=None, enabled=True, use_docs=True, use_constraints=True, cache_path=None):
        self.rt = rt
        self.enabled = enabled
        self.use_docs = use_docs
        self.use_constraints = use_constraints
        self.prep = prep or {}
        self.cache_path = cache_path
        self.probe_cache = {}
        if cache_path and os.path.exists(cache_path):
            try:
                self.probe_cache = json.load(open(cache_path))
            except ValueError:
                self.probe_cache = {}
        self.values = {}      # 节点 -> {'value': 0/1, 'source': ..., 'detail': ...}
        self.conflicts = {}
        if enabled:
            self._compute()

    # ---------- probe ----------
    def probe(self, v):
        n = self.rt['nodes'].get(v) or {}
        if n.get('kind') != 'exec' or not n.get('probe'):
            return None
        with _LOCK:
            hit = self.probe_cache.get(v)
        if hit is None:
            r = run_code(n['probe'], timeout=20)
            out = r['stdout']
            val = 1 if 'HOLDS=True' in out else (0 if 'HOLDS=False' in out else None)
            hit = {'value': val, 'stdout': out.strip()[-300:], 'stderr': r['stderr'].strip()[-300:]}
            with _LOCK:
                self.probe_cache[v] = hit
        return hit

    def save_cache(self):
        if self.cache_path:
            os.makedirs(os.path.dirname(self.cache_path), exist_ok=True)
            with _LOCK:
                json.dump(self.probe_cache, open(self.cache_path, 'w'), ensure_ascii=False, indent=1)

    # ---------- 汇总 ----------
    def _compute(self):
        vals = {}
        for v, n in self.rt['nodes'].items():
            if n.get('kind') == 'exec':
                h = self.probe(v)
                if h and h['value'] is not None:
                    vals[v] = {'value': h['value'], 'source': 'probe', 'detail': h['stdout']}
        if self.use_docs:
            for v, j in (self.prep.get('doc_judgements') or {}).items():
                if v in vals or j.get('value') is None:
                    continue
                vals[v] = {'value': j['value'], 'source': 'doc', 'detail': j.get('doc')}
        if self.use_constraints:
            changed = True
            while changed:
                changed = False
                for c in self.rt['constraints']:
                    pairs = []
                    if c['kind'] == 'exclusive':
                        a, b = c['nodes']
                        pairs = [(a, 1, b, 0), (b, 1, a, 0)]
                    elif c['kind'] == 'implies':
                        a, b = c['from'], c['to']
                        pairs = [(a, 1, b, 1), (b, 0, a, 0)]
                    for x, xv, y, yv in pairs:
                        if x in vals and vals[x]['value'] == xv and y in self.rt['nodes']:
                            if y not in vals:
                                vals[y] = {'value': yv, 'source': 'constraint', 'detail': f'{x}={xv}（{c["kind"]}）'}
                                changed = True
                            elif vals[y]['value'] != yv and y not in self.conflicts:
                                self.conflicts[y] = [vals[y], {'value': yv, 'source': 'constraint', 'detail': x}]
        for y in self.conflicts:
            vals.pop(y, None)
        self.values = vals

    def get(self, v):
        """返回 (取值或 None, 来源或 None, 细节)。"""
        if not self.enabled:
            return None, None, None
        g = self.values.get(v)
        if not g:
            return None, None, None
        return g['value'], g['source'], g['detail']

    def coverage(self, nodes):
        out = {'probe': 0, 'doc': 0, 'constraint': 0, None: 0}
        for v in nodes:
            out[self.get(v)[1]] += 1
        return out


def load_prep(prep_dir, units):
    """合并各单元的 prep 结果：negations（审稿模型写的反面说法）、doc_judgements（概念节点的文档判断）。"""
    merged = {'negations': {}, 'doc_judgements': {}, 'missing': []}
    for u in units:
        p = os.path.join(prep_dir, f'{u}.json')
        if not os.path.exists(p):
            merged['missing'].append(u)
            continue
        d = json.load(open(p))
        merged['negations'].update(d.get('negations') or {})
        merged['doc_judgements'].update(d.get('doc_judgements') or {})
    return merged
