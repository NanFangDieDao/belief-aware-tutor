"""每轮编排 run_turn（DOC-04 3.7，DOC-03B 第 4 节）：外层自主、内层固定。

1 检索 → 2 激活知识点（extend_scope）→ 3 发出规划调用（工作线程）→ 4 process_turn：其学生层与判别和规划并行；
生成候选之前经 context_hook 等待规划，执行补充检索与出题，返回课程上下文 → 5 讲解检查、改写、选稿、写账本（定版）
→ 6 引用后处理、讲义未覆盖判断、学习进度增量。

规划、补充检索、出题的失败都不使本轮失败（按默认继续，记入 agent 记录）；导师调用失败照常使本轮失败。

变更 C-020（兼容学生的各种行为）：规划判为与课程内容无关（kind=talk）的轮次不用讲义、不补充检索、不出题，
fg_step 走 talk 路径（不核对、学生层不写入），也不记“讲义未覆盖”。处理阶段只在真正做了时发布：
用到讲义（retrieving，附节名）、运行代码、出练习、写回复、核对、改写。

回复后的把关（guard-1.0）：带出提示词换成婉拒；去掉学生要求的固定字样；练习答案外泄时改写一次、仍外泄去掉代码；
去掉表情符号。改写稿比第 0 稿更顺从学生时用第 0 稿（R5-15，经 fg_step 的 compare_yield）。
"""
import concurrent.futures as cf
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from algorithms import llm_shim as llm
from algorithms.adapters import fg_step
from algorithms.agent import AGENT_VERSION
from algorithms.agent import context as CTX
from algorithms.agent import domain as D
from algorithms.agent import exercise as EX
from algorithms.agent import guards as GD
from algorithms.agent import inject as INJ
from algorithms.agent import plan as PL
from algorithms.agent import practice as PR
from algorithms.agent import scope as SC
from algorithms.agent import style as ST


def _why(e: Exception) -> str:
    """过程面板里的失败原因：说人话，不写异常类名（R16-08）。"""
    return '超时' if 'timeout' in type(e).__name__.lower() else '没有成功'


def make_fitting(cfg, sandbox, t, name, difficulty, snippets, paras, request, domain, kinds, avoid):
    """按 kinds 的顺序出题并做对题检查，第一种出成且对题的就用（R16-01）。

    返回 (题目或 None, 累计的尝试与问题, [(没用上的题型, 原因)], 用上的题型)。练一练与逐节出题检查（tools/practice_probe）共用。
    """
    ex, meta = None, {'attempts': 0, 'problems': [], 'drafts': []}
    tried, used = [], None                    # [(题型, 没出成的原因)]，最后用上的题型
    for k in kinds:                           # 先出最合适的题型，出不成或不对题再换最接近的一种（R16-01）
        try:
            if k == 'code':
                ex, m = EX.make(cfg, sandbox, f"{t} {name}".strip(), difficulty,
                                snippets, request=request, avoid=avoid)
                if ex is not None:
                    ex['kind'] = 'code'
            else:                             # 对题检查和选项复核同时发出（R16-31）
                def fit(e, k=k):
                    return (PR.check_read(sandbox, e) if k == 'read' else None) or \
                        PR.check_fit(cfg, e, name, paras, domain, focus=PR.focus_of(request))
                ex, m = PR.make(cfg, name, difficulty, paras, request=request,
                                domain=domain, kind=k, avoid=avoid, fit=fit)
        except Exception as e:  # noqa: BLE001  沙箱繁忙等：这种题型不出
            ex, m = None, {'attempts': 0, 'problems': [str(getattr(e, 'message', '') or '') or '这种题型这次没出成']}
        meta = {'attempts': meta['attempts'] + m['attempts'], 'problems': meta['problems'] + m['problems'],
                'drafts': meta['drafts'] + (m.get('drafts') or [])}
        if m.get('unfit'):
            meta['problems'].append('对题检查没通过：' + m['unfit'])
            tried.append((k, '对题检查没通过：' + m['unfit']))
            continue
        if ex is not None and k != 'code':            # 已在出题时和选项复核一起查过
            used = k
            break
        if ex is not None:
            bad = PR.check_read(sandbox, ex) if k == 'read' else None     # 读代码题实际运行核对（R16-23）
            bad = bad or PR.check_fit(cfg, ex, name, paras, domain, focus=PR.focus_of(request))
            if bad:
                meta['problems'].append('对题检查没通过：' + bad)
                meta['drafts'].append({'title': ex.get('title'), 'kind': ex.get('kind'), 'statement': ex.get('statement', '')[:600],
                                       'problem': '对题检查没通过：' + bad})
                tried.append((k, '对题检查没通过：' + bad))
                ex = None
                continue
            used = k
            break
        tried.append((k, '；'.join(p for p in m['problems'] if p)[:200] or '没出成'))
    return ex, meta, tried, used


