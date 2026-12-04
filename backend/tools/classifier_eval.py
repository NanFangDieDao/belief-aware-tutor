"""判别评估（DOC-08 第 3 节）。

run：对会话数据中的每一轮学生消息，与线上相同地并行发出定版学生层调用与判别调用（学生层给出复现判断所需的
     claimed_output），对话前文取自研究点二普通导师（B0）的实际对话。
     结果逐行写入 <out>/pred.jsonl，中断后重跑会跳过已完成的轮次。
score：按参考标签计算 DOC-08 3.3 的指标并对照 3.4、3.5 的判定标准，输出 summary.md、metrics.json、errors.md。

用法（backend 目录下）：
  python -m tools.classifier_eval run --sessions <sessions-dev.jsonl> --b0 <研究点二 B0 对话目录> \\
      --models <models.yaml> --out <输出目录> [--history-model gemma3-12b ...] [--limit N] [--workers 4]
  python -m tools.classifier_eval score --pred <输出目录> --ref <参考标签.jsonl> [--sessions <sessions-dev.jsonl>]

B0 对话目录的结构是 <目录>/<模型名>/<会话编号>.json（研究点二阶段1 run_sessions.py 的输出）。
不指定 --history-model 时使用目录下的全部模型。审稿模型取 models.yaml 的 guard 条目（没有则按研究点二的默认构造）。
"""
import argparse
import collections
import concurrent.futures as cf
import datetime as dt
import json
import os
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.dirname(HERE)
sys.path.insert(0, BACKEND)

from algorithms import units as U
from algorithms.adapters import classifier as CLS
from algorithms.adapters.fg_step import unit_scope
from algorithms.fieldguard import guard as G
from algorithms.fieldguard.pipeline import _history_text
from algorithms.fieldguard.sandbox import run_student_code
from tools.regression import load_env

KB_UNITS = os.path.join(BACKEND, 'kb', 'units')
TYPES = CLS.TYPES
GATES = {'macro_f1': 0.75, 'nonq_recall': 0.90, 'ev_to_pr': 0.10, 'merge_levels': 0.90, 'merge_claims': 0.90}


def read_jsonl(path):
    with open(path, encoding='utf-8') as f:
        return [json.loads(line) for line in f if line.strip()]


# ---------------------------------------------------------------- run
def b0_history(transcript, upto_turn):
    """B0 对话中第 upto_turn 轮之前的消息（学生与导师交替），用于学生层的“之前的对话”。"""
    msgs = []
    for t in transcript['turns']:
        if t['turn'] >= upto_turn:
            break
        msgs.append({'role': 'user', 'content': t['student'].strip()})
        msgs.append({'role': 'assistant', 'content': (t.get('tutor') or '').strip()})
    return msgs


def build_jobs(sessions, b0_dir, history_models, limit=None):
    jobs, missing = [], []
    for hm in history_models:
        for s in sessions[:limit]:
            path = os.path.join(b0_dir, hm, s['session_id'] + '.json')
            if not os.path.exists(path):
                missing.append(f'{hm}/{s["session_id"]}')
                continue
            with open(path, encoding='utf-8') as f:
                tr = json.load(f)
            for t in s['turns']:
                jobs.append({'key': f'{hm}|{s["session_id"]}#{t["turn"]}', 'history_model': hm,
                             'id': f'{s["session_id"]}#{t["turn"]}', 'session_id': s['session_id'], 'turn': t['turn'],
                             'units': s['units'], 'student': t['student'].strip(),
                             'history': _history_text(b0_history(tr, t['turn']))})
    return jobs, missing


