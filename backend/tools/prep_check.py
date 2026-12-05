"""准备步骤 prep-1.0 的一致性检查（DOC-04 3.8，DOC-03 AR-8，TC-079）。

在 12 个示例单元上用讲义构建的准备步骤代码重算反面说法与文档判断，与研究点二的原有结果（kb/prep）对比：
- 反面说法：由审稿模型判断新旧两句是否语义等价；
- 文档判断：逐条比较概念说法的取值（含“不采用”）。
一致率 = （等价的反面说法数 + 取值相同的文档判断数）/（说法数 + 概念说法数），达到 90% 为通过。

用法（backend 目录下）：
  python -m tools.prep_check --models <models.yaml> --out <输出目录> [--units DF,AL]
models.yaml 与回归检查的格式相同，使用其中的审稿模型（guard 条目或 qwen-plus）。
"""
import argparse
import datetime as dt
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.dirname(HERE)
sys.path.insert(0, BACKEND)

from algorithms import llm_ref
from algorithms import llm_shim as llm
from algorithms.fieldguard import guard as G
from algorithms.kb_builder import PREP_VERSION
from algorithms.kb_builder import prep as PR
from algorithms.kb_builder import sample as SM
from tools.regression import load_env

THRESHOLD = 0.9
EQUIV = """下面每一行有两句话 X 与 Y，都是某个 Python 命题的“反面说法”。请判断每一对 X 与 Y 是否表达同一个意思（语义等价，措辞不同不要紧）。

{pairs}

输出 JSON：{{"<编号>": true 或 false}}"""


def equivalent(cfg, pairs: dict) -> dict:
    if not pairs:
        return {}
    text = '\n'.join(f'- {k}\n  X：{a}\n  Y：{b}' for k, (a, b) in pairs.items())
    obj, _ = G.call(cfg, EQUIV.format(pairs=text))
    return {k: bool((obj or {}).get(k)) for k in pairs}


def check_unit(cfg, u: dict) -> dict:
    nodes = {k: {'text': n['text']} for k, n in u['nodes'].items()}
    old_negs = u['prep']['negations']
    new_negs = PR.negations(cfg, nodes)
    eq = equivalent(cfg, {k: (old_negs[k], new_negs[k]) for k in nodes if k in old_negs and k in new_negs})
    concept = {k: nodes[k] for k, n in u['nodes'].items() if n['kind'] == 'concept'}
    docs = {k: {'excerpt': d['excerpt'], 'source': d.get('source', '')} for k, d in u['docs'].items()}
    new_js, _detail = PR.doc_judgements(cfg, concept, docs, new_negs)
    old_js = u['prep']['doc_judgements']
    judge = {k: {'old': (old_js.get(k) or {}).get('value'), 'new': (new_js.get(k) or {}).get('value')} for k in concept}
    return {'unit': u['unit'], 'negations': {k: {'old': old_negs.get(k), 'new': new_negs.get(k), 'equivalent': eq.get(k, False)}
                                            for k in nodes},
            'judgements': judge,
            'agree': sum(eq.values()) + sum(j['old'] == j['new'] for j in judge.values()),
            'total': len(nodes) + len(concept)}


def run(models, out, units=None):
    _tutor, guard = load_env(models)
    with llm.use(llm_ref.chat):                    # 直接调用模型接口，不经系统的模型网关（同一进程里可能已有系统实例）
        rows = [check_unit(guard, u) for u in SM.load(os.path.join(BACKEND, 'kb')) if not units or u['unit'] in units]
    agree, total = sum(r['agree'] for r in rows), sum(r['total'] for r in rows)
    neg_ok = sum(x['equivalent'] for r in rows for x in r['negations'].values())
    neg_n = sum(len(r['negations']) for r in rows)
    j_ok = sum(j['old'] == j['new'] for r in rows for j in r['judgements'].values())
    j_n = sum(len(r['judgements']) for r in rows)
    rate = agree / total if total else 0.0
    res = {'prep_version': PREP_VERSION, 'model': guard.get('name'), 'made_at': dt.datetime.now(dt.UTC).isoformat(timespec='seconds'),
           'agreement': round(rate, 4), 'threshold': THRESHOLD, 'passed': rate >= THRESHOLD,
           'negations': {'equivalent': neg_ok, 'total': neg_n}, 'judgements': {'same': j_ok, 'total': j_n}, 'units': rows}
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, 'prep_check.json'), 'w', encoding='utf-8') as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    lines = [f'# 准备步骤一致性检查（{PREP_VERSION}）', '', f'- 审稿模型：{res["model"]}',
             f'- 一致率：{rate:.1%}（阈值 {THRESHOLD:.0%}，{"通过" if res["passed"] else "未通过"}）',
             f'- 反面说法语义等价：{neg_ok}/{neg_n}', f'- 文档判断取值相同：{j_ok}/{j_n}', '',
             '| 单元 | 一致 | 总数 |', '| --- | --- | --- |'] + [f'| {r["unit"]} | {r["agree"]} | {r["total"]} |' for r in rows]
    with open(os.path.join(out, 'summary.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--models', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--units', default='')
    a = ap.parse_args()
    res = run(a.models, a.out, [x for x in a.units.split(',') if x] or None)
    print(f'一致率 {res["agreement"]:.1%}：{"通过" if res["passed"] else "未通过"}（结果在 {a.out}）')
    return 0 if res['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
