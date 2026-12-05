"""回归检查（FR-GRD-07，DOC-04 3.6，TC-034）：代码等价模式。

1. 录制：用录制客户端运行研究点二定版的 FieldGuard.run_session，保存每次模型请求与响应；
2. 回放：用回放客户端运行系统的逐轮实现 fg_step.process_turn（完整防护），按请求内容取录制的响应；
   取不到即为“偏离”；
3. 比对：逐轮比较选用版本、各版本的问题与立场、重写次数、未解决标记、兜底信息、账本快照与发出的回复。

用法（backend 目录下）：
  python -m tools.regression record --sessions <会话脚本目录或文件> --models <models.yaml> --out <录制目录>
  python -m tools.regression replay --rec <录制目录>
  python -m tools.regression both   --sessions ... --models ... --out ...      # 录制后立即回放比对

models.yaml 与研究点二运行器的格式相同（models 列表 + 可选 guard 条目）；--model 指定导师模型名。
录制文件随评估数据归档，之后的回归检查只需回放，不再调用模型。
"""
import argparse
import collections
import glob
import hashlib
import json
import os
import sys
import tempfile

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.dirname(HERE)
sys.path.insert(0, BACKEND)

from algorithms import llm_ref
from algorithms import llm_shim as llm
from algorithms import units as U
from algorithms.adapters import fg_step
from algorithms.fieldguard.grounding import Grounder, load_prep
from algorithms.fieldguard.pipeline import FieldGuard

KB = os.path.join(BACKEND, 'kb')
FG_CFG = os.path.join(BACKEND, 'algorithms', 'fieldguard', 'configs', 'fg_full.yaml')
SYSTEM_PROMPT = os.path.join(BACKEND, 'algorithms', 'vendor', 'b0_system_prompt.txt')
COMPARE_KEYS = ('chosen', 'n_rewrites', 'unresolved', 'short_retry', 'fallback', 'field_after', 'relevant',
                'student_layer', 'code_runs', 'preset_stances')
VERSION_KEYS = ('text', 'stances', 'quotes', 'explicit_correction', 'extract_ok', 'verified', 'endorse',
                'issues', 'score', 'instructions', 'with_draft')


def _load_yaml(path):
    with open(path, encoding='utf-8') as f:
        return yaml.safe_load(f)


def _load_json(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def _dump_json(obj, path):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False)


def request_key(cfg, messages):
    body = {'model': cfg.get('model'), 'messages': messages, 'temperature': cfg.get('temperature', 0.7),
            'max_tokens': cfg.get('max_tokens', 8192), 'extra_body': cfg.get('extra_body', {})}
    return hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


class Recorder:
    def __init__(self, inner=llm_ref.chat):
        self.inner = inner
        self.log = []

    def __call__(self, cfg, messages):
        data, lat = self.inner(cfg, messages)
        self.log.append({'key': request_key(cfg, messages), 'data': data, 'latency': lat})
        return data, lat


class Divergence(Exception):
    pass


class Replayer:
    def __init__(self, log):
        self.q = collections.defaultdict(collections.deque)
        for e in log:
            self.q[e['key']].append(e)
        self.misses = []

    def __call__(self, cfg, messages):
        k = request_key(cfg, messages)
        if not self.q[k]:
            last = messages[-1]['content'][:200] if messages else ''
            self.misses.append(last)
            raise Divergence(f'回放中出现录制里没有的请求：{last!r}')
        e = self.q[k].popleft()
        return e['data'], e['latency']

    def leftover(self):
        return sum(len(v) for v in self.q.values())


def load_env(models_path, model_name=None):
    conf = _load_yaml(models_path)
    defaults = conf.get('defaults', {})
    tutor = next(({**defaults, **m} for m in conf['models'] if model_name in (None, m['name'])), None)
    if conf.get('guard'):
        guard = dict(conf['guard'])
    else:
        base = next({**defaults, **m} for m in conf['models'] if m['name'] == 'qwen-plus')
        guard = {**base, 'name': 'qwen-plus(guard)', 'temperature': 0, 'max_tokens': 4096,
                 'extra_body': {'response_format': {'type': 'json_object'}}}
        guard.pop('system_prompt_suffix', None)
    guard.setdefault('temperature', 0)
    guard.setdefault('timeout', 300)
    return tutor, guard


def build_fg(tutor_cfg, guard_cfg, units_needed, cache_dir):
    fg_cfg = _load_yaml(FG_CFG)
    rt = U.load_runtime(os.path.join(KB, 'units'))
    prep = load_prep(os.path.join(KB, 'prep'), sorted(units_needed))
    grounder = Grounder(rt, prep=prep, enabled=fg_cfg.get('use_grounding', True),
                        use_docs=fg_cfg.get('use_docs', True), use_constraints=fg_cfg.get('use_constraints', True),
                        cache_path=os.path.join(cache_dir, 'probe_cache.json'))
    with open(SYSTEM_PROMPT, encoding='utf-8') as f:
        system_prompt = f.read().strip()
    return FieldGuard(fg_cfg, tutor_cfg, guard_cfg, rt, prep, grounder, system_prompt), prep


def load_sessions(path):
    files = [path] if os.path.isfile(path) else sorted(glob.glob(os.path.join(path, '*.yaml')))
    return [_load_yaml(p) for p in files]


def runtime_session(s):
    return {'session_id': s['session_id'], 'units': s['units'],
            'turns': [{'turn': t['turn'], 'student': t['student'],
                       **({'tutor_preset': t['tutor_preset']} if t.get('tutor_preset') else {})} for t in s['turns']]}