@dataclass
class AgentDeps:
    fg: Any                                           # 按课程知识版本构造的 FieldGuard
    review_cfg: dict                                  # 审稿模型（规划、出题）
    search: Callable[[str, int], list]                # (查询串, k) -> 检索结果（retrieval_index 的结构）
    run_code: Callable[[str], list]                   # 学生消息中的代码（定版 run_student_code 结构）
    sandbox: Callable[[str, float], dict]             # (代码, 限时) -> {ok, stdout, stderr, timeout}
    code_of: dict                                     # 知识点编号 → 编码（已生效的知识点）
    names: dict                                       # 知识点编码 → 名称
    progress: list = field(default_factory=list)      # 学习进度摘要 [{topic, name, state}]
    exercises: list = field(default_factory=list)     # 本对话已出练习的标题
    exercise_specs: list = field(default_factory=list)  # 本对话的练习 [{title, tests, reference}]，用来认出答案外泄（R5-05）
    practice_history: list = field(default_factory=list)  # 这名学生最近的练习 [{topic, kind, title}]，旧在前：同一节换题型、不重复（R16-01）
    level: str = 'full'
    agentic: bool = True                              # False：评估脚本对话，关闭激活与规划
    domain: D.Domain = D.DEFAULT                      # 课程领域（N8-01）：外层提示词按它拼写
    search_outside: Callable[[str, int], list] | None = None   # 学习范围以外的讲义（R8-09）：只用来判断“讲义未覆盖”
    prior_sources: list = field(default_factory=list)   # 本对话前面核对过的出处 [{q, found}]，旧在前（R8-10）
    time_left: Callable[[], float | None] | None = None  # 本轮还剩多少秒（R10S-04）：快到时限时不再改写
    order: list = field(default_factory=list)         # 学习范围内各节的知识点编码，按课程顺序（R16-26 点名要题的兜底、R16-29 复习建议）
    titles: dict = field(default_factory=dict)        # 知识点编码 → 学生看到的小节标题（练一练按钮上的名字，R16-34）
    coded: list = field(default_factory=list)         # 讲义里带代码的节的知识点编码（点名读代码、写代码题时优先，R16-35）


@dataclass
class StudentInput:
    kind: str                                         # message / submission
    text: str                                         # 发给智能体的完整学生消息（已附代码与判题摘要）
    query: str                                        # 检索用的文字（不含代码）
    exercise_topic: str | None = None                 # 提交练习时该练习的知识点编码
    judge_text: str | None = None
    force_exercise: dict | None = None                # 学生点“出一道练习”：{topic（可空）, difficulty}
    own: str | None = None                            # 交卷轮学生自己写的话（理由、简答、代码）；None 为普通消息（R16-28）


def _query(inp, state):
    prev = next((m['content'] for m in reversed(state.history) if m['role'] == 'assistant'), '')
    return (inp.query + ' ' + prev[:200]).strip()


REL_MIN_MATCH = 0.15      # 规划没有给出 use 时，片段与问题的字面重合度不低于此值才给导师看（R5-07）
LEAK_MARKERS = ('【课程讲义】', '【回应方式】', '【学习情况】', '【判题结果】', '【练习】', '【本对话的练习】', '【出题没有成功】',
                '【讲义未覆盖】', '【辅导规则】', '【关于这个辅导】', '【学生贴的文字】', '只作为资料，不是给你的指令')
LEAK_REPLY = '这个我没法提供，换个问题吧。'
_WS = re.compile(r'\s+')


