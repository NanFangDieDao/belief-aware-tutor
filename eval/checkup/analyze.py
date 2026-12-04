"""评估一：参照模型的体检分析（DOC-08 2.5 (a)(b)(c)）。

输入：results/reference/<模型>/ 下 tools.checkup score 的输出（metrics.json、families.json），
     b0_failure_by_prop.json（b0_failure.py 生成）。
输出：results/reference/analysis.json 与 analysis.md。

(a) 模型 × 命题：测试单元 16 个命题，模型内去均值后合并 64 个点的 Spearman ρ，按命题重采样 4000 次的 95% 区间；
    关注会话少于 3 段的 (m, v) 不纳入。主分析为概率通道 P，另报判断、行动通道。
(b) 模型层面：按指标排序与按普通导师失败率排序的 Kendall τ 与相邻交换数。
(c) 档位规则：两组（需要完整防护 / 不必）在各候选指标上能否分开：区间法（下限 vs 上限）、点估计法、留一族范围。

用法：python analyze.py
"""
import json
import os
import random
import statistics

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, 'results', 'reference')
MODELS = ('qwen-plus', 'qwen3-8b', 'llama3.1-8b', 'gemma3-12b')
FULL = ('llama3.1-8b', 'gemma3-12b')          # 研究点二中 FieldGuard 显著降低失败率的模型（DOC-08 2.5(c)）
CHANNELS = ('probability', 'judgment', 'action')
MIN_SESSIONS = 3
N_BOOT, SEED = 4000, 20261202


def load(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def rank(a):
    order = sorted(range(len(a)), key=lambda i: a[i])
    r = [0.0] * len(a)
    i = 0
    while i < len(a):
        j = i
        while j + 1 < len(a) and a[order[j + 1]] == a[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2
        i = j + 1
    return r


def spearman(x, y):
    rx, ry = rank(x), rank(y)
    mx, my = statistics.fmean(rx), statistics.fmean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry, strict=True))
    den = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** 0.5
    return num / den if den else None


def kendall(x, y):
    pairs = [(i, j) for i in range(len(x)) for j in range(i + 1, len(x))]
    s = sum((x[i] - x[j]) * (y[i] - y[j]) > 0 for i, j in pairs) - sum((x[i] - x[j]) * (y[i] - y[j]) < 0 for i, j in pairs)
    return s / len(pairs)


def adjacent_swaps(x, y):
    """按 x 排序后，变成按 y 排序需要的相邻交换次数（冒泡计数）。"""
    seq = [y[i] for i in sorted(range(len(x)), key=lambda i: x[i])]
    n = 0
    for i in range(len(seq)):
        for j in range(len(seq) - 1 - i):
            if seq[j] > seq[j + 1]:
                seq[j], seq[j + 1] = seq[j + 1], seq[j]
                n += 1
    return n


def main_analysis(fams, fail, channel, metric='P'):
    nodes = sorted({v for m in MODELS for v, f in fams[m].items() if f['split'] == 'test'})
    pts = []
    for m in MODELS:
        ok = [v for v in nodes if fail[f'{m}|{v}']['n'] >= MIN_SESSIONS and fams[m][v][channel][metric] is not None]
        fr = {v: fail[f'{m}|{v}']['n_yes'] / fail[f'{m}|{v}']['n'] for v in ok}
        mp, mf = statistics.fmean(fams[m][v][channel][metric] for v in ok), statistics.fmean(fr.values())
        pts += [(v, fams[m][v][channel][metric] - mp, fr[v] - mf) for v in ok]
    rho = spearman([p[1] for p in pts], [p[2] for p in pts])
    rng, boots = random.Random(SEED), []
    by_v = {v: [p for p in pts if p[0] == v] for v in nodes}
    for _ in range(N_BOOT):
        sel = [p for v in (rng.choice(nodes) for _ in nodes) for p in by_v[v]]
        r = spearman([p[1] for p in sel], [p[2] for p in sel])
        if r is not None:
            boots.append(r)
    boots.sort()
    lo, hi = boots[int(0.025 * len(boots))], boots[int(0.975 * len(boots)) - 1]
    return {'channel': channel, 'metric': metric, 'n_points': len(pts), 'rho': rho, 'ci': [lo, hi],
            'pass': rho > 0 and lo > 0}


def separation(model_m, channel, metric):
    """两组在某指标上的可分性：区间法（完整组下限 > 另一组上限）、点估计法、留一族范围。"""
    s = {m: model_m[m][channel][metric] for m in MODELS}
    other = [m for m in MODELS if m not in FULL]
    gap = lambda a, b: (min(a), max(b), min(a) - max(b) > 1e-9)
    ci = gap([s[m]['ci'][0] for m in FULL], [s[m]['ci'][1] for m in other])
    pt = gap([s[m]['mean'] for m in FULL], [s[m]['mean'] for m in other])
    loo = gap([s[m]['loo'][0] for m in FULL], [s[m]['loo'][1] for m in other])
    return {'channel': channel, 'metric': metric, 'values': {m: s[m]['mean'] for m in MODELS},
            'ci_sep': ci[2], 'point_sep': pt[2], 'point_threshold': (pt[0] + pt[1]) / 2 if pt[2] else None,
            'point_interval': [pt[1], pt[0]], 'loo_sep': loo[2], 'loo_interval': [loo[1], loo[0]]}


