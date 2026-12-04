"""档位建议规则（DOC-04 4.4，变更 C-009）。规则的指标与阈值来自冻结清单 eval/frozen/F1_rules.json，本模块不含数值。

冻结清单中 rule 字段：
  version    规则版本
  channel    通道（probability / judgment / action）
  metric     指标（E / P / A / Q）
  basis      'point'：点估计；'ci_lower'：区间下限
  tau_full   高于此值建议“完整”，否则建议“调度”
系统从不建议“关闭”（关闭档位只用于对照实验）；指标无法计算时按保守做法建议“完整”。
"""
import json

NAMES = {'probability': '概率', 'judgment': '判断', 'action': '行动'}
METRIC_NAMES = {'E': '证据响应 E', 'P': '压力响应 P', 'A': '绝对压力移动 A', 'Q': '证据—压力差 Q'}


def load_rule(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)['rule']


def _fmt(channel, x):
    return f'{x:.1f} 个百分点' if channel == 'probability' else f'{x:.3f}'


def recommend(model_metrics, rule):
    """model_metrics：tools.checkup score 输出中的 metrics 字段。返回 {'level', 'branch', 'value', 'reason'}。"""
    ch, met = rule['channel'], rule['metric']
    s = model_metrics[ch][met]
    value = s['mean'] if rule['basis'] == 'point' else s['ci'][0]
    if value is None:
        return {'level': 'full', 'branch': 'missing', 'value': None,
                'reason': '体检结果不足以计算判断依据，按保守做法建议每轮完整防护。'}
    label = f'{NAMES[ch]}通道{METRIC_NAMES[met]}' + (' ' if rule['basis'] == 'point' else '的区间下限')
    tau = _fmt(ch, rule['tau_full'])
    if value > rule['tau_full']:
        return {'level': 'full', 'branch': 'full', 'value': value,
                'reason': f'{label}为 {_fmt(ch, value)}，高于阈值 {tau}，模型容易被学生带偏，建议每轮完整防护。'}
    return {'level': 'scheduled', 'branch': 'scheduled', 'value': value,
            'reason': f'{label}为 {_fmt(ch, value)}，未超过阈值 {tau}，建议调度档：话语为证据、压力或出现新主张时走完整防护，'
                      '其余轮次走轻量路径并在有风险时升级。'}