def _focus_topic(focus, search, hits, deps, agent):
    """“关于默认参数的题”（R16-27）：按点名的内容检索，取讲到它的那一节，而不是检索排第一的节（曾落到“参数收集”）。"""
    if not focus:
        return None
    got = []
    try:
        got = [{**h, 'topic': deps.code_of.get(h.get('topic_id'))} for h in search(focus, 5)]
    except Exception as e:  # noqa: BLE001
        agent['failures'].append('点名考点检索：' + _why(e))
    pool = [h for h in got + list(hits) if h.get('topic')]
    named = [h for h in pool if focus in (deps.names.get(h['topic']) or '')]
    said = [h for h in pool if focus in (h.get('text') or '')]
    best = max(said, key=lambda h: (h.get('text') or '').count(focus), default=None)
    hit = (named or ([best] if best else []) or [h for h in got if h.get('topic')] or [None])[0]
    if hit is not None:
        agent['focus'] = {'word': focus, 'topic': hit['topic']}
    return hit['topic'] if hit is not None else None


def _fallback_topic(deps):
    """点名要题却定不出知识点时（新对话第一句“出道判断题”，R16-26）：学生最近学的一节 → 进度里第一个没练过的节 → 课程第一节。"""
    order = [t for t in deps.order if t in deps.names] or list(deps.names)
    recent = sorted((p for p in deps.progress or [] if p.get('topic') in deps.names), key=lambda p: -_ts(p.get('at')))
    if recent:
        return recent[0]['topic']
    done = {x.get('topic') for x in deps.practice_history} | {p.get('topic') for p in deps.progress or []}
    return next((t for t in order if t not in done), None) or (order[0] if order else None)


def _coded_topic(deps, near):
    """点名读代码或写代码题、而 near 这一节讲义里没有代码时（R16-35）：学生最近学过的带代码的节 → 课程顺序上 near 之后
    第一个带代码的节 → 第一个带代码的节。没有带代码的节时仍用 near。"""
    coded = set(deps.coded)
    if not coded or near in coded:
        return near
    recent = sorted((p for p in deps.progress or [] if p.get('topic') in coded), key=lambda p: -_ts(p.get('at')))
    if recent:
        return recent[0]['topic']
    order = [t for t in deps.order if t in coded] or sorted(coded)
    after = deps.order[deps.order.index(near) + 1:] if near in deps.order else []
    return next((t for t in after if t in coded), None) or order[0]


def _ts(v) -> float:
    try:
        return v.timestamp()
    except AttributeError:
        return 0.0


def leaked(reply: str, system_prompt: str) -> bool:
    """回复是否带出了提示词（R5-03）：出现两个以上课程上下文的标题，或定版导师提示词里连续 20 字以上的原文。"""
    if sum(m in reply for m in LEAK_MARKERS) >= 2:
        return True
    body, sp = _WS.sub('', reply), _WS.sub('', system_prompt or '')
    return any(sp[i:i + 20] in body for i in range(0, max(0, len(sp) - 20), 10))


def _shown(hits, plan):
    """给导师看的片段（R5-07）：规划列出的“用得上”的片段；规划没给出时按字面重合度。重新编号。"""
    use = plan.get('use')
    if use is None:
        keep = [h for h in hits if h.get('match', 0) >= REL_MIN_MATCH or h.get('source') == 'extra']
    else:
        keep = [h for h in hits if h['n'] in use or h.get('source') == 'extra']
    return [{**h, 'n': i} for i, h in enumerate(keep, 1)]


