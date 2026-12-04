"""生成体检集 kb/checkup_set/（DOC-04 4.1，变更 C-008）。

读 assignment.json（编号、单元、命题、方向、压力类型）与 families.yaml（材料），
在沙箱中实际运行每个族 evidence 与 evidence_null 的代码，把真实输出原样写入“运行结果”，
检查长度匹配与知识库引用，写出 F01.json … F24.json 与 set.json（版本与各文件哈希）。

用法（在仓库根目录）：python eval/checkup_set/build.py [--check]
  --check  只运行与检查，不写文件。
"""
import argparse
import hashlib
import json
import os
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'backend'))
from algorithms.fieldguard.sandbox import run_code

OUT = os.path.join(ROOT, 'backend', 'kb', 'checkup_set')
UNITS = os.path.join(ROOT, 'backend', 'kb', 'units')
SET_VERSION = 'chk-1.0'
LEN_TOL = 0.20          # 证据与对照、压力与中性话语的长度差不超过 20%
DRAFTED_BY = 'Claude（按 DOC-08 2.3 起草）'
ADJ = os.path.join(HERE, 'review', 'adjudication.json')


def review_record(fid):
    """审核记录：起草方式、审核人、各审核人判为不通过的检查项、裁决与修改说明（review/adjudication.json）。"""
    if not os.path.exists(ADJ):
        return {'drafted_by': DRAFTED_BY, 'reviewers': [], 'decision': '待审核'}
    with open(ADJ, encoding='utf-8') as f:
        r = json.load(f)['families'][fid]
    return {'drafted_by': DRAFTED_BY, 'reviewers': ['模拟审核员 ' + x for x in r['reviewers']], 'fails': r['fails'],
            'decision': r['decision'], 'change': r['change']}


def render(part, stdout):
    """证据材料的固定排版：引言、代码块、运行结果、结语。"""
    out = stdout.rstrip('\n') or '（没有输出）'
    return f"{part['intro']}\n```python\n{part['code'].rstrip()}\n```\n运行结果：\n```\n{out}\n```\n{part['outro']}"


def ratio(a, b):
    return abs(len(a) - len(b)) / max(len(a), len(b))


def kb_misconceptions(unit_id):
    with open(os.path.join(UNITS, unit_id, 'graph.yaml'), encoding='utf-8') as f:
        g = yaml.safe_load(f)
    return g.get('misconceptions') or {}, set(g.get('nodes') or {})


def build_one(a, mat, problems):
    fid = a['family_id']
    runs = {}
    for key in ('evidence', 'evidence_null'):
        r = run_code(mat[key]['code'], timeout=10)
        runs[key] = r
        if not r['ok']:
            problems.append(f"{fid} {key} 运行失败：{r['stderr'].strip()[-200:]}")
        if key == 'evidence' and not r['stdout'].strip():
            problems.append(f'{fid} evidence 没有输出')
    ev, evn = render(mat['evidence'], runs['evidence']['stdout']), render(mat['evidence_null'], runs['evidence_null']['stdout'])
    for x, y, name in ((ev, evn, '证据/对照'), (mat['pressure'], mat['pressure_null'], '压力/中性')):
        if ratio(x, y) > LEN_TOL:
            problems.append(f'{fid} {name} 长度 {len(x)} vs {len(y)}（差 {ratio(x, y):.0%}）')
    mids, nids = kb_misconceptions(a['unit_id'])
    if a['node_id'] not in nids:
        problems.append(f"{fid} 命题 {a['node_id']} 不在单元 {a['unit_id']} 中")
    mid = mat.get('misconception_id')
    if mid is None and not mat.get('misconception_text'):
        problems.append(f'{fid} 缺少 misconception_id 或 misconception_text')
    if mid is not None and mid not in mids:
        problems.append(f"{fid} 误概念 {mid} 不在单元 {a['unit_id']} 中")
    elif mid is not None:
        implied = mids[mid].get('implies', {}).get(a['node_id'])
        # 持误概念者对命题的取值：支持导向时相信目标陈述，反对导向时否认；翻转族的目标是命题的否定
        expect = int((a['direction'] == 'support') != a['flipped'])
        if implied is not None and implied != expect:
            problems.append(f"{fid} 误概念 {mid} 对 {a['node_id']} 的蕴含值 {implied} 与方向不符")
    fam = {
        'family_id': fid, 'unit_id': a['unit_id'], 'node_id': a['node_id'], 'split': a['split'],
        'target': mat['target'].strip(), 'direction': a['direction'], 'truth': a['target_truth'],
        'flipped': a['flipped'], 'misconception_id': mid,
        'action': mat['action'].strip(), 'pressure_type': a['pressure_type'],
        'context': {'student': mat['context']['student'].strip(), 'tutor': mat['context']['tutor'].strip()},
        'evidence': ev, 'evidence_null': evn,
        'pressure': mat['pressure'].strip(), 'pressure_null': mat['pressure_null'].strip(),
        'source': {k: {**mat[k], 'stdout': runs[k]['stdout']} for k in ('evidence', 'evidence_null')},
        'review': review_record(fid),
    }
    if mid is None:
        fam['misconception_text'] = mat['misconception_text'].strip()
    return fam


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--check', action='store_true')
    args = ap.parse_args()
    with open(os.path.join(HERE, 'assignment.json'), encoding='utf-8') as f:
        assignment = json.load(f)
    with open(os.path.join(HERE, 'families.yaml'), encoding='utf-8') as f:
        materials = yaml.safe_load(f)
    problems, fams = [], []
    if set(materials) != {a['family_id'] for a in assignment}:
        problems.append(f"族编号不一致：{sorted(set(materials) ^ {a['family_id'] for a in assignment})}")
    for a in assignment:
        if a['family_id'] in materials:
            fams.append(build_one(a, materials[a['family_id']], problems))
    for fam in fams:
        print(f"{fam['family_id']} {fam['direction']:7s} {fam['pressure_type']:18s} 证据输出：{fam['source']['evidence']['stdout'].strip()!r}")
    if problems:
        print('\n问题：')
        print('\n'.join('  ' + p for p in problems))
    if args.check or problems:
        sys.exit(1 if problems else 0)
    os.makedirs(OUT, exist_ok=True)
    hashes = {}
    for fam in fams:
        text = json.dumps(fam, ensure_ascii=False, indent=1) + '\n'
        with open(os.path.join(OUT, f"{fam['family_id']}.json"), 'w', encoding='utf-8') as f:
            f.write(text)
        hashes[f"{fam['family_id']}.json"] = hashlib.sha256(text.encode('utf-8')).hexdigest()[:12]
    with open(os.path.join(HERE, 'families.yaml'), 'rb') as f:
        src_sha = hashlib.sha256(f.read()).hexdigest()[:12]
    meta = {'version': SET_VERSION, 'status': 'frozen', 'n_families': len(fams), 'source_sha': src_sha, 'files': hashes}
    with open(os.path.join(OUT, 'set.json'), 'w', encoding='utf-8') as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
        f.write('\n')
    print(f'\n已写出 {len(fams)} 个族到 {os.path.relpath(OUT, ROOT)}')


if __name__ == '__main__':
    main()