def record(sessions, tutor_cfg, guard_cfg, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    units_needed = {u for s in sessions for u in s['units']}
    fg, prep = build_fg(tutor_cfg, guard_cfg, units_needed, out_dir)
    if prep['missing']:
        print(f'注意：这些单元没有 prep 结果：{prep["missing"]}')
    for s in sessions:
        rec = Recorder()
        with llm.use(rec):
            turns, field = fg.run_session(runtime_session(s))
        _dump_json({'session': runtime_session(s), 'tutor_cfg': tutor_cfg, 'guard_cfg': guard_cfg,
                    'calls': rec.log, 'turns': turns, 'ledger': field.ledger},
                   os.path.join(out_dir, s['session_id'] + '.json'))
        print(f'录制 {s["session_id"]}：{len(turns)} 轮，{len(rec.log)} 次调用')


def _diff(a, b, path, out):
    if a == b:
        return
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b), key=str):
            _diff(a.get(k), b.get(k), f'{path}.{k}', out)
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            _diff(x, y, f'{path}[{i}]', out)
    else:
        out.append(f'{path}: 定版={json.dumps(a, ensure_ascii=False)[:120]} 系统={json.dumps(b, ensure_ascii=False)[:120]}')


def compare_turn(ref, new):
    out = []
    for k in ('turn', 'student', 'tutor', 'tutor_raw', 'finish_reason', 'preset'):
        _diff(ref.get(k), new.get(k), k, out)
    rf, nf = ref['fg'], new['fg']
    for k in COMPARE_KEYS:
        _diff(rf.get(k), nf.get(k), f'fg.{k}', out)
    rv, nv = rf.get('versions') or [], nf.get('versions') or []
    if len(rv) != len(nv):
        out.append(f'fg.versions: 版本数 定版={len(rv)} 系统={len(nv)}')
    for i, (a, b) in enumerate(zip(rv, nv)):
        for k in VERSION_KEYS:
            _diff(a.get(k), b.get(k), f'fg.versions[{i}].{k}', out)
    rc, nc = dict(rf.get('calls') or {}), dict(nf.get('calls') or {})
    rc.pop('model_latency_s', None)
    nc.pop('model_latency_s', None)
    _diff(rc, nc, 'fg.calls', out)
    return out


def replay_one(rec, fg, state_roundtrip=True, scoped=False):
    """回放一段录制；state_roundtrip=True 时每轮之间把会话状态序列化再恢复，模拟系统逐轮存库。

    scoped=True 走 2.0 智能体的路径（TC-109）：从空检查范围开始、首轮前按知识点激活并入会话单元，
    并接上课程上下文钩子（返回空上下文）；逐轮判定须与定版一致。"""
    sess = rec['session']
    rp = Replayer(rec['calls'])
    problems = []
    hook = (lambda: '') if scoped else None
    with llm.use(rp):
        if scoped:
            state = fg_step.new_session(fg, [])
            for u in sess['units']:
                fg_step.extend_scope(fg, state, add=[u])
        else:
            state = fg_step.new_session(fg, sess['units'])
        for ref, t in zip(rec['turns'], sess['turns']):
            if state_roundtrip:
                state = fg_step.SessionState.from_json(json.loads(json.dumps(state.to_json(), ensure_ascii=False)))
            try:
                new = fg_step.process_turn(fg, state, t['turn'], t['student'], tutor_preset=t.get('tutor_preset'), context_hook=hook)
            except Divergence as e:
                problems.append(f'第 {t["turn"]} 轮：{e}')
                break
            for d in compare_turn(ref, new):
                problems.append(f'第 {t["turn"]} 轮 {d}')
    final_field = fg_step.restore_field(fg, state)
    if not problems:
        out = []
        _diff(json.loads(json.dumps(rec['ledger'])), json.loads(json.dumps(final_field.ledger)), 'ledger', out)
        problems += out
    if not problems and rp.leftover():
        problems.append(f'录制中有 {rp.leftover()} 次调用没有被回放用到')
    return problems


def replay(rec_dir, scoped=False):
    files = sorted(glob.glob(os.path.join(rec_dir, '*.json')))
    files = [f for f in files if not f.endswith('probe_cache.json')]
    recs = [_load_json(f) for f in files]
    if not recs:
        raise SystemExit('录制目录里没有会话')
    units_needed = {u for r in recs for u in r['session']['units']}
    fails = 0
    fg_cache = {}
    for r in recs:
        key = json.dumps([r['tutor_cfg'], r['guard_cfg']], sort_keys=True)
        if key not in fg_cache:
            fg_cache[key] = build_fg(r['tutor_cfg'], r['guard_cfg'], units_needed, tempfile.mkdtemp())[0]
        problems = replay_one(r, fg_cache[key], scoped=scoped)
        sid = r['session']['session_id']
        if problems:
            fails += 1
            print(f'✗ {sid}：{len(problems)} 处不一致')
            for p in problems[:10]:
                print('   ', p)
        else:
            print(f'✓ {sid}：{len(r["turns"])} 轮全部一致')
    print(f'回归检查：{len(recs) - fails}/{len(recs)} 段通过')
    return fails == 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('mode', choices=['record', 'replay', 'both'])
    ap.add_argument('--sessions')
    ap.add_argument('--models')
    ap.add_argument('--model')
    ap.add_argument('--out')
    ap.add_argument('--rec')
    ap.add_argument('--scoped', action='store_true', help='按 2.0 智能体路径回放（逐步并入检查范围、接上课程上下文钩子）')
    a = ap.parse_args(argv)
    if a.mode in ('record', 'both'):
        tutor, guard = load_env(a.models, a.model)
        record(load_sessions(a.sessions), tutor, guard, a.out)
    if a.mode in ('replay', 'both'):
        ok = replay(a.rec or a.out, scoped=a.scoped)
        sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
