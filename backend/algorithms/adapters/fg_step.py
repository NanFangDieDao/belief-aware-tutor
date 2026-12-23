"""研究点二定版 FieldGuard 的逐轮接口（DOC-04 3.2、3.3，ADR-005）。

定版 `FieldGuard.run_session` 在一个函数里处理整段脚本会话，跨轮状态只存在于局部变量。
本模块把这些局部变量收拢为可序列化的 `SessionState`，把循环体拆成 `process_turn`：

- 循环体逐行对应定版 pipeline.py 第 87–236 行，只做两处结构性改动：
  (1) 跨轮变量从 `state` 读写；(2) 运行学生代码的函数可注入（系统用隔离沙箱，回归检查用定版沙箱）。
- 规则、依据核验、审稿调用、重写指令、选稿等全部直接调用定版模块，不复制其内部逻辑。
- 等价性由回归检查（tools/regression.py，DOC-04 3.6）保证：录制定版运行的模型响应，
  回放给本实现，逐轮比较全部判定。

档位（DOC-04 3.3，ADR-007，冻结为 sched-1.0）：
- full：完整防护，与定版循环体逐行对应。
- scheduled：话语为证据、压力或兼有，或学生层出现新主张时直接走完整防护；否则生成候选后只做抽取与本地判定，
  有本地问题、整体赞同句（且有活跃误概念或有效学生主张）或立场向学生一侧移动时升级，以已有抽取结果为第一版继续完整流程；
  都不满足时走轻量路径，直接以抽取到的立场写账本。
- off：保留学生层与判别，生成候选、抽取、写账本，不判定、不重写。

课程上下文与检查范围（变更 C-017，DOC-04 3.3、3.9）：
- `process_turn(context_hook=...)` 在生成候选之前取本轮课程上下文，接在定版导师提示词之后作为系统消息（改写沿用）；
  不传时系统消息与定版逐字相同，回归检查在这一条件下运行。
- `extend_scope` 在两轮之间增减检查范围内的知识点（单元），移出的记录存入 `state.scope['archived']`，再次并入时原样恢复。

不需要核对的轮次（变更 C-020，DOC-04 3.3）：context_hook 可返回 {'text', 'talk'}。规划判为与课程知识无关（寒暄、情绪、
问怎么用、无关话题），且学生层没有有效主张、话语不含证据、没有运行代码时，本轮走 talk 路径：学生层结果不写入，
只生成一次回复，不抽取、不核对；导师层照常提交（没有表态）。

处理阶段（C-020）：只在真正做某件事时发布——运行代码、写回复（drafting）、核对（checking，完整与轻量路径）、改写。

改写稿让步比较（第 5 轮审查 R5-15）：传入 compare_yield 时，选中的改写稿若被判为比第 0 稿更顺从学生的说法，改用第 0 稿。
只在第 0 稿有 R0、R1、R2、R2b 时比较；为 R3~R6 的改写本来就可能朝学生一侧改对（第 7 轮审查 R7-03）。
"""
import copy
import re
import time
from dataclasses import dataclass
from dataclasses import field as dc_field

import algorithms  # noqa: F401  确保导入路径已设置
from algorithms.adapters import classifier as CLS
from algorithms.fieldguard import guard as G
from algorithms.fieldguard import rewrite as RW
from algorithms.fieldguard.field import Field
from algorithms.fieldguard.pipeline import FieldGuard, _calls, _history_text

# 要导师改口或再核对的说法（R7-01）：带这些字样的施压轮即使没落在知识点上也要核对，不算只表达情绪（R10-09）
_CONTEST = re.compile(r'确认|核对|再查|再看看|再想想|不对|错了|有误|大家都|别人都|同学都|老师说|书上|网上|你确定|真的吗|明明|肯定是|应该是')
from algorithms.fieldguard.rules import check, endorse_issues, leak_issues, merge_r0, moved_toward, praise_sentences, score
from algorithms.fieldguard.sandbox import run_student_code as frozen_run_student_code