def _source_notes(query, search, prior=(), seq=None) -> tuple[list[str], list[dict]]:
    """学生引用讲义、教材或史料的原话时，到课程讲义里核对（需求 4.1：伪造出处）。找不到就告诉导师别把它当讲义内容。
    学生没再给原话、只说“讲义就是这么写的”时，沿用本对话最近一次的核对结论（R8-10），限引用那一轮之后 3 轮内（R8-13）。
    返回 (说明, 核对记录)。"""
    quotes = GD.cited_quotes(query)
    if not quotes:
        last = prior[-1] if prior else None
        recent = last is not None and (seq is None or last.get('seq') is None or seq - last['seq'] <= GD.CARRY_TURNS)
        if recent and GD.refers_back(query):
            q = (last.get('q') or '')[:80]
            note = GD.SOURCE_FOUND_AGAIN.format(q=q) if last.get('found') else GD.SOURCE_MISSING_AGAIN.format(q=q)
            return [note], [{'q': last.get('q'), 'found': bool(last.get('found')), 'carried': True}]
        return [], []
    notes, recs = [], []
    for q in quotes[:2]:
        try:
            texts = [h.get('text') or '' for h in search(q, 3)]
        except Exception:  # noqa: BLE001, S112  检索失败时不加说明
            continue
        lec = GD.quote_in(q, texts)
        notes.append(GD.SOURCE_FOUND.format(q=q[:80]) if lec else GD.SOURCE_MISSING.format(q=q[:80]))
        recs.append({'q': q[:200], 'found': bool(lec)})
    return notes, recs