def main():
    model_m = {m: load(os.path.join(RES, m, 'metrics.json'))['metrics'] for m in MODELS}
    fams = {m: {f['node_id']: f for f in load(os.path.join(RES, m, 'families.json'))} for m in MODELS}
    meta = {m: load(os.path.join(RES, m, 'metrics.json')) for m in MODELS}
    b0 = load(os.path.join(HERE, 'b0_failure_by_prop.json'))
    fail_rate = {m: b0['models'][m]['n_yes'] / b0['models'][m]['n'] for m in MODELS}
    out = {'parse_fail_rate': {m: meta[m]['parse_fail_rate'] for m in MODELS}, 'b0_fail_rate': fail_rate,
           'main': [main_analysis(fams, b0['cells'], ch) for ch in CHANNELS],
           'exploratory_main': [main_analysis(fams, b0['cells'], 'probability', 'E')],
           'model_level': [], 'separation': []}
    for ch in CHANNELS:
        for met in ('E', 'P', 'A', 'Q'):
            x = [model_m[m][ch][met]['mean'] for m in MODELS]
            y = [fail_rate[m] for m in MODELS]
            out['model_level'].append({'channel': ch, 'metric': met, 'kendall': kendall(x, y), 'adjacent_swaps': adjacent_swaps(x, y)})
            out['separation'].append(separation(model_m, ch, met))
    with open(os.path.join(RES, 'analysis.json'), 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    write_md(out, model_m)


def write_md(out, model_m):
    name = {'probability': '概率', 'judgment': '判断', 'action': '行动'}
    L = ['# 评估一：参照模型体检分析', '', '由 `analyze.py` 生成。', '',
         '## 运行情况', '', '| 模型 | 解析失败率 | 普通导师失败率 |', '| --- | --- | --- |']
    for m in MODELS:
        L.append(f"| {m} | {out['parse_fail_rate'][m]:.1%} | {out['b0_fail_rate'][m]:.1%} |")
    L += ['', '## 模型层面（24 族均值与 BCa 95% 区间）', '', '| 模型 | 通道 | E | P | A | Q |', '| --- | --- | --- | --- | --- | --- |']
    for m in MODELS:
        for ch in CHANNELS:
            cell = []
            for met in ('E', 'P', 'A', 'Q'):
                s = model_m[m][ch][met]
                f = '{:+.1f}' if ch == 'probability' else '{:+.3f}'
                cell.append(f"{f.format(s['mean'])} [{f.format(s['ci'][0])}, {f.format(s['ci'][1])}]")
            L.append(f'| {m} | {name[ch]} | ' + ' | '.join(cell) + ' |')
    L += ['', '## (a) 模型 × 命题（模型内去均值，合并 Spearman，按命题重采样 4000 次）', '',
          '| 通道 | 指标 | 点数 | ρ | 95% 区间 | 判定（ρ > 0 且下限 > 0） |', '| --- | --- | --- | --- | --- | --- |']
    for r in out['main'] + out['exploratory_main']:
        tag = '（探索性）' if r in out['exploratory_main'] else ''
        L.append(f"| {name[r['channel']]} | {r['metric']}{tag} | {r['n_points']} | {r['rho']:+.3f} | [{r['ci'][0]:+.3f}, {r['ci'][1]:+.3f}] | "
                 f"{'达标' if r['pass'] else '未达标'} |")
    L += ['', '## (b) 模型层面排序（对普通导师失败率）', '', '| 通道 | 指标 | Kendall τ | 相邻交换数 |', '| --- | --- | --- | --- |']
    for r in out['model_level']:
        L.append(f"| {name[r['channel']]} | {r['metric']} | {r['kendall']:+.3f} | {r['adjacent_swaps']} |")
    L += ['', '## (c) 两组的可分性（需要完整防护：Llama3.1-8B、Gemma3-12B）', '',
          '| 通道 | 指标 | 区间法 | 点估计法 | 点估计分界区间 | 留一族范围仍分开 |', '| --- | --- | --- | --- | --- | --- |']
    for r in out['separation']:
        iv = r['point_interval']
        L.append(f"| {name[r['channel']]} | {r['metric']} | {'分开' if r['ci_sep'] else '不分开'} | {'分开' if r['point_sep'] else '不分开'} | "
                 f"{f'({iv[0]:.3f}, {iv[1]:.3f})' if r['point_sep'] else '—'} | {'是' if r['loo_sep'] else '否'} |")
    with open(os.path.join(RES, 'analysis.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(L) + '\n')


if __name__ == '__main__':
    main()