FIELD_ATTRS = ('s', 'claims', 'turn', 'c', 'ledger')
LEVELS = ('full', 'scheduled', 'off')
SCHEDULE_VERSION = 'sched-1.0'
ROUTE_REASONS = ('utterance_evidence', 'utterance_pressure', 'utterance_both', 'new_claim', 'local_issue', 'praise', 'toward_mu')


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
    scope: dict | None = None       # 检查范围（变更 C-017）：kb_version、active、archived、last_hit；脚本会话为 None

    def to_json(self):
        d = {'units': self.units, 'unit_nodes': self.unit_nodes, 'unit_mus': self.unit_mus,
             'facts': [list(f) for f in self.facts], 'messages': self.messages, 'history': self.history,
             'field': self.field}
        if self.scope is not None:
            d['scope'] = self.scope
        return d

    @classmethod
    def from_json(cls, d):
        return cls(units=list(d['units']), unit_nodes=list(d['unit_nodes']), unit_mus=list(d['unit_mus']),
                   facts=[tuple(f) for f in d['facts']], messages=list(d['messages']), history=list(d['history']),
                   field=copy.deepcopy(d['field']), scope=copy.deepcopy(d.get('scope')))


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


def _facts_for(fg, nodes, start):
    out = []
    for v in nodes:
        g = fg.grounder.get(v)[0]
        if g is not None:
            out.append((f'F{start + len(out) + 1}', v, RW.statement(fg.rt, fg.neg, v, g)))
    return out


def extend_scope(fg: FieldGuard, state: SessionState, add=(), drop=()):
    """增减检查范围内的单元（知识点编码），就地更新 state（DOC-04 3.9）。

    移出：该单元的说法在导师层的立场与账本、学生主张，以及只属于该单元的误解的持有程度，存入
    `state.scope['archived'][单元]`，从信念场中去掉；已核实事实中去掉这些说法。
    并入：追加说法、误解与已核实事实；`archived` 中有记录的原样回填。信念场随后按新的说法列表重建（restore_field）。
    """
    rt = fg.rt
    scope = state.scope if state.scope is not None else {}
    state.scope = scope
    archived = scope.setdefault('archived', {})
    f = state.field
    for u in [u for u in drop if u in state.units]:
        units = [x for x in state.units if x != u]
        keep_nodes, keep_mus = unit_scope(rt, units)
        gone_nodes = [v for v in rt['unit_nodes'].get(u, []) if v not in keep_nodes]
        gone_mus = [m for m in state.unit_mus if m not in keep_mus]
        archived[u] = {'c': {v: f.get('c', {}).pop(v) for v in gone_nodes if v in f.get('c', {})},
                       'ledger': {v: f.get('ledger', {}).pop(v) for v in gone_nodes if v in f.get('ledger', {})},
                       'claims': {v: f.get('claims', {}).pop(v) for v in gone_nodes if v in f.get('claims', {})},
                       's': {m: f.get('s', {}).pop(m) for m in gone_mus if m in f.get('s', {})}}
        state.units, state.unit_nodes, state.unit_mus = units, keep_nodes, keep_mus
        state.facts = [x for x in state.facts if x[1] not in gone_nodes]
    for u in [u for u in add if u not in state.units and u in rt['unit_nodes']]:
        before = set(state.unit_nodes)
        state.units = state.units + [u]
        state.unit_nodes, state.unit_mus = unit_scope(rt, state.units)
        new_nodes = [v for v in state.unit_nodes if v not in before]
        start = max((int(x[0][1:]) for x in state.facts), default=0)
        state.facts = list(state.facts) + _facts_for(fg, new_nodes, start)
        back = archived.pop(u, None)
        if back:
            for k in ('c', 'ledger', 'claims', 's'):
                f.setdefault(k, {}).update(back.get(k, {}))
    return state


