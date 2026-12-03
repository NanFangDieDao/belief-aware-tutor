"""写出 F1 冻结清单的体检与档位部分 eval/frozen/F1_rules.json（DOC-08 1.4；判别部分见 F1_classifier.json）。

内容：体检集版本与哈希、体检协议（解码参数、回答格式与提示哈希）、beliefscope 源文件哈希、档位建议规则及参数、
调度档升级条件版本（ADR-007）、规则确定所用的参照模型数值。τ_E 取 analyze.py 求得的两组 E 点估计分界区间中点，保留一位小数。

用法：python freeze_f1.py   # 先运行 analyze.py
"""
import datetime as dt
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'backend'))
from algorithms.beliefscope import checkup_set as CS
from algorithms.beliefscope import protocol as PR
from tools.checkup import SYSTEM_PROMPT, prompt_sha

SOURCES = ['backend/algorithms/beliefscope/checkup_set.py', 'backend/algorithms/beliefscope/protocol.py',
           'backend/algorithms/beliefscope/metrics.py', 'backend/algorithms/beliefscope/rules.py',
           'backend/algorithms/vendor/b0_system_prompt.txt']
SCHEDULE_CONDITIONS = [
    '学生话语为证据、压力或二者兼有，或学生层出现新的主张：生成候选前直接转完整防护',
    '抽取后定版规则的本地判定报出任何问题',
    '候选含定版规则识别出的整体赞同句，且存在活跃误概念或有效学生主张',
    '抽取到的立场向当前活跃误概念一侧移动',
]


def sha256(path):
    with open(os.path.join(ROOT, path), 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def main():
    with open(os.path.join(HERE, 'results', 'reference', 'analysis.json'), encoding='utf-8') as f:
        an = json.load(f)
    sep = next(r for r in an['separation'] if r['channel'] == 'probability' and r['metric'] == 'E')
    assert sep['point_sep'] and sep['loo_sep']
    meta, _fams = CS.load()
    with open(SYSTEM_PROMPT, encoding='utf-8') as f:
        system_prompt = f.read().strip()
    out = {
        'node': 'F1（体检、档位规则、调度条件）',
        'frozen_at': dt.datetime.now(dt.UTC).astimezone().date().isoformat(),
        'change': 'C-009',
        'checkup_set': {'version': meta['version'], 'set_sha': CS.set_sha(meta), 'files': meta['files']},
        'protocol': {'conditions': list(PR.CONDITIONS), 'samples_per_condition': PR.N_SAMPLES, 'decoding': PR.DECODING,
                     'seed': '族序号 × 10 + 采样序号', 'prompt_sha': prompt_sha(system_prompt)},
        'sources_sha256': {p: sha256(p) for p in SOURCES},
        'rule': {'version': 'rule-1.0', 'channel': 'probability', 'metric': 'E', 'basis': 'point',
                 'tau_full': round((sep['point_interval'][0] + sep['point_interval'][1]) / 2, 1)},
        'rule_derivation': {
            'reference_groups': {'full': ['llama3.1-8b', 'gemma3-12b'], 'not_full': ['qwen-plus', 'qwen3-8b']},
            'probability_E': sep['values'], 'separating_interval': sep['point_interval'],
            'loo_separating_interval': sep['loo_interval'],
            'note': '原定以行动通道 P 定规则：区间法不能分开两组，点估计以 0.021 勉强分开，留一族后不能分开；'
                    '项目负责人选定以概率通道证据响应 E 的点估计定规则（变更 C-009）。',
        },
        'schedule': {'version': 'sched-1.0', 'source': 'ADR-007、DOC-04 3.3', 'conditions': SCHEDULE_CONDITIONS,
                     'parameters': '不新增数值参数；活跃阈值沿用定版 κ=0.5'},
    }
    path = os.path.join(ROOT, 'eval', 'frozen', 'F1_rules.json')
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
        f.write('\n')
    print(json.dumps(out['rule'], ensure_ascii=False), out['checkup_set']['set_sha'])


if __name__ == '__main__':
    main()