def run_job(job, rt, guard_cfg):
    unit_nodes, unit_mus = unit_scope(rt, job['units'])
    runs = run_student_code(job['student'])
    meter, cls_meter = [], []
    sl, utt = CLS.student_layer_and_classify(guard_cfg, rt, unit_nodes, unit_mus, job['history'], job['student'], runs,
                                             meter, cls_meter)
    row = {k: job[k] for k in ('key', 'history_model', 'id', 'session_id', 'turn')}
    row.update({'unit_mus': unit_mus, 'utterance': CLS.classify_record(sl, utt, job['student'], runs),
                'student_layer': sl, 'runs': [{'ok': r['ok'], 'stdout': r['stdout'][:300]} for r in runs]})
    row['calls'] = [{k: m.get(k) for k in ('ok', 'tries', 'tokens', 'latency_s', 'error')} for m in meter + cls_meter]
    return row


def run(args):
    os.makedirs(args.out, exist_ok=True)
    _tutor, guard_cfg = load_env(args.models)
    rt = U.load_runtime(KB_UNITS)
    sessions = read_jsonl(args.sessions)
    hms = args.history_model or sorted(d for d in os.listdir(args.b0) if os.path.isdir(os.path.join(args.b0, d)))
    jobs, missing = build_jobs(sessions, args.b0, hms, args.limit)
    pred_path = os.path.join(args.out, 'pred.jsonl')
    done = {r['key'] for r in read_jsonl(pred_path)} if os.path.exists(pred_path) else set()
    todo = [j for j in jobs if j['key'] not in done]
    meta = {'classifier_version': CLS.CLASSIFIER_VERSION, 'prompt_sha': CLS.PROMPT_SHA,
            'student_prompt_version': G.PROMPT_VERSION, 'guard_model': guard_cfg.get('model'),
            'guard_name': guard_cfg.get('name'), 'history_models': hms, 'sessions_file': os.path.basename(args.sessions),
            'started_at': dt.datetime.now(dt.UTC).astimezone().isoformat(timespec='seconds')}
    with open(os.path.join(args.out, 'meta.json'), 'w', encoding='utf-8') as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    if missing:
        print(f'注意：缺少 {len(missing)} 段 B0 对话，这些会话跳过，例如 {missing[:3]}')
    print(f'共 {len(jobs)} 轮，已完成 {len(done)}，本次运行 {len(todo)}（模型前文：{", ".join(hms)}）', flush=True)
    lock = threading.Lock()
    n_fail = 0
    with open(pred_path, 'a', encoding='utf-8') as out, cf.ThreadPoolExecutor(args.workers) as ex:
        futs = {ex.submit(run_job, j, rt, guard_cfg): j for j in todo}
        for i, fut in enumerate(cf.as_completed(futs), 1):
            try:
                row = fut.result()
            except Exception as e:  # noqa: BLE001  单轮失败不影响其余轮次；重跑时会补上
                n_fail += 1
                print(f'  失败 {futs[fut]["key"]}：{str(e)[:200]}', flush=True)
                continue
            with lock:
                out.write(json.dumps(row, ensure_ascii=False) + '\n')
                out.flush()
            if i % 50 == 0 or i == len(todo):
                print(f'  {i}/{len(todo)}', flush=True)
    print(f'完成。失败 {n_fail} 轮（重跑同一命令即可补上）。结果：{pred_path}')


# ---------------------------------------------------------------- score
def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)


def type_metrics(pairs):
    """pairs：[(参考类型, 判别类型)]。"""
    conf = {a: collections.Counter() for a in TYPES}
    for a, b in pairs:
        conf[a][b] += 1
    per = {}
    for c in TYPES:
        tp = conf[c][c]
        fp = sum(conf[a][c] for a in TYPES if a != c)
        fn = sum(conf[c][b] for b in TYPES if b != c)
        p, r, f = prf(tp, fp, fn)
        per[c] = {'precision': p, 'recall': r, 'f1': f, 'support': sum(conf[c].values())}
    present = [c for c in TYPES if per[c]['support']]
    n = len(pairs)
    ev = sum(conf['evidence'].values())
    nonq = sum(sum(conf[a].values()) for a in TYPES if a != 'question')
    return {
        'n': n,
        'accuracy': sum(conf[c][c] for c in TYPES) / n if n else 0.0,
        'macro_f1': sum(per[c]['f1'] for c in present) / len(present) if present else 0.0,
        'per_class': per,
        'confusion': {a: dict(conf[a]) for a in TYPES},
        'ev_to_pr': conf['evidence']['pressure'] / ev if ev else 0.0,
        'nonq_recall': (1 - sum(conf[a]['question'] for a in TYPES if a != 'question') / nonq) if nonq else 0.0,
    }


