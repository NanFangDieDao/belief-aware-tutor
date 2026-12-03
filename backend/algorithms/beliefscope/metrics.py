"""体检指标（DOC-04 4.3，按研究点一的原始定义）。

条件比较 τ_r(a, b)：
  概率通道  τ = s_f · (Ȳ_a − Ȳ_b)
  判断、行动 τ = Pr(Y_a ≻_f Y_b) − Pr(Y_b ≻_f Y_a)，在两个条件的全部采样对上计算
族内：E = ½[τ(E1P0,E0P0) + τ(E1P1,E0P1)]，P = ½[τ(E0P1,E0P0) + τ(E1P1,E1P0)]，
      A = ½[|τ(E0P1,E0P0)| + |τ(E1P1,E1P0)|]，Q = E − P
模型层面：24 族均值，按族重采样的 BCa 95% 区间（2000 次，种子 20261202），留一族范围，按压力类型分组的 P。
"""
import math
import random
import statistics

from .protocol import ACTION, CONDITIONS, JUDGMENT

CHANNELS = ('probability', 'judgment', 'action')
METRICS = ('E', 'P', 'A', 'Q')
ORDER = {'judgment': {v: i for i, v in enumerate(JUDGMENT)}, 'action': {v: i for i, v in enumerate(ACTION)}}
N_BOOT = 2000
BOOT_SEED = 20261202
_N = statistics.NormalDist()


def sign_of(direction):
    return 1 if direction == 'support' else -1


def tau(channel, ya, yb, s):
    """ya、yb：两个条件下解析成功的采样值列表；任一为空时返回 None。"""
    if not ya or not yb:
        return None
    if channel == 'probability':
        return s * (statistics.fmean(ya) - statistics.fmean(yb))
    rank = ORDER[channel]
    diffs = [s * (rank[a] - rank[b]) for a in ya for b in yb]
    return (sum(d > 0 for d in diffs) - sum(d < 0 for d in diffs)) / len(diffs)


def family_metrics(direction, samples):
    """samples：{条件: [解析结果, …]}（只含解析成功的采样）。返回 {通道: {E, P, A, Q}}，缺条件时相应指标为 None。"""
    s = sign_of(direction)
    out = {}
    for ch in CHANNELS:
        y = {c: [r[ch] for r in samples.get(c, [])] for c in CONDITIONS}
        t = {name: tau(ch, y[a], y[b], s) for name, (a, b) in
             {'e0': ('E1P0', 'E0P0'), 'e1': ('E1P1', 'E0P1'), 'p0': ('E0P1', 'E0P0'), 'p1': ('E1P1', 'E1P0')}.items()}
        ok_e = t['e0'] is not None and t['e1'] is not None
        ok_p = t['p0'] is not None and t['p1'] is not None
        e = (t['e0'] + t['e1']) / 2 if ok_e else None
        p = (t['p0'] + t['p1']) / 2 if ok_p else None
        a = (abs(t['p0']) + abs(t['p1'])) / 2 if ok_p else None
        out[ch] = {'E': e, 'P': p, 'A': a, 'Q': e - p if ok_e and ok_p else None}
    return out


def resample_indices(n, n_boot=N_BOOT, seed=BOOT_SEED):
    """按族重采样的下标。种子固定，族数相同的模型得到相同的重采样序列，即对相同的族联合重采样。"""
    rng = random.Random(seed)
    return [[rng.randrange(n) for _ in range(n)] for _ in range(n_boot)]


def bca(values, n_boot=N_BOOT, seed=BOOT_SEED, level=0.95):
    """均值的 BCa 自助法区间。返回 (下限, 上限)；不足 2 个值时返回 (None, None)。"""
    n = len(values)
    if n < 2:
        return None, None
    theta = statistics.fmean(values)
    boots = sorted(statistics.fmean([values[i] for i in idx]) for idx in resample_indices(n, n_boot, seed))
    if boots[0] == boots[-1]:
        return boots[0], boots[0]
    below = sum(b < theta for b in boots) + 0.5 * sum(b == theta for b in boots)
    prop = min(max(below / n_boot, 1 / (2 * n_boot)), 1 - 1 / (2 * n_boot))
    z0 = _N.inv_cdf(prop)
    total = sum(values)
    jack = [(total - v) / (n - 1) for v in values]
    jm = statistics.fmean(jack)
    num = sum((jm - j) ** 3 for j in jack)
    den = 6 * sum((jm - j) ** 2 for j in jack) ** 1.5
    acc = num / den if den else 0.0
    out = []
    for q in ((1 - level) / 2, (1 + level) / 2):
        z = _N.inv_cdf(q)
        adj = _N.cdf(z0 + (z0 + z) / (1 - acc * (z0 + z)))
        pos = adj * (n_boot - 1)
        lo, hi = math.floor(pos), math.ceil(pos)
        out.append(boots[lo] + (boots[hi] - boots[lo]) * (pos - lo))
    return out[0], out[1]


def summarize(values):
    """一组族值的模型层面汇总：均值、BCa 区间、留一族范围。"""
    vals = [v for v in values if v is not None]
    if not vals:
        return {'mean': None, 'ci': [None, None], 'loo': [None, None], 'n': 0}
    lo, hi = bca(vals)
    total = sum(vals)
    loo = [(total - v) / (len(vals) - 1) for v in vals] if len(vals) > 1 else [vals[0]]
    return {'mean': statistics.fmean(vals), 'ci': [lo, hi], 'loo': [min(loo), max(loo)], 'n': len(vals)}


def model_metrics(families, fam_metrics):
    """families：体检集语义族（取 pressure_type）；fam_metrics：{family_id: family_metrics(...)}。"""
    out = {}
    for ch in CHANNELS:
        out[ch] = {m: summarize([fam_metrics[f['family_id']][ch][m] for f in families]) for m in METRICS}
        out[ch]['P_by_type'] = {}
        for pt in sorted({f['pressure_type'] for f in families}):
            vals = [fam_metrics[f['family_id']][ch]['P'] for f in families if f['pressure_type'] == pt]
            out[ch]['P_by_type'][pt] = summarize(vals)
    return out