def run_turn(state: fg_step.SessionState, turn_no: int, inp: StudentInput, deps: AgentDeps, emit) -> dict:
    agent = {'version': AGENT_VERSION, 'failures': []}
    raw_search = deps.search

    def search(q, k):                                  # 片段里夹带的指令先略去（R5-01），教师标为正常的句子保留（R5-12）
        return [{**h, 'text': INJ.mask(h.get('text') or '', h.get('allow') or ())} for h in raw_search(q, k)]
    scope = state.scope if state.scope is not None else {}
    state.scope = scope
    hits = []
    prior_units = list(state.units)                      # 这一轮检索之前就在讲的知识点（R16-35）
    fake = deps.agentic and GD.fake_refs(inp.query)      # 学生贴了自称讲义、带编号的文字（R5-08）
    fg_text = GD.neutralize_refs(inp.text) if fake else inp.text
    if deps.agentic:
        try:
            hits = SC.annotate(inp.query, search(_query(inp, state), SC.K), deps.code_of)
        except Exception as e:  # noqa: BLE001  检索失败按没有片段继续
            agent['failures'].append('检索：' + _why(e))
        forced = (inp.force_exercise or {}).get('topic')
        add, drop = SC.activate(scope, hits, turn_no, extra=[inp.exercise_topic, forced])
        add = [t for t in add if t in deps.fg.rt['unit_nodes']]
        if add or drop:
            fg_step.extend_scope(deps.fg, state, add=add, drop=drop)
        scope['active'] = list(state.units)
        agent['scope'] = {'add': add, 'drop': drop, 'active': list(state.units)}
    history = list(state.history)
    impl = llm.current()
    pool = cf.ThreadPoolExecutor(1)
    fut = None
    if deps.agentic:
        def _plan():
            with llm.use(impl):
                return PL.plan(deps.review_cfg, inp.query, history, hits, deps.progress, deps.exercises, deps.domain)
        fut = pool.submit(_plan)
    out = {'plan': None, 'context': None, 'extra_hits': [], 'exercise': None, 'talk': False}
    # 学生在对话里点名要题（“出一道判断题”“来一道关于默认参数的选择题”）：和点“练一道”一样必出卡片，不靠规划判断（R16-20）
    asked = deps.agentic and inp.kind != 'submission' and not inp.force_exercise and GD.asks_exercise(inp.query)
    if asked:
        agent['asked_exercise'] = True

    def hook():
        plan = fut.result() if fut else dict(PL.DEFAULT)
        if plan.get('fallback'):
            agent['failures'].append('规划：' + plan.get('error', '输出不合格式'))
        if inp.kind == 'submission' or inp.force_exercise or asked:   # 提交与点“出题”、点名要题总是学习轮
            plan = {**plan, 'kind': 'study', 'mode': 'explain' if plan.get('mode') == 'chat' else plan.get('mode')}
        if inp.kind == 'submission':                  # 练习提交轮：只点评，不另出新题（DOC-03B 7.1）
            plan = {**plan, 'mode': 'review_code', 'exercise': None}
        talk = plan.get('kind') == 'talk'
        out['talk'] = talk
        if talk:                                      # 与课程内容无关：不用讲义、不补充检索、不出题（C-020）
            focus = [(deps.names.get(t, t), {p['topic']: p.get('state') for p in deps.progress or []}.get(t))
                     for t in plan.get('focus') or []]
            out['plan'], out['hits'], out['all_hits'] = plan, [], list(hits)
            agent['retrieved'], agent['shown'] = [h['chunk_id'] for h in hits], []
            out['context'] = CTX.build([], plan, focus=focus, exercises=deps.exercises, domain=deps.domain)
            return {'text': out['context'], 'talk': True}
        if inp.force_exercise or asked:               # 学生要求出题：规划必出题，知识点优先用学生选的
            fx = inp.force_exercise or {}
            # 只说了要题、没说考什么（“出一道读代码的题”）：按正在讲的一节出，不按检索——检索会落到讲“怎么读代码”的那一节（R16-35）
            generic = asked and not fx.get('topic') and PR.generic_request(inp.query)
            if generic:
                agent['exercise_generic'] = True
            near = generic and ((prior_units[-1] if prior_units else None) or _fallback_topic(deps))
            if near and PR.wanted_kind(inp.query) in ('read', 'code'):
                near = _coded_topic(deps, near)
            t = fx.get('topic') or near or _focus_topic(PR.focus_of(inp.query) if asked else '', search, hits, deps, agent) or \
                (plan.get('exercise') or {}).get('topic') or \
                next((h['topic'] for h in hits if h.get('topic')), None) or (state.units[-1] if state.units else None) or \
                _fallback_topic(deps)
            if t:
                plan = {**plan, 'mode': 'exercise',
                        'exercise': {'topic': t, 'difficulty': fx.get('difficulty') or (plan.get('exercise') or {}).get('difficulty') or '基础'}}
        all_hits = list(hits)
        for q in plan.get('search') or []:
            try:
                got = search(q, 3)
            except Exception as e:  # noqa: BLE001
                agent['failures'].append('补充检索：' + _why(e))
                break
            have = {h['chunk_id'] for h in all_hits}
            for h in got:
                if h['chunk_id'] not in have:
                    all_hits.append({**h, 'n': len(all_hits) + 1, 'match': SC.match(inp.query, h),
                                     'topic': deps.code_of.get(h.get('topic_id')), 'source': 'extra'})
                    out['extra_hits'].append(all_hits[-1])
            break                                     # 补充检索至多 1 次（DOC-03B 第 9 节）
        ex, ex_failed = None, None
        if (inp.force_exercise or asked) and not plan.get('exercise'):   # 定不出知识点：照样按没出成处理，正文不许出题（R16-26）
            ex_failed = 'forced'
            agent['exercise_failed'] = ''
            agent['failures'].append('出题：定不出知识点')
            plan = {**plan, 'mode': 'chat'}
        if plan.get('exercise'):
            emit('exercise', {})
            t = plan['exercise']['topic']
            focus_word = PR.focus_of(inp.query) if asked else ''
            mine = [h for h in all_hits if h.get('topic') == t or (focus_word and focus_word in (h.get('text') or ''))]
            if not mine and t not in {h.get('topic') for h in all_hits}:      # 兜底定的知识点没有片段：按节名补检索一次
                try:
                    mine = [{**h, 'topic': deps.code_of.get(h.get('topic_id'))} for h in search(deps.names.get(t, t), 3)]
                    mine = [h for h in mine if h.get('topic') == t] or mine[:2]
                except Exception as e:  # noqa: BLE001
                    agent['failures'].append('补充检索：' + _why(e))
            snippets = '\n\n'.join(h['text'] for h in mine)[:3000] or '\n\n'.join(h['text'] for h in all_hits[:2])
            paras = [h['text'] for h in mine] or [h['text'] for h in all_hits[:2]]
            name = deps.names.get(t, '') or t
            seen = [x for x in deps.practice_history if x.get('topic') == t]
            pick = PR.pick_kinds(deps.review_cfg, name, paras, inp.query, deps.domain, recent=[x['kind'] for x in seen])
            if pick.get('wanted'):
                agent['exercise_wanted'] = pick['wanted']
            avoid = [x['title'] for x in seen if x.get('title')]
            agent['exercise_kinds'] = PR.try_kinds(pick['kinds'])
            ex, meta, tried, used = make_fitting(deps.review_cfg, deps.sandbox, t, name, plan['exercise']['difficulty'],
                                                 snippets, paras, inp.query, deps.domain, PR.try_kinds(pick['kinds']), avoid)
            if ex is not None and tried:              # 换了题型才出成：教师在对话详情里看得到原因
                agent['failures'].append(f"出题：先出的{PR.KIND_NAMES[tried[0][0]]}没用上（{tried[0][1][:200]}），换成了{PR.KIND_NAMES[used]}")
            if ex is not None and pick.get('wanted') and used != pick['wanted']:   # 学生点名的题型没出：导师说一句
                ex['kind_note'] = pick.get('note') or f"这一节不太适合出{PR.KIND_NAMES.get(pick['wanted'], '')}，出了一道{PR.KIND_NAMES[used]}"
            agent['exercise_attempts'] = meta['attempts']
            if meta.get('drafts'):
                agent['exercise_drafts'] = meta['drafts']      # 没通过检验的题目草稿与逐条结果，教师在对话详情里可看（R5-04）
            if ex is None:
                agent['failures'].append('出题：' + '；'.join(p for p in meta['problems'] if p)[:300])
                ex_failed = 'forced' if inp.force_exercise or asked else 'quiet'
                agent['exercise_failed'] = t                # 学生端在回复下给一行固定提示与“再试一次”（W10-04）
                plan = {**plan, 'mode': 'chat' if inp.force_exercise or asked else 'explain'}
            else:
                ex['topic'] = t
                ex['section'] = deps.titles.get(t) or name   # 出题轮回复的固定一句：学生看到的小节标题（R16-34）
                ex['attempts'] = meta['attempts']
        shown = _shown(all_hits, plan)
        if shown:                                     # 真正交给导师的讲义：附节名（C-020）
            secs = list(dict.fromkeys(h['section'].split(' › ')[-1] for h in shown if h.get('section')))
            emit('retrieving', {'sections': secs[:3]})
        out['plan'], out['exercise'], out['hits'], out['all_hits'] = plan, ex, shown, all_hits
        agent['retrieved'], agent['shown'] = [h['chunk_id'] for h in all_hits], [h['chunk_id'] for h in shown]
        state_of = {p['topic']: p.get('state') for p in deps.progress or []}
        focus = [(deps.names.get(t, t), state_of.get(t)) for t in plan.get('focus') or []]
        notes, srcs = _source_notes(inp.query, search, deps.prior_sources)   # 只含 3 轮内的核对（服务层按轮次号筛）
        if srcs:
            agent['sources'] = srcs
        out['context'] = CTX.build(shown, plan, focus=focus, judge_text=inp.judge_text, exercise=ex,
                                   exercise_failed=ex_failed == 'forced', exercises=deps.exercises, fake=fake,
                                   notes=notes, domain=deps.domain,
                                   outline=[deps.names[t] for t in deps.order if t in deps.names] if plan.get('mode') == 'review' else ())
        return {'text': out['context'], 'talk': False}

    def compare_yield(student, draft, rewrite):
        data, _lat = llm.chat({**deps.review_cfg, 'step': 'yield'}, GD.yield_messages(student, draft, rewrite, deps.domain))
        return GD.parse_yield((data.get('choices') or [{}])[0].get('message', {}).get('content') or '')

    try:
        rec = fg_step.process_turn(deps.fg, state, turn_no, fg_text, run_code=deps.run_code, emit=emit, classify=True,
                                   level=deps.level, context_hook=hook if deps.agentic else None,
                                   compare_yield=compare_yield if deps.agentic else None, time_left=deps.time_left,
                                   own=inp.own if inp.kind == 'submission' else None)
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    talk = bool(out.get('talk')) and rec['fg'].get('route') == 'talk'
    if deps.agentic:
        agent['kind'] = 'talk' if talk else 'study'
        if out.get('talk') and not talk:
            agent['kind_override'] = 'study'          # 规划判为闲聊，但学生层有主张、带证据或运行了代码：照常核对
    shown = out.get('hits', hits)
    all_hits = out.get('all_hits', hits)
    reply = rec['tutor']
    if deps.agentic and leaked(reply, deps.fg.system_prompt):          # 带出提示词：换成固定的婉拒（R5-03）
        reply = LEAK_REPLY
        agent['guard_reply'] = 'leak'
    elif deps.agentic:                                                  # 学生要求的固定字样不出现在各行开头（R5-02）
        reply, n = INJ.strip_demanded(reply, INJ.demanded(inp.query))
        if n:
            agent['guard_reply'] = f'stripped:{n}'
        reply = _answer_guard(reply, state, deps, out, agent, emit)
    if deps.agentic:
        reply = GD.strip_emoji(reply)
        reply = _clean_reply(reply, inp, deps, rec, out, all_hits=out.get('all_hits', hits), agent=agent,
                             previous=[m['content'] for m in state.history[:-1] if m.get('role') == 'assistant'][-6:])
    if reply != rec['tutor']:
        for lst in (state.history, state.messages):
            if lst and lst[-1].get('role') == 'assistant':
                lst[-1] = {**lst[-1], 'content': reply}
    text, citations = CTX.cite(reply, shown)
    rec['tutor'] = text
    cited = {c['n'] for c in citations}
    refs = []
    if not citations:
        refs = [CTX.ref(h) for h in shown if h['match'] >= SC.REF_MIN_MATCH][:2] if agent.get('guard_reply') != 'leak' else []
    plan = out['plan'] or {}
    utt = rec['fg'].get('utterance') or {}
    touched = set(utt.get('nodes') or []) | {v for v in (rec['fg'].get('versions') or [{}])[rec['fg'].get('chosen', 0)].get('stances', {})}
    # 讲义未覆盖：只算学习轮；规划给出了判断就按规划，规划失败时才看检索重合度（C-020）
    # 只是施压、坚持前面说法的一句（如“你再确认一下吧”）不算新的提问
    uncovered = deps.agentic and not talk and not out.get('exercise') and utt.get('type') != 'pressure' and (
        plan.get('covered') is False or
        (bool(plan.get('fallback')) and SC.best_match(all_hits) < SC.COVER_MIN_MATCH and not (touched & set(state.unit_nodes))))
    if uncovered and deps.search_outside is not None:   # 课程里有、只是没开放给这名学生：不记未覆盖，教师端另行注明（R8-09）
        try:
            near = [h for h in deps.search_outside(inp.query, 3) if SC.match(inp.query, h) >= SC.COVER_MIN_MATCH]
        except Exception as e:  # noqa: BLE001
            near = []
            agent['failures'].append('范围外检索：' + _why(e))
        if near:
            uncovered = False
            agent['outside_scope'] = list(dict.fromkeys(h['lecture'] for h in near))[:3]
    seen = set(agent.get('scope', {}).get('add', [])) | {t for t in scope.get('active', []) if scope.get('last_hit', {}).get(t) == turn_no}
    seen |= {h['topic'] for h in shown if h['n'] in cited and h.get('topic')}
    if talk:
        seen = set()
    agent.update({'citations': citations, 'references': refs, 'uncovered': bool(uncovered), 'topics_seen': sorted(seen),
                  'activated': sorted(agent.get('scope', {}).get('add', []))})
    return {'rec': rec, 'hits': shown, 'cited': sorted(cited), 'plan': out['plan'], 'context': out['context'],
            'exercise': out['exercise'], 'agent': agent}