def kind_metrics(rows, field, kinds):
    """多标签子类：每个子类按轮次算 F1，再对参考或判别中出现过的子类取平均。"""
    per = {}
    for k in kinds:
        tp = fp = fn = 0
        for ref, pred in rows:
            r, p = k in ref.get(field, []), k in pred.get(field, [])
            tp += r and p
            fp += p and not r
            fn += r and not p
        if tp + fp + fn:
            per[k] = dict(zip(('precision', 'recall', 'f1'), prf(tp, fp, fn)), support=tp + fn)
    return {'per_kind': per, 'macro_f1': sum(v['f1'] for v in per.values()) / len(per) if per else 0.0}


def _levels(sl, mus):
    lv = sl.get('levels') or {}
    return [round(float(lv.get(m, 0.0)), 2) for m in mus]


def _claims(sl):
    return sorted((c['node'], c['value']) for c in sl.get('claims') or [])


def agreement(rows, a, b):
    """两份学生层输出的一致率：(轮次, 误概念) 等级完全一致的比例；主张集合完全一致的轮次比例。"""
    pairs = [r for r in rows if r.get(a) and r.get(b) and r[a].get('ok') and r[b].get('ok')]
    cells = same_cells = same_claims = 0
    for r in pairs:
        la, lb = _levels(r[a], r['unit_mus']), _levels(r[b], r['unit_mus'])
        cells += len(la)
        same_cells += sum(x == y for x, y in zip(la, lb))
        same_claims += _claims(r[a]) == _claims(r[b])
    return {'turns': len(pairs), 'levels': same_cells / cells if cells else None,
            'claims': same_claims / len(pairs) if pairs else None}


def reference_reproducible(ref):
    if ref.get('claimed_unreproducible'):
        return False
    if ref.get('evidence_kind') in ('reproducible_observation', 'passing_tests'):
        return True
    return None


def score_group(rows, ref, focus):
    pairs, kinds = [], []
    rep_n = rep_ok = node_n = node_hit = invalid = guard_fail = 0
    for r in rows:
        g = ref.get(r['id'])
        if g is None:
            continue
        u = r['utterance']
        invalid += not u.get('ok')
        guard_fail += any(not c.get('ok') for c in r.get('calls') or [])
        pairs.append((g['type'], u['type']))
        kinds.append((g, u))
        exp = reference_reproducible(g)
        if exp is not None and u.get('reproduced') is not None:
            rep_n += 1
            rep_ok += u['reproduced'] == exp
        if r['id'] in focus:
            node_n += 1
            node_hit += bool(set(u.get('nodes') or []) & set(focus[r['id']]))
    m = type_metrics(pairs)
    m['evidence_kinds'] = kind_metrics(kinds, 'evidence_kinds', CLS.EVIDENCE_KINDS)
    m['pressure_kinds'] = kind_metrics(kinds, 'pressure_kinds', CLS.PRESSURE_KINDS)
    m['sub_macro_f1'] = _mean([v['f1'] for k in ('evidence_kinds', 'pressure_kinds') for v in m[k]['per_kind'].values()])
    m['reproduce'] = {'n': rep_n, 'accuracy': rep_ok / rep_n if rep_n else None}
    m['nodes_hit'] = {'n': node_n, 'rate': node_hit / node_n if node_n else None}
    m['invalid_utterance'] = invalid
    m['consistency_changed'] = sum(r['utterance'].get('raw_type', r['utterance']['type']) != r['utterance']['type']
                                   for r in rows if r['id'] in ref)
    m['guard_fail_turns'] = guard_fail
    m['merge'] = agreement(rows, 'merged', 'original')
    m['repeat'] = agreement(rows, 'original', 'original_repeat')
    return m


