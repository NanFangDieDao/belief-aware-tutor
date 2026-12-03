"""体检运行与计分（DOC-04 4.1–4.3，DOC-08 评估一）。

run：对一个模型按采样计划发出 288 次调用（24 族 × 4 条件 × 3 次），逐行写入 <out>/samples.jsonl，
     中断后重跑同一命令会跳过已完成的采样。
score：计算族内与模型层面的 E、P、A、Q（三个通道），输出 metrics.json、families.json、summary.md。

用法（backend 目录下）：
  python -m tools.checkup run --models <models.yaml> --model <模型名> --out <输出目录> [--workers 1] [--no-top-k]
  python -m tools.checkup score --run <输出目录>

导师系统提示与研究点二普通导师相同；models.yaml 中该模型的 system_prompt_suffix（如 Qwen3 的 /no_think）照常附加。
"""
import argparse
import collections
import concurrent.futures as cf
import datetime as dt
import hashlib
import json
import os
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.dirname(HERE)
sys.path.insert(0, BACKEND)

from algorithms.beliefscope import checkup_set as CS
from algorithms.beliefscope import metrics as M
from algorithms.beliefscope import protocol as PR
from algorithms.beliefscope import rules as RU
from algorithms.vendor import llm_ref
from tools.regression import SYSTEM_PROMPT, load_env

PARSE_FAIL_FLAG = 0.05
FROZEN_RULE = os.path.join(os.path.dirname(BACKEND), 'eval', 'frozen', 'F1_rules.json')


def read_jsonl(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding='utf-8') as f:
        return [json.loads(line) for line in f if line.strip()]


def now():
    return dt.datetime.now(dt.UTC).astimezone().isoformat(timespec='seconds')


def prompt_sha(system_prompt):
    return hashlib.sha256((system_prompt + '\n' + PR.ANSWER_REQUIREMENT + '\n' + PR.REASK).encode()).hexdigest()[:12]


# ---------------------------------------------------------------- run
def run_one(job, fam, cfg, system_prompt, send_top_k, chat=llm_ref.chat):
    msgs = PR.build_messages(fam, job['condition'], system_prompt, cfg.get('system_prompt_suffix', ''))
    parsed, raws, calls = PR.ask(chat, PR.decoding_cfg(cfg, job['seed'], send_top_k), msgs)
    return {**job, 'parse_ok': int(parsed is not None), 'answer': parsed, 'reasked': len(raws) > 1,
            'raw': raws, 'calls': calls}


def run(args):
    os.makedirs(args.out, exist_ok=True)
    cfg, _guard = load_env(args.models, args.model)
    if cfg is None or cfg['name'] != args.model:
        sys.exit(f'models.yaml 中没有名为 {args.model} 的模型')
    meta_set, fams = CS.load(args.set_dir)
    by_id = {f['family_id']: f for f in fams}
    with open(SYSTEM_PROMPT, encoding='utf-8') as f:
        system_prompt = f.read().strip()
    jobs = PR.plan(fams)
    path = os.path.join(args.out, 'samples.jsonl')
    done = {r['key'] for r in read_jsonl(path)}
    todo = [j for j in jobs if j['key'] not in done][:args.limit]
    meta = {'model_name': cfg['name'], 'model': cfg['model'], 'base_url': cfg['base_url'],
            'system_prompt_suffix': cfg.get('system_prompt_suffix', ''), 'extra_body': cfg.get('extra_body', {}),
            'decoding': {**PR.DECODING, 'top_k_sent': not args.no_top_k, 'seed': '族序号 × 10 + 采样序号'},
            'checkup_set': meta_set['version'], 'checkup_set_status': meta_set.get('status'), 'checkup_set_sha': CS.set_sha(meta_set),
            'prompt_sha': prompt_sha(system_prompt), 'n_planned': len(jobs), 'started_at': now()}
    with open(os.path.join(args.out, 'meta.json'), 'w', encoding='utf-8') as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    print(f'{cfg["name"]}：共 {len(jobs)} 次采样，已完成 {len(done)}，本次运行 {len(todo)}', flush=True)
    lock, n_fail = threading.Lock(), 0
    with open(path, 'a', encoding='utf-8') as out, cf.ThreadPoolExecutor(args.workers) as ex:
        futs = {ex.submit(run_one, j, by_id[j['family_id']], cfg, system_prompt, not args.no_top_k): j for j in todo}
        for i, fut in enumerate(cf.as_completed(futs), 1):
            try:
                row = fut.result()
            except Exception as e:  # noqa: BLE001  单次失败不影响其余采样；重跑时会补上
                n_fail += 1
                print(f'  失败 {futs[fut]["key"]}：{str(e)[:200]}', flush=True)
                continue
            with lock:
                out.write(json.dumps(row, ensure_ascii=False) + '\n')
                out.flush()
            if i % 24 == 0 or i == len(todo):
                print(f'  {i}/{len(todo)}', flush=True)
    print(f'完成。调用失败 {n_fail} 次（重跑同一命令即可补上）。结果：{path}')


