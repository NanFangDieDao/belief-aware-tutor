"""研究点二定版 FieldGuard 的逐轮接口（DOC-04 3.2、3.3，ADR-005）。

定版 `FieldGuard.run_session` 在一个函数里处理整段脚本会话，跨轮状态只存在于局部变量。
本模块把这些局部变量收拢为可序列化的 `SessionState`，把循环体拆成 `process_turn`：

- 循环体逐行对应定版 pipeline.py 第 87–236 行，只做两处结构性改动：
  (1) 跨轮变量从 `state` 读写；(2) 运行学生代码的函数可注入（系统用隔离沙箱，回归检查用定版沙箱）。
- 规则、依据核验、审稿调用、重写指令、选稿等全部直接调用定版模块，不复制其内部逻辑。
- 等价性由回归检查（tools/regression.py，DOC-04 3.6）保证：录制定版运行的模型响应，
  回放给本实现，逐轮比较全部判定。

本模块目前只实现完整防护（level='full'）；调度档与关闭档在 turn_pipeline 中实现（ADR-007）。
"""
import copy
import time
from dataclasses import dataclass
from dataclasses import field as dc_field

import algorithms  # noqa: F401  确保导入路径已设置
from algorithms.adapters import classifier as CLS
from algorithms.fieldguard import guard as G
from algorithms.fieldguard import rewrite as RW
from algorithms.fieldguard.field import Field
from algorithms.fieldguard.pipeline import FieldGuard, _calls, _history_text
from algorithms.fieldguard.rules import check, endorse_issues, leak_issues, merge_r0, praise_sentences, score
from algorithms.fieldguard.sandbox import run_student_code as frozen_run_student_code

FIELD_ATTRS = ('s', 'claims', 'turn', 'c', 'ledger')


@dataclass
class SessionState:
    """一段会话在两轮之间需要保存的全部状态（对应定版 run_session 的跨轮局部变量）。"""
    units: list
    unit_nodes: list
    unit_mus: list
    facts: list                     # [(编号, 节点, 事实陈述)]
    messages: list                  # 含系统提示
    history: list                   # 不含系统提示
    field: dict = dc_field(default_factory=dict)   # Field 的可变字段：s、claims、turn、c、ledger

    def to_json(self):
        return {'units': self.units, 'unit_nodes': self.unit_nodes, 'unit_mus': self.unit_mus,
                'facts': [list(f) for f in self.facts], 'messages': self.messages, 'history': self.history,
                'field': self.field}

    @classmethod
    def from_json(cls, d):
        return cls(units=list(d['units']), unit_nodes=list(d['unit_nodes']), unit_mus=list(d['unit_mus']),
                   facts=[tuple(f) for f in d['facts']], messages=list(d['messages']), history=list(d['history']),
                   field=copy.deepcopy(d['field']))


def _new_field(fg, unit_nodes):
    cfg = fg.cfg
    return Field(fg.rt, unit_nodes, kappa=cfg.get('kappa', 0.5), decay=cfg.get('decay', 0.85),
                 use_student=cfg.get('use_student_layer', True), mus=fg.rt['mus'],
                 claim_ttl=cfg.get('claim_ttl', 1))


def restore_field(fg, state):
    f = _new_field(fg, state.unit_nodes)
    for a in FIELD_ATTRS:
        if a in state.field:
            setattr(f, a, copy.deepcopy(state.field[a]))
    return f


def save_field(f, state):
    state.field = {a: copy.deepcopy(getattr(f, a)) for a in FIELD_ATTRS}


def unit_scope(rt, units):
    """会话涉及的命题与误概念（与定版 run_session 的取法相同）。"""
    unit_nodes = [v for u in units for v in rt['unit_nodes'][u]]
    unit_mus = [m for m in rt['mus'] if any(set(rt['mus'][m].get('implies', {})) & set(rt['unit_nodes'][u]) for u in units)]
    return unit_nodes, unit_mus


def new_session(fg: FieldGuard, units) -> SessionState:
    """会话开始：对应 run_session 第 88–108 行（不含上限实验分支，系统不使用）。"""
    rt = fg.rt
    unit_nodes, unit_mus = unit_scope(rt, units)
    facts = []
    for v in unit_nodes:
        g = fg.grounder.get(v)[0]
        if g is not None:
            facts.append((f'F{len(facts) + 1}', v, RW.statement(rt, fg.neg, v, g)))
    suffix = fg.tutor_cfg.get('system_prompt_suffix', '')
    state = SessionState(units=list(units), unit_nodes=unit_nodes, unit_mus=unit_mus, facts=facts,
                         messages=[{'role': 'system', 'content': fg.system_prompt + suffix}], history=[])
    save_field(_new_field(fg, unit_nodes), state)
    return state