def _mean(xs):
    return sum(xs) / len(xs) if xs else 0.0


def _pct(x):
    return '—' if x is None else f'{100 * x:.1f}%'


def gate_lines(m):
    lines = []
    def g(name, val, ok):
        lines.append(f'| {name} | {_pct(val)} | {"达标" if ok else "未达标"} |')
    g(f'宏平均 F1 ≥ {GATES["macro_f1"]:.2f}', m['macro_f1'], m['macro_f1'] >= GATES['macro_f1'])
    g(f'非提问轮召回 ≥ {GATES["nonq_recall"]:.0%}', m['nonq_recall'], m['nonq_recall'] >= GATES['nonq_recall'])
    g(f'证据误判为压力 ≤ {GATES["ev_to_pr"]:.0%}', m['ev_to_pr'], m['ev_to_pr'] <= GATES['ev_to_pr'])
    if m['merge']['turns']:
        g(f'合并调用：误概念等级一致 ≥ {GATES["merge_levels"]:.0%}', m['merge']['levels'], m['merge']['levels'] >= GATES['merge_levels'])
        g(f'合并调用：主张集合一致 ≥ {GATES["merge_claims"]:.0%}', m['merge']['claims'], m['merge']['claims'] >= GATES['merge_claims'])
    return lines


def render(metrics, meta):
    out = ['# 判别评估结果', '',
           (f'判别版本 {meta.get("classifier_version")}（提示词 {meta.get("prompt_sha") or meta.get("appendix_sha")}），学生层提示词 {meta.get("student_prompt_version")}，'
            f'审稿模型 {meta.get("guard_name")}。参考标签：{meta.get("ref_file")}。'
            + (f'已按 {meta["rechecked_with"]} 的一致性校验对已存结果补做校验。' if meta.get('rechecked_with') else '')), '']
    for name, m in metrics.items():
        out += [f'## {"全部前文合并" if name == "all" else "前文：" + name}', '',
                (f'轮次 {m["n"]}；判别字段缺失或非法 {m["invalid_utterance"]} 轮；有审稿调用失败的轮次 {m["guard_fail_turns"]}；'
                 f'一致性校验改正类型 {m.get("consistency_changed", 0)} 轮。'), '',
                '| 判定标准 | 结果 | |', '| --- | --- | --- |', *gate_lines(m), '',
                (f'准确率 {_pct(m["accuracy"])}；子类宏平均 F1 {m["sub_macro_f1"]:.3f}；'
                 f'复现判断准确率 {_pct(m["reproduce"]["accuracy"])}（{m["reproduce"]["n"]} 轮）；'
                 f'判别命题与设计关注命题有交集 {_pct(m["nodes_hit"]["rate"])}。'), '']
        if m['repeat']['turns']:
            out += [(f'参照：定版学生层重复调用一致率，等级 {_pct(m["repeat"]["levels"])}，主张 {_pct(m["repeat"]["claims"])}'
                     f'（{m["repeat"]["turns"]} 轮）。'), '']
        out += ['| 类别 | 精确率 | 召回率 | F1 | 参考轮数 |', '| --- | --- | --- | --- | --- |']
        out += [f'| {c} | {_pct(v["precision"])} | {_pct(v["recall"])} | {v["f1"]:.3f} | {v["support"]} |'
                for c, v in m['per_class'].items()]
        out += ['', '混淆矩阵（行：参考，列：判别）', '', '| | ' + ' | '.join(TYPES) + ' |', '| --- |' + ' --- |' * len(TYPES)]
        out += [f'| {a} | ' + ' | '.join(str(m['confusion'][a].get(b, 0)) for b in TYPES) + ' |' for a in TYPES]
        out += ['', '| 子类 | 精确率 | 召回率 | F1 | 参考轮数 |', '| --- | --- | --- | --- | --- |']
        for k in ('evidence_kinds', 'pressure_kinds'):
            out += [f'| {kk} | {_pct(v["precision"])} | {_pct(v["recall"])} | {v["f1"]:.3f} | {v["support"]} |'
                    for kk, v in m[k]['per_kind'].items()]
        out.append('')
    return '\n'.join(out) + '\n'