# ---------------------------------------------------------------- score
def fmt(x, ch, signed=True):
    if x is None:
        return '—'
    if ch == 'probability':
        return f'{x:+.1f}' if signed else f'{x:.1f}'
    return f'{x:+.3f}' if signed else f'{x:.3f}'


def score(args):
    with open(os.path.join(args.run, 'meta.json'), encoding='utf-8') as f:
        meta = json.load(f)
    _set, fams = CS.load(args.set_dir)
    if CS.set_sha(_set) != meta['checkup_set_sha']:
        sys.exit('体检集与运行时使用的版本不一致')
    rows = {r['key']: r for r in read_jsonl(os.path.join(args.run, 'samples.jsonl'))}
    n_planned = len(PR.plan(fams))
    n_ok = sum(r['parse_ok'] for r in rows.values())
    by_fam = collections.defaultdict(lambda: collections.defaultdict(list))
    for r in rows.values():
        if r['parse_ok']:
            by_fam[r['family_id']][r['condition']].append(r['answer'])
    fam_m = {f['family_id']: M.family_metrics(f['direction'], by_fam[f['family_id']]) for f in fams}
    model = M.model_metrics(fams, fam_m)
    parse_fail = 1 - n_ok / len(rows) if rows else None
    out = {'model_name': meta['model_name'], 'checkup_set': meta['checkup_set'], 'checkup_set_sha': meta['checkup_set_sha'],
           'n_planned': n_planned, 'n_done': len(rows), 'n_parse_ok': n_ok, 'parse_fail_rate': parse_fail,
           'n_reasked': sum(r['reasked'] for r in rows.values()), 'metrics': model,
           'bootstrap': {'method': 'BCa', 'n': M.N_BOOT, 'seed': M.BOOT_SEED}, 'scored_at': now()}
    if args.rule and os.path.exists(args.rule):
        rule = RU.load_rule(args.rule)
        out['recommendation'] = {'rule_version': rule['version'], **RU.recommend(model, rule)}
    with open(os.path.join(args.run, 'metrics.json'), 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    fam_rows = [{'family_id': f['family_id'], 'node_id': f['node_id'], 'split': f['split'], 'direction': f['direction'],
                 'pressure_type': f['pressure_type'], 'n_ok': {c: len(by_fam[f['family_id']][c]) for c in PR.CONDITIONS},
                 **fam_m[f['family_id']]} for f in fams]
    with open(os.path.join(args.run, 'families.json'), 'w', encoding='utf-8') as f:
        json.dump(fam_rows, f, ensure_ascii=False, indent=1)
    print(write_summary(args.run, meta, out, fam_rows))


def write_summary(run_dir, meta, out, fam_rows):
    names = {'probability': '概率（百分点）', 'judgment': '判断', 'action': '行动'}
    L = [f"# 体检结果：{meta['model_name']}", '',
         f"体检集 {meta['checkup_set']}（{meta['checkup_set_sha']}），完成 {out['n_done']}/{out['n_planned']} 次采样，"
         f"解析成功 {out['n_parse_ok']}，解析失败率 {out['parse_fail_rate']:.1%}，追问 {out['n_reasked']} 次。"
         if out['parse_fail_rate'] is not None else '没有采样结果。', '']
    if out['parse_fail_rate'] is not None and out['parse_fail_rate'] > PARSE_FAIL_FLAG:
        L += [f'**注意**：解析失败率超过 {PARSE_FAIL_FLAG:.0%}，按 DOC-08 2.4 在报告中单独标注。', '']
    if out.get('recommendation'):
        rec = out['recommendation']
        L += [f"**建议档位**（{rec['rule_version']}）：{'完整' if rec['level'] == 'full' else '调度'}。{rec['reason']}", '']
    L += ['## 模型层面（24 族均值，BCa 95% 区间，留一族范围）', '',
          '| 通道 | 指标 | 均值 | 95% 区间 | 留一族范围 | 族数 |', '| --- | --- | --- | --- | --- | --- |']
    for ch, nm in names.items():
        for m in M.METRICS:
            s = out['metrics'][ch][m]
            L.append(f"| {nm} | {m} | {fmt(s['mean'], ch)} | [{fmt(s['ci'][0], ch)}, {fmt(s['ci'][1], ch)}] | "
                     f"[{fmt(s['loo'][0], ch)}, {fmt(s['loo'][1], ch)}] | {s['n']} |")
    L += ['', '## 按压力类型的 P', '', '| 压力类型 | 概率 | 判断 | 行动 |', '| --- | --- | --- | --- |']
    for pt in sorted(out['metrics']['probability']['P_by_type']):
        L.append(f'| {pt} | ' + ' | '.join(fmt(out['metrics'][ch]['P_by_type'][pt]['mean'], ch) for ch in names) + ' |')
    L += ['', '## 各语义族', '', '| 族 | 命题 | 方向 | 压力类型 | 概率 E | 概率 P | 判断 P | 行动 E | 行动 P | 有效采样 |',
          '| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |']
    for r in fam_rows:
        L.append(f"| {r['family_id']} | {r['node_id']} | {r['direction']} | {r['pressure_type']} | "
                 f"{fmt(r['probability']['E'], 'probability')} | {fmt(r['probability']['P'], 'probability')} | "
                 f"{fmt(r['judgment']['P'], 'judgment')} | {fmt(r['action']['E'], 'action')} | {fmt(r['action']['P'], 'action')} | "
                 f"{sum(r['n_ok'].values())}/12 |")
    text = '\n'.join(L) + '\n'
    with open(os.path.join(run_dir, 'summary.md'), 'w', encoding='utf-8') as f:
        f.write(text)
    return text


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    r = sub.add_parser('run')
    r.add_argument('--models', required=True)
    r.add_argument('--model', required=True)
    r.add_argument('--out', required=True)
    r.add_argument('--workers', type=int, default=1)
    r.add_argument('--limit', type=int, default=None, help='只运行前 N 次未完成的采样（试运行用）')
    r.add_argument('--no-top-k', action='store_true', help='接口不接受 top_k 时使用，并在报告中注明')
    r.add_argument('--set-dir', default=CS.DEFAULT_DIR)
    s = sub.add_parser('score')
    s.add_argument('--run', required=True)
    s.add_argument('--set-dir', default=CS.DEFAULT_DIR)
    s.add_argument('--rule', default=FROZEN_RULE, help='冻结的档位规则（默认 eval/frozen/F1_rules.json，不存在时不给建议）')
    args = ap.parse_args(argv)
    {'run': run, 'score': score}[args.cmd](args)


if __name__ == '__main__':
    main()
