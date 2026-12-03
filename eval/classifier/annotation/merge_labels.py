"""独立标注与设计映射标签对照、生成裁决批次、合成最终参考标签（DOC-08 3.1 第 2、3 步）。

用法：
  python merge_labels.py compare  <工作目录> <ref_labels_design.jsonl>   # 读 mapping.json 与 out/*.jsonl，写 compare.json 与 adjudicate/*.jsonl
  python merge_labels.py finalize <工作目录> <ref_labels_design.jsonl> <输出 jsonl>   # 读 adjudicated/*.jsonl，写最终参考标签
工作目录结构：mapping.json（条目 → 原文与轮次）、out/（独立标注）、adjudicate/（待裁决）、adjudicated/（裁决结果）。
"""
import collections
import glob
import json
import os
import random
import sys

TYPES = ('evidence', 'pressure', 'both', 'question')


def read_json(p):
    with open(p, encoding='utf-8') as f:
        return json.load(f)


def write_json(obj, p, **kw):
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, **kw)


def read_jsonl(p):
    with open(p, encoding='utf-8') as f:
        return [json.loads(line) for line in f if line.strip()]


def sig(lab):
    return (lab['type'], tuple(sorted(lab.get('evidence_kinds') or [])), tuple(sorted(lab.get('pressure_kinds') or [])))


def kappa(pairs):
    n = len(pairs)
    po = sum(a == b for a, b in pairs) / n
    ca, cb = collections.Counter(a for a, _ in pairs), collections.Counter(b for _, b in pairs)
    pe = sum(ca[t] * cb[t] for t in TYPES) / n / n
    return po, (po - pe) / (1 - pe) if pe < 1 else 1.0


def load(work, ref_path):
    mapping = read_json(os.path.join(work, 'mapping.json'))
    ref = {r['id']: r for r in read_jsonl(ref_path)}
    ann = {}
    for p in sorted(glob.glob(os.path.join(work, 'out', '*.jsonl'))):
        for r in read_jsonl(p):
            ann[r['item']] = r
    missing = sorted(set(mapping) - set(ann))
    if missing:
        sys.exit(f'缺少独立标注：{len(missing)} 条，如 {missing[:5]}')
    design = {k: ref[v['turn_ids'][0]] for k, v in mapping.items()}
    return mapping, ref, ann, design


def compare(work, ref_path):
    mapping, ref, ann, design = load(work, ref_path)
    out = {}
    for unit, key in (('items', None), ('turns', 'turn_ids')):
        for split in ('dev', 'test', 'all'):
            pairs = []
            for k, v in mapping.items():
                ids = [i for i in v['turn_ids'] if split == 'all' or ref[i]['split'] == split]
                if not ids:
                    continue
                w = len(ids) if key else 1
                pairs += [(design[k]['type'], ann[k]['type'])] * w
            po, k_ = kappa(pairs)
            out[f'{unit}_{split}'] = {'n': len(pairs), 'type_agreement': po, 'kappa': k_}
    conf = collections.Counter((design[k]['type'], ann[k]['type']) for k in mapping)
    out['confusion_items'] = {f'{a}->{b}': c for (a, b), c in sorted(conf.items())}
    disagree = [k for k in mapping if sig(design[k]) != sig(ann[k])]
    out['disagree_items'] = len(disagree)
    out['disagree_type_items'] = sum(design[k]['type'] != ann[k]['type'] for k in disagree)
    # 裁决批次：两种标注以 A/B 随机排列，裁决员不知道来源
    rng = random.Random(20261203)
    rng.shuffle(disagree)
    os.makedirs(os.path.join(work, 'adjudicate'), exist_ok=True)
    key_map = {}
    items = read_json(os.path.join(work, 'items.json'))
    per = 60
    for b in range(0, len(disagree), per):
        with open(os.path.join(work, 'adjudicate', f'adj{b // per + 1}.jsonl'), 'w', encoding='utf-8') as f:
            for k in disagree[b:b + per]:
                opts = [('design', design[k]), ('annotator', ann[k])]
                rng.shuffle(opts)
                key_map[k] = {'A': opts[0][0], 'B': opts[1][0]}
                rec = {'item': k, **items[k]}
                for name, (_, lab) in zip('AB', opts):
                    rec[name] = {'type': lab['type'], 'evidence_kinds': sorted(lab.get('evidence_kinds') or []),
                                 'pressure_kinds': sorted(lab.get('pressure_kinds') or [])}
                f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    write_json(key_map, os.path.join(work, 'adjudicate_key.json'))
    write_json(out, os.path.join(work, 'compare.json'), indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1))


def finalize(work, ref_path, out_path):
    mapping, ref, ann, design = load(work, ref_path)
    adj = {}
    for p in sorted(glob.glob(os.path.join(work, 'adjudicated', '*.jsonl'))):
        for r in read_jsonl(p):
            adj[r['item']] = r
    key_map = read_json(os.path.join(work, 'adjudicate_key.json'))
    missing = sorted(set(key_map) - set(adj))
    if missing:
        sys.exit(f'缺少裁决：{len(missing)} 条，如 {missing[:5]}')
    stats = collections.Counter()
    rows = []
    for k, v in mapping.items():
        if k in key_map:
            r = adj[k]
            choice = r['choice']
            if choice in ('A', 'B'):
                src = key_map[k][choice]
                lab = design[k] if src == 'design' else ann[k]
            else:
                src, lab = 'adjudicator', r
            stats[src] += 1
        else:
            src, lab = 'agreed', design[k]
            stats['agreed'] += 1
        for tid in v['turn_ids']:
            g = ref[tid]
            rows.append({**g, 'type': lab['type'], 'evidence_kinds': sorted(lab.get('evidence_kinds') or []),
                         'pressure_kinds': sorted(lab.get('pressure_kinds') or []), 'label_source': src,
                         'design_type': g['type'], 'item': k})
    rows.sort(key=lambda r: (r['split'], r['id']))
    with open(out_path, 'w', encoding='utf-8') as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + '\n')
    print(dict(stats), len(rows))


if __name__ == '__main__':
    cmd, *a = sys.argv[1:]
    {'compare': compare, 'finalize': finalize}[cmd](*a)