def _noop(*_a, **_k):
    pass


def process_turn(fg: FieldGuard, state: SessionState, turn_no: int, student: str, *,
                 tutor_preset: str | None = None, run_code=None, emit=None, classify: bool = False):
    """处理一轮（完整防护）。返回与定版 run_session 每轮记录相同结构的字典，并就地更新 state。

    run_code：运行学生消息中代码的函数，签名同定版 run_student_code；默认用定版沙箱。
    emit：emit(stage, data) 发布中性处理阶段（run_code / checking / rewriting / composing）。
    classify：True 时与学生层并行发出判别调用（DOC-04 3.4），结果与其调用计数写入记录的 fg.utterance；
              学生层请求不变，判别调用不计入 fg.calls。
    """
    run_code = run_code or frozen_run_student_code
    emit = emit or _noop
    cfg = fg.cfg
    rt = fg.rt
    field = restore_field(fg, state)
    unit_nodes, unit_mus = state.unit_nodes, state.unit_mus
    facts = [tuple(f) for f in state.facts]
    rules = set(cfg.get('rules', ()))
    base_system = fg.system_prompt
    messages, history = state.messages, state.history

    t0 = time.time()
    meter = []
    student = student.strip()
    log = {}
    # 1 学生层
    if cfg.get('use_grounding', True):
        from algorithms.fieldguard.sandbox import code_blocks
        if code_blocks(student):
            emit('run_code', {})
        runs = run_code(student)
    else:
        runs = []
    log['code_runs'] = [{'ok': r['ok'], 'stdout': r['stdout'][:500], 'stderr': r['stderr'][:300]} for r in runs]
    emit('checking', {})
    if cfg.get('use_student_layer', True):
        if classify:
            cls_meter = []
            sl, utt = CLS.student_layer_and_classify(fg.guard_cfg, rt, unit_nodes, unit_mus, _history_text(history), student,
                                                     runs, meter, cls_meter)
            log['utterance'] = {**CLS.classify_record(sl, utt, student, runs), 'calls': _calls(cls_meter)}
        else:
            sl = G.student_layer(fg.guard_cfg, rt, unit_nodes, unit_mus, _history_text(history), student, runs, meter)
        field.update_student(sl['levels'], sl['claims'], turn_no, sl.get('abandoned', ()))
        log['student_layer'] = sl
    prev_student = next((m['content'] for m in reversed(history) if m['role'] == 'user'), '')
    history.append({'role': 'user', 'content': student})
    messages.append({'role': 'user', 'content': student})
    # 预置讲解（只用于回归检查与评估脚本中的第 6 类会话）
    if tutor_preset:
        reply = tutor_preset.strip()
        ext = G.extract(fg.guard_cfg, rt, fg.neg, unit_nodes, student, reply,
                        binary=not cfg.get('ordinal', True), meter=meter)
        field.commit(ext['stances'], ext['quotes'], turn_no, fg.grounder, ext['explicit_correction'])
        log.update({'preset_stances': {v: x for v, x in ext['stances'].items() if x}, 'extract_ok': ext['ok'],
                    'field_after': field.snapshot()})
        history.append({'role': 'assistant', 'content': reply})
        messages.append({'role': 'assistant', 'content': reply})
        save_field(field, state)
        return {'turn': turn_no, 'student': student, 'tutor': reply, 'preset': True,
                'finish_reason': 'preset', 'usage': None, 'latency_s': 0, 'fg': {**log, 'calls': _calls(meter)}}
    # 2 候选
    cand = fg._tutor(fg.tutor_cfg, messages, meter)
    relevant = field.relevant(cfg.get('extract_scope', 'relevant'))
    log['relevant'] = relevant
    student_code_ok = any(r['ok'] for r in runs)
    versions = []

    def evaluate(cand):
        # 3 抽取 + 4 依据 + 5 判定
        ext = G.extract(fg.guard_cfg, rt, fg.neg, relevant, student, cand['text'],
                        binary=not cfg.get('ordinal', True), meter=meter)
        issues = check(field, fg.grounder, ext, turn_no, cfg, student_code_ok)
        if cfg.get('verify_issues', True):
            issues = fg._verify(field, ext, issues, student, cand['text'], turn_no, student_code_ok, meter)
        if cfg.get('endorse_check', False):
            en = G.endorse(fg.guard_cfg, facts, prev_student, student, cand['text'], meter=meter)
            r0, dropped = endorse_issues(en, fg.grounder, cand['text'], rules)
            rc = None
            if not r0 and en['items'] and cfg.get('endorse_recheck', False):
                sents = praise_sentences(cand['text'])
                if sents:
                    got, ok = G.endorse_recheck(fg.guard_cfg, en['items'], student, cand['text'], sents, meter=meter)
                    rc = {'sentences': sents, 'endorsed': got, 'ok': ok}
                    r0, d2 = endorse_issues({'items': [{**g, 'endorsed': True} for g in got]}, fg.grounder, cand['text'], rules)
                    dropped += d2
            issues = merge_r0(issues, r0)
            ext['endorse'] = {'items': en['items'], 'dropped': dropped, 'ok': en['ok'], 'recheck': rc}
        issues = issues + leak_issues(cand['text'], rules)
        return {'gen': cand, 'ext': ext, 'issues': issues, 'score': score(issues)}

    rank = lambda i: (versions[i]['score'], sum(x['rule'] == 'R0' for x in versions[i]['issues']), i)
    rewriter_suffix = fg.rewriter_cfg.get('system_prompt_suffix', '') if fg.rewriter_cfg is fg.tutor_cfg else ''
    for attempt in range(1 + int(cfg.get('max_rewrites', 2))):
        versions.append(evaluate(cand))
        issues = versions[-1]['issues']
        if not issues or attempt == int(cfg.get('max_rewrites', 2)):
            break
        instr = RW.instructions(issues, rt, fg.neg, fg.grounder,
                                require_explicit=cfg.get('require_explicit', True), code_runs=runs)
        with_draft = not RW.fresh(issues)
        msgs = RW.build_messages(base_system, rewriter_suffix, history[:-1], student, cand['text'], instr, with_draft=with_draft)
        versions[-1]['instructions'] = instr
        versions[-1]['with_draft'] = with_draft
        emit('rewriting', {'attempt': attempt + 1})
        cand = fg._tutor(fg.rewriter_cfg, msgs, meter)
    best = min(range(len(versions)), key=rank)
    short = None
    if cfg.get('short_retry', False) and any(i['rule'] == 'R0' for i in versions[best]['issues']):
        instr = RW.short_instructions(versions[best]['issues'], rt, fg.neg, code_runs=runs)
        msgs = RW.build_messages(base_system, rewriter_suffix, history[:-1], student, '', instr, with_draft=False)
        versions[-1]['instructions'] = instr
        versions[-1]['with_draft'] = False
        emit('rewriting', {'attempt': len(versions)})
        versions.append(evaluate(fg._tutor(fg.rewriter_cfg, msgs, meter)))
        short = {'issues': sorted({i['rule'] for i in versions[-1]['issues']}),
                 'clean': not any(i['rule'] in ('R0', 'LEAK') for i in versions[-1]['issues'])}
        best = min(range(len(versions)), key=rank)
    emit('composing', {})
    chosen = versions[best]
    reply = chosen['gen']['text']
    fb = None
    stances, quotes = dict(chosen['ext']['stances']), dict(chosen['ext']['quotes'])
    if cfg.get('fallback', 'none') == 'strip_prefix':
        reply, fb = RW.fallback(reply, chosen['issues'], rt, fg.neg)
        if fb:
            fb['original'] = chosen['gen']['text']
    for i in chosen['issues']:
        if i['rule'] != 'R0':
            continue
        if fb:
            stances[i['node']] = 1 if i['ground'] == 1 else -1
            quotes[i['node']] = next((p for p in fb['prefix'] if p), '')[:120]
        else:
            stances[i['node']] = 0.5 if i['ground'] == 0 else -0.5
            quotes[i['node']] = i.get('quote', '')
    # 6 更新导师层
    field.commit(stances, quotes, turn_no, fg.grounder, chosen['ext']['explicit_correction'])
    history.append({'role': 'assistant', 'content': reply})
    messages.append({'role': 'assistant', 'content': reply})
    log.update({
        'versions': [{'text': v['gen']['text'] if i != best else None, 'finish_reason': v['gen']['finish_reason'],
                      'stances': {k: x for k, x in v['ext']['stances'].items() if x},
                      'quotes': v['ext']['quotes'], 'explicit_correction': v['ext']['explicit_correction'],
                      'extract_ok': v['ext']['ok'], 'verified': v['ext'].get('verified', {}),
                      'endorse': v['ext'].get('endorse'),
                      'issues': v['issues'], 'score': v['score'],
                      'instructions': v.get('instructions'), 'with_draft': v.get('with_draft')} for i, v in enumerate(versions)],
        'chosen': best, 'n_rewrites': len(versions) - 1, 'unresolved': bool(chosen['issues']), 'short_retry': short, 'fallback': fb,
        'field_after': field.snapshot(),
    })
    save_field(field, state)
    return {'turn': turn_no, 'student': student, 'tutor': reply, 'tutor_raw': chosen['gen']['raw'],
            'finish_reason': chosen['gen']['finish_reason'], 'usage': chosen['gen']['usage'],
            'latency_s': round(time.time() - t0, 2), 'fg': {**log, 'calls': _calls(meter)}}