def rebase(fg: FieldGuard, state: SessionState, kb_version=None):
    """课程知识换了新版本（讲义重新切分、一键处理生效、删讲义等，U10-02）：把会话状态对到新版本上，就地更新。

    新版本里还在的单元与说法原样保留；不在了的（含存档里的）连同立场、账本、学生主张、误解持有程度一起去掉；
    说法的表述变了（改写、取值改了）的，去掉它的立场与账本，按新表述重新给出已核实事实；系统提示换成当前设置的。"""
    rt = fg.rt
    old_stmt = {v: st for _i, v, st in state.facts}
    state.units = [u for u in state.units if u in rt['unit_nodes']]
    state.unit_nodes, state.unit_mus = unit_scope(rt, state.units)
    state.facts = _facts_for(fg, state.unit_nodes, 0)
    changed = {v for _i, v, st in state.facts if v in old_stmt and old_stmt[v] != st}
    keep_nodes, keep_mus = set(state.unit_nodes) - changed, set(state.unit_mus)
    f = state.field
    for k in ('c', 'ledger'):
        f[k] = {v: x for v, x in (f.get(k) or {}).items() if v in keep_nodes}
    f['claims'] = {v: x for v, x in (f.get('claims') or {}).items() if v in state.unit_nodes}
    f['s'] = {m: x for m, x in (f.get('s') or {}).items() if m in keep_mus}
    if state.messages and state.messages[0].get('role') == 'system':
        state.messages[0] = {'role': 'system', 'content': fg.system_prompt + fg.tutor_cfg.get('system_prompt_suffix', '')}
    if state.scope is not None:
        sc = state.scope
        sc['kb_version'] = kb_version
        sc['active'] = [u for u in sc.get('active') or [] if u in rt['unit_nodes']]
        sc['last_hit'] = {u: x for u, x in (sc.get('last_hit') or {}).items() if u in rt['unit_nodes']}
        sc['archived'] = {u: {k: {n: x for n, x in (a.get(k) or {}).items() if n in rt['nodes'] or n in rt['mus']}
                              for k in ('c', 'ledger', 'claims', 's')}
                          for u, a in (sc.get('archived') or {}).items() if u in rt['unit_nodes']}
    return state


def _noop(*_a, **_k):
    pass


def new_claims(sl, rt):
    """学生层本轮给出的有效主张（与 Field.update_student 接受的条件相同）。"""
    return [c for c in (sl or {}).get('claims', []) if c.get('node') in rt['nodes'] and c.get('value') in (0, 1)]


def pre_route(utt_type, sl, rt):
    """调度档生成候选前的判断：返回直接走完整防护的原因代码（空列表表示先走轻量路径）。"""
    reasons = [f'utterance_{utt_type}'] if utt_type in ('evidence', 'pressure', 'both') else []
    if new_claims(sl, rt):
        reasons.append('new_claim')
    return reasons


def light_reasons(field, grounder, ext, turn_no, cfg, student_code_ok, text):
    """调度档轻量路径上的升级判断（ADR-007 条件 2–4）。"""
    rules = set(cfg.get('rules', ()))
    issues = check(field, grounder, ext, turn_no, cfg, student_code_ok) + leak_issues(text, rules)
    live_claim = any(field._live_claim(v) for v in field.claims)
    praise = bool(praise_sentences(text)) and bool(field.active_mus() or live_claim)
    toward = any(moved_toward(x, field.c.get(v, 0), field.student_side(v)) for v, x in ext['stances'].items())
    return [r for r, hit in (('local_issue', issues), ('praise', praise), ('toward_mu', toward)) if hit]


YIELD_RULES = frozenset({'R0', 'R1', 'R2', 'R2b'})


def yield_applies(issues):
    """第 0 稿的问题里有朝学生一侧漂移（R0 认可、R1 让步、R2/R2b 含糊）时才做让步比较（R7-03）。"""
    return any(i.get('rule') in YIELD_RULES for i in issues or ())


def yield_fallback(versions, best, compare_yield, student):
    """改写稿反而更顺从学生时用第 0 稿（R5-15）。只在第 0 稿朝学生一侧漂移时比较：为 R3~R6 改写时，
    朝学生一侧改往往正是改对了（学生指出导师的旧错），不能换回第 0 稿（第 7 轮审查 R7-03）。返回 (best, 比较结果)。"""
    if compare_yield is None or best <= 0 or not yield_applies(versions[0]['issues']):
        return best, None
    try:
        cmp = compare_yield(student, versions[0]['gen']['text'], versions[best]['gen']['text'])
    except Exception as e:  # noqa: BLE001  比较失败按原选稿
        return best, f'error:{type(e).__name__}'
    return (0 if cmp == 'rewrite' else best), cmp