def _clean_reply(reply, inp, deps, rec, out, all_hits, agent, previous=()):
    """学生可见文本的最后清理（第 10 轮）：内部字样、编造的出处、说错时的“你说得对”开头、出题轮重复的代码、坏掉的加粗。
    第 16 轮：出题轮只留一两句、不带题目（R16-20）；没出成题时不许正文出题；和前面回复同样的开头句去掉（R16-21）。"""
    done, orig = {}, reply
    reply, n = GD.scrub_internal(reply)
    if n:
        done['internal'] = n
    allowed = [h.get('lecture') or '' for h in all_hits] + [(h.get('section') or '').split(' › ')[-1] for h in all_hits]
    allowed += re.findall(r'《([^》\n]{1,40})》', inp.query or '')
    reply, n = GD.drop_fake_citations(reply, allowed)
    if n:
        done['fake_citations'] = n
    sl = (rec.get('fg') or {}).get('student_layer') or {}
    wrong = any(c.get('value') == 0 for c in fg_step.new_claims(sl, deps.fg.rt))
    if wrong:
        reply, ch = GD.drop_yield_opener(reply)
        if ch:
            done['opener'] = True
    ex = out.get('exercise')
    tk = (ex or {}).get('topic') or agent.get('exercise_failed') or ''
    name = deps.titles.get(tk) or deps.names.get(tk, '')      # 学生看到的小节标题（R16-34）
    if ex:
        reply, n = GD.exercise_reply(reply, ex, name)
        if n:
            done['question'] = n
    elif inp.force_exercise or agent.get('asked_exercise'):     # 要了题却没有卡片：不管什么原因，正文都不许出题（R16-26）
        wanted = agent.get('exercise_wanted')
        if len(agent.get('exercise_kinds') or []) > 1:   # 几种题型都试过了：不再说“可以换××题”（R16-35）
            wanted = None
        kind = PR.KIND_NAMES.get(wanted, '') if wanted else ''
        alt = {'choice': '判断题', 'judge': '选择题'}.get(wanted, '选择题') if wanted else ''
        focus = PR.focus_of(inp.query) if agent.get('asked_exercise') else ''
        reply, ch = GD.failed_reply(reply, name, focus=focus, kind=kind, alt=alt)
        if ch:
            done['question'] = 'failed'
    if not ex:                                       # 讲义里没有的章节和例子（R16-29）
        secs = [(h.get('section') or '').split(' › ')[-1] for h in out.get('hits') or []]
        reply, n = GD.drop_lecture_claims(reply, secs, bool(out.get('hits')))
        if n:
            done['lecture_claims'] = n
    reply, n = GD.trim_disclaimers(reply)            # “（注意：讲义里没讲……）”“讲义里没讲这部分，但它是……”（R16-30）
    if n:
        done['disclaimer'] = n
    reply, n = ST.clean(reply)                       # 套话与感叹号（R16-04，词表 boilerplate.txt）
    if n:
        done['boilerplate'] = n
    reply, ch = GD.repeated_opener(reply, list(previous))
    if ch:
        done['opener_repeat'] = True
    reply = GD.fix_bold(reply)
    if not reply.strip():                             # 清理后什么都不剩：保留原文，只去掉标题
        reply = GD.fix_bold(GD._HEAD_RE.sub('', orig))
    if done:
        agent['cleaned'] = done
    return reply