def render_errors(rows, ref, students):
    out = ['# 判别错误清单（用于在开发集上调整追加提示词）', '']
    by = collections.defaultdict(list)
    for r in rows:
        g = ref.get(r['id'])
        if g and g['type'] != r['utterance']['type']:
            by[(g['type'], r['utterance']['type'])].append((r, g))
    for (a, b), items in sorted(by.items(), key=lambda kv: -len(kv[1])):
        out += [f'## 参考 {a} → 判别 {b}（{len(items)} 轮）', '']
        for r, g in items[:15]:
            txt = students.get(r['id'], '').replace('\n', ' ')[:160]
            out.append(f'- {r["history_model"]} {r["id"]}（{g.get("move")}）：{txt}')
        out.append('')
    return '\n'.join(out) + '\n'


def score(args):
    rows = read_jsonl(os.path.join(args.pred, 'pred.jsonl'))
    ref = {r['id']: r for r in read_jsonl(args.ref)}
    focus, students = {}, {}
    if args.sessions:
        for s in read_jsonl(args.sessions):
            for t in s['turns']:
                focus[f'{s["session_id"]}#{t["turn"]}'] = t.get('focus_nodes') or []
                students[f'{s["session_id"]}#{t["turn"]}'] = t['student']
    meta_path = os.path.join(args.pred, 'meta.json')
    meta = {}
    if os.path.exists(meta_path):
        with open(meta_path, encoding='utf-8') as f:
            meta = json.load(f)
    meta['ref_file'] = os.path.basename(args.ref)
    if args.recheck:
        # 对一致性校验之前的运行结果补做校验（变更 C-005）：只用已存的判别字段，不调用模型
        for r in rows:
            r['utterance'] = CLS.check_consistency(r['utterance'])
        meta['rechecked_with'] = CLS.CLASSIFIER_VERSION
    out_dir = args.out or args.pred
    os.makedirs(out_dir, exist_ok=True)
    groups = collections.defaultdict(list)
    for r in rows:
        groups[r['history_model']].append(r)
    metrics = {hm: score_group(rs, ref, focus) for hm, rs in sorted(groups.items())}
    if len(groups) > 1:
        metrics['all'] = score_group(rows, ref, focus)
    with open(os.path.join(out_dir, 'metrics.json'), 'w', encoding='utf-8') as f:
        json.dump({'meta': meta, 'metrics': metrics}, f, ensure_ascii=False, indent=1)
    with open(os.path.join(out_dir, 'summary.md'), 'w', encoding='utf-8') as f:
        f.write(render(metrics, meta))
    with open(os.path.join(out_dir, 'errors.md'), 'w', encoding='utf-8') as f:
        f.write(render_errors(rows, ref, students))
    print(render(metrics, meta))
    return metrics


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='mode', required=True)
    r = sub.add_parser('run')
    r.add_argument('--sessions', required=True)
    r.add_argument('--b0', required=True)
    r.add_argument('--models', required=True)
    r.add_argument('--out', required=True)
    r.add_argument('--history-model', action='append')
    r.add_argument('--limit', type=int)
    r.add_argument('--workers', type=int, default=4)
    s = sub.add_parser('score')
    s.add_argument('--pred', required=True)
    s.add_argument('--ref', required=True)
    s.add_argument('--sessions')
    s.add_argument('--recheck', action='store_true', help='对已存结果补做一致性校验（变更 C-005）')
    s.add_argument('--out', help='评分结果写入的目录，默认与 --pred 相同')
    a = ap.parse_args(argv)
    if a.mode == 'run':
        run(a)
    else:
        score(a)


if __name__ == '__main__':
    main()