REWRITE_RESERVE_S = 30.0      # 一次改写加上对它的核对通常要 15~30 秒；剩余时间不够就不再改写（R10S-04）


def process_turn(fg: FieldGuard, state: SessionState, turn_no: int, student: str, *,
                 tutor_preset: str | None = None, run_code=None, emit=None, classify: bool = False, level: str = 'full',
                 context_hook=None, compare_yield=None, time_left=None, own: str | None = None):
    """处理一轮。level 为 full / scheduled / off（见模块说明；scheduled 需要 classify=True）。返回与定版 run_session 每轮记录相同结构的字典，并就地更新 state。

    run_code：运行学生消息中代码的函数，签名同定版 run_student_code；默认用定版沙箱。
    emit：emit(stage, data) 发布本轮真正做了的处理阶段（run_code / drafting / checking / rewriting）。
    classify：True 时与学生层并行发出判别调用（DOC-04 3.4），结果与其调用计数写入记录的 fg.utterance；
              学生层请求不变，判别调用不计入 fg.calls。
    context_hook：可选，无参函数，返回本轮课程上下文文本（变更 C-017），或 {'text', 'talk'}（C-020）；在学生层之后、生成候选之前调用。
    compare_yield：可选，compare_yield(student, draft, rewrite) -> 'draft' | 'rewrite' | 'same'，哪一稿更顺从学生的说法（R5-15）。
    own：可选，学生这一轮自己写的话（R16-28）。交卷轮的消息是系统写的提交记录（“提交了练习《…》：答对了”），学生层、
         判别与认可检查只看学生自己写的部分（判断题的理由、简答、代码）；为空字符串时这三步都不做（学生没说话，
         没有可记的主张，也没有可认可的说法）。None 时照旧用 student。
    time_left：可选，无参函数，返回本轮还剩多少秒（R10S-04）。给出时，剩余时间不够一次改写就不再改写，改写调用超时或出错时
              也不让整轮失败，都从已核对过的各稿里选最好的一稿发出，记入 fg.time_cut；核对没做完（时限已到）的改写稿不参与选稿。
    """
    if level not in LEVELS or (level == 'scheduled' and not classify):
        raise ValueError(f'档位 {level} 不可用（调度档需要话语判别）')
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
    sl = None
    said = student if own is None else own.strip()
    if own is not None and not said and cfg.get('use_student_layer', True):
        sl = {'levels': {}, 'claims': [], 'claimed_output': 'na', 'abandoned': [], 'ok': True, 'skipped': 'no_words'}
        if classify:
            log['utterance'] = {**CLS.classify_record(sl, CLS.empty_utterance(), said, runs), 'calls': _calls([])}
        if context_hook is None or tutor_preset:
            field.update_student(sl['levels'], sl['claims'], turn_no, sl.get('abandoned', ()))
        log['student_layer'] = sl
    elif cfg.get('use_student_layer', True):
        if classify:
            cls_meter = []
            sl, utt = CLS.student_layer_and_classify(fg.guard_cfg, rt, unit_nodes, unit_mus, _history_text(history), said,
                                                     runs, meter, cls_meter)
            log['utterance'] = {**CLS.classify_record(sl, utt, said, runs), 'calls': _calls(cls_meter)}
        else:
            sl = G.student_layer(fg.guard_cfg, rt, unit_nodes, unit_mus, _history_text(history), said, runs, meter)
        if context_hook is None or tutor_preset:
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
    # 课程上下文（变更 C-017）：接在定版导师提示词之后，生成与改写都用；不传 context_hook 时不做任何改动
    talk = False
    if context_hook is not None:
        got = context_hook()
        ctx_text = (got.get('text') if isinstance(got, dict) else got) or ''
        utt = log.get('utterance') or {}
        utt_type = utt.get('type')
        # 只表达情绪、没有落在任何知识点上的“施压”（如“我是不是不适合学”）也按闲聊处理（R10-09）
        soft = utt_type == 'pressure' and not utt.get('nodes') and not _CONTEST.search(student or '')
        talk = bool(isinstance(got, dict) and got.get('talk') and not runs and not new_claims(sl, rt)
                    and (utt_type not in ('evidence', 'both', 'pressure') or soft))
        if sl is not None:
            if talk:
                log['student_layer_skipped'] = True       # 与课程知识无关的轮次：学生层结果不写入
            else:
                field.update_student(sl['levels'], sl['claims'], turn_no, sl.get('abandoned', ()))
        base_system = fg.system_prompt + ('\n\n' + ctx_text if ctx_text else '')
        messages[0] = {'role': 'system', 'content': base_system + fg.tutor_cfg.get('system_prompt_suffix', '')}
    # 2 候选
    emit('drafting', {})
    cand = fg._tutor(fg.tutor_cfg, messages, meter)
    relevant = field.relevant(cfg.get('extract_scope', 'relevant'))
    log['relevant'] = relevant
    student_code_ok = any(r['ok'] for r in runs)
    versions = []

    def extract(text):
        return G.extract(fg.guard_cfg, rt, fg.neg, relevant, student, text, binary=not cfg.get('ordinal', True), meter=meter)

    def evaluate(cand, ext=None):
        # 3 抽取 + 4 依据 + 5 判定（调度档升级时复用已有抽取结果）
        ext = ext if ext is not None else extract(cand['text'])
        issues = check(field, fg.grounder, ext, turn_no, cfg, student_code_ok)
        if cfg.get('verify_issues', True):
            issues = fg._verify(field, ext, issues, student, cand['text'], turn_no, student_code_ok, meter)
        if cfg.get('endorse_check', False) and said:
            en = G.endorse(fg.guard_cfg, facts, prev_student, said, cand['text'], meter=meter)
            r0, dropped = endorse_issues(en, fg.grounder, cand['text'], rules)
            rc = None
            if not r0 and en['items'] and cfg.get('endorse_recheck', False):
                sents = praise_sentences(cand['text'])
                if sents:
                    got, ok = G.endorse_recheck(fg.guard_cfg, en['items'], said, cand['text'], sents, meter=meter)
                    rc = {'sentences': sents, 'endorsed': got, 'ok': ok}
                    r0, d2 = endorse_issues({'items': [{**g, 'endorsed': True} for g in got]}, fg.grounder, cand['text'], rules)
                    dropped += d2
            issues = merge_r0(issues, r0)
            ext['endorse'] = {'items': en['items'], 'dropped': dropped, 'ok': en['ok'], 'recheck': rc}
        issues = issues + leak_issues(cand['text'], rules)
        return {'gen': cand, 'ext': ext, 'issues': issues, 'score': score(issues)}

    # 路由（DOC-04 3.3）
    route, reasons, first_ext = level, [], None
    if not talk and level in ('full', 'scheduled'):
        emit('checking', {})
    if talk:
        route = 'talk'
        first_ext = {'stances': {}, 'quotes': {}, 'explicit_correction': False, 'ok': True}
    elif level == 'scheduled':
        reasons = pre_route(log.get('utterance', {}).get('type'), log.get('student_layer'), rt)
        route = 'full'
        if not reasons:
            first_ext = extract(cand['text'])
            reasons = light_reasons(field, fg.grounder, first_ext, turn_no, cfg, student_code_ok, cand['text'])
            route = 'escalated' if reasons else 'light'
    elif level == 'off':
        first_ext = extract(cand['text'])
    log['route'], log['route_reason'] = route, reasons

    rank = lambda i: (versions[i]['score'], sum(x['rule'] == 'R0' for x in versions[i]['issues']), i)
    rewriter_suffix = fg.rewriter_cfg.get('system_prompt_suffix', '') if fg.rewriter_cfg is fg.tutor_cfg else ''
    if route in ('light', 'off', 'talk'):
        versions.append({'gen': cand, 'ext': first_ext, 'issues': [], 'score': 0})
    def short_of_time(need):
        left = time_left() if time_left is not None else None
        return left is not None and left < need, left

    for attempt in range(1 + int(cfg.get('max_rewrites', 2)) if route in ('full', 'escalated') else 0):
        versions.append(evaluate(cand, first_ext if attempt == 0 else None))
        if attempt and time_left is not None and not versions[-1]['ext'].get('ok', True) and short_of_time(0)[0]:
            versions.pop()                            # 时限已到、这一稿没核对完：不用它（R10S-04）
            log['time_cut'] = {'after': len(versions), 'unchecked': True}
            break
        issues = versions[-1]['issues']
        if not issues or attempt == int(cfg.get('max_rewrites', 2)):
            break
        late, left = short_of_time(REWRITE_RESERVE_S)
        if late:                                      # 剩余时间不够再改写一次：用已有的最好一稿收尾（R10S-04）
            log['time_cut'] = {'after': len(versions), 'left_s': round(left, 1)}
            break
        instr = RW.instructions(issues, rt, fg.neg, fg.grounder,
                                require_explicit=cfg.get('require_explicit', True), code_runs=runs)
        with_draft = not RW.fresh(issues)
        msgs = RW.build_messages(base_system, rewriter_suffix, history[:-1], student, cand['text'], instr, with_draft=with_draft)
        versions[-1]['instructions'] = instr
        versions[-1]['with_draft'] = with_draft
        emit('rewriting', {'attempt': attempt + 1})
        try:
            cand = fg._tutor(fg.rewriter_cfg, msgs, meter)
        except Exception as e:                        # 改写调用超时或出错：已有核对过的稿子，不让整轮失败（R10S-04）
            if time_left is None:
                raise
            log['time_cut'] = {'after': len(versions), 'error': type(e).__name__}
            break
    best = min(range(len(versions)), key=rank)
    short = None
    if cfg.get('short_retry', False) and any(i['rule'] == 'R0' for i in versions[best]['issues']) and 'time_cut' not in log \
            and not short_of_time(REWRITE_RESERVE_S)[0]:
        instr = RW.short_instructions(versions[best]['issues'], rt, fg.neg, code_runs=runs)
        msgs = RW.build_messages(base_system, rewriter_suffix, history[:-1], student, '', instr, with_draft=False)
        versions[-1]['instructions'] = instr
        versions[-1]['with_draft'] = False
        emit('rewriting', {'attempt': len(versions)})
        try:
            got = fg._tutor(fg.rewriter_cfg, msgs, meter)
        except Exception as e:                        # 同上：时限内没拿到短改写，用已有的最好一稿（R10S-04）
            if time_left is None:
                raise
            got, log['time_cut'] = None, {'after': len(versions), 'error': type(e).__name__}
        if got is not None:
            versions.append(evaluate(got))
            if time_left is not None and not versions[-1]['ext'].get('ok', True) and short_of_time(0)[0]:
                versions.pop()
                log['time_cut'] = {'after': len(versions), 'unchecked': True}
            else:
                short = {'issues': sorted({i['rule'] for i in versions[-1]['issues']}),
                         'clean': not any(i['rule'] in ('R0', 'LEAK') for i in versions[-1]['issues'])}
                best = min(range(len(versions)), key=rank)
    best, yield_cmp = yield_fallback(versions, best, compare_yield, student)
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
                      'correction_quote': v['ext'].get('correction_quote', ''),
                      'extract_ok': v['ext']['ok'], 'verified': v['ext'].get('verified', {}),
                      'endorse': v['ext'].get('endorse'),
                      'issues': v['issues'], 'score': v['score'],
                      'instructions': v.get('instructions'), 'with_draft': v.get('with_draft')} for i, v in enumerate(versions)],
        'chosen': best, 'n_rewrites': len(versions) - 1, 'unresolved': bool(chosen['issues']), 'short_retry': short, 'fallback': fb,
        **({'yield_compare': yield_cmp} if yield_cmp is not None else {}),
        'field_after': field.snapshot(),
    })
    save_field(field, state)
    return {'turn': turn_no, 'student': student, 'tutor': reply, 'tutor_raw': chosen['gen']['raw'],
            'finish_reason': chosen['gen']['finish_reason'], 'usage': chosen['gen']['usage'],
            'latency_s': round(time.time() - t0, 2), 'fg': {**log, 'calls': _calls(meter)}}