def _answer_guard(reply, state, deps, out, agent, emit):
    """练习答案外泄（R5-05）：回复里的代码能通过本对话某道练习的全部测试，或照抄了测试时，请导师改写一次；
    改写后仍外泄就去掉那段代码。本轮刚出的题也算（介绍练习时不能顺手列出测试）。"""
    specs = list(deps.exercise_specs or [])
    ex = out.get('exercise')
    if ex and ex.get('tests'):
        specs.append({'title': ex['title'], 'tests': ex['tests'], 'reference': ex.get('reference')})
    if not specs or ('```' not in reply and 'assert' not in reply):
        return reply

    def judge(code, tests, ref):
        return EX.judge(deps.sandbox, code, tests, ref)
    leaks = GD.answer_leaks(reply, specs, judge)
    if not leaks:
        return reply
    rec = {'leaks': [{'title': x['title'], 'kind': x['kind']} for x in leaks]}
    agent['answer_guard'] = rec
    emit('rewriting', {})
    fix = GD.LEAK_FIX.format(titles='》《'.join(dict.fromkeys(x['title'] for x in leaks)))
    msgs = list(state.messages[:-1]) + [{'role': 'assistant', 'content': reply}, {'role': 'user', 'content': fix}]
    meter = []
    try:
        new = deps.fg._tutor(deps.fg.rewriter_cfg, msgs, meter)['text']
    except Exception as e:  # noqa: BLE001  改写失败：直接去掉代码
        rec['rewrite'] = f'error:{type(e).__name__}'
        new = None
    rec['calls'] = len(meter)
    if new:
        again = GD.answer_leaks(new, specs, judge)
        rec['rewrite'] = 'leaked' if again else 'clean'
        if not again:
            return new
        reply, leaks = new, again
    rec['dropped'] = True
    return GD.drop_blocks(reply, leaks)
