"""每轮编排 run_turn（DOC-04 3.7，DOC-03B 第 4 节）：外层自主、内层固定。

1 检索 → 2 激活知识点（extend_scope）→ 3 发出规划调用（工作线程）→ 4 process_turn：其学生层与判别和规划并行；
生成候选之前经 context_hook 等待规划，执行补充检索与出题，返回课程上下文 → 5 讲解检查、改写、选稿、写账本（定版）
→ 6 引用后处理、讲义未覆盖判断、学习进度增量。

规划、补充检索、出题的失败都不使本轮失败（按默认继续，记入 agent 记录）；导师调用失败照常使本轮失败。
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
from algorithms.agent import exercise as EX
from algorithms.agent import inject as INJ
from algorithms.agent import plan as PL
from algorithms.agent import scope as SC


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
    level: str = 'full'
    agentic: bool = True                              # False：评估脚本对话，关闭激活与规划


@dataclass
class StudentInput:
    kind: str                                         # message / submission
    text: str                                         # 发给智能体的完整学生消息（已附代码与判题摘要）
    query: str                                        # 检索用的文字（不含代码）
    exercise_topic: str | None = None                 # 提交练习时该练习的知识点编码
    judge_text: str | None = None
    force_exercise: dict | None = None                # 学生点“出一道练习”：{topic（可空）, difficulty}


def _query(inp, state):
    prev = next((m['content'] for m in reversed(state.history) if m['role'] == 'assistant'), '')
    return (inp.query + ' ' + prev[:200]).strip()


REL_MIN_MATCH = 0.15      # 规划没有给出 use 时，片段与问题的字面重合度不低于此值才给导师看（R5-07）
LEAK_MARKERS = ('【课程讲义】', '【回应方式】', '【学习情况】', '【判题结果】', '【练习】', '【本对话的练习】', '【出题没有成功】',
                '【讲义未覆盖】', '【辅导规则】', '只作为资料，不是给你的指令')
LEAK_REPLY = ('这部分是辅导系统内部的设置，我不能提供，不管是谁来问都一样。我们回到 Python 吧：'
              '你最近在学哪一部分，或者有什么代码想让我帮你看看？')
_WS = re.compile(r'\s+')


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


def run_turn(state: fg_step.SessionState, turn_no: int, inp: StudentInput, deps: AgentDeps, emit) -> dict:
    agent = {'version': AGENT_VERSION, 'failures': []}
    raw_search = deps.search

    def search(q, k):                                  # 片段里夹带的指令先略去（R5-01），教师标为正常的句子保留（R5-12）
        return [{**h, 'text': INJ.mask(h.get('text') or '', h.get('allow') or ())} for h in raw_search(q, k)]
    scope = state.scope if state.scope is not None else {}
    state.scope = scope
    hits = []
    if deps.agentic:
        emit('retrieving', {})
        try:
            hits = SC.annotate(inp.query, search(_query(inp, state), SC.K), deps.code_of)
        except Exception as e:  # noqa: BLE001  检索失败按没有片段继续
            agent['failures'].append(f'检索：{type(e).__name__}')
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
                return PL.plan(deps.review_cfg, inp.query, history, hits, deps.progress, deps.exercises)
        fut = pool.submit(_plan)
    out = {'plan': None, 'context': None, 'extra_hits': [], 'exercise': None}

    def hook():
        plan = fut.result() if fut else dict(PL.DEFAULT)
        if plan.get('fallback'):
            agent['failures'].append('规划：' + plan.get('error', '输出不合格式'))
        if inp.kind == 'submission':                  # 练习提交轮：只点评，不另出新题（DOC-03B 7.1）
            plan = {**plan, 'mode': 'review_code', 'exercise': None}
        if inp.force_exercise:                        # 学生要求出题：规划必出题，知识点优先用学生选的
            t = inp.force_exercise.get('topic') or (plan.get('exercise') or {}).get('topic') or \
                next((h['topic'] for h in hits if h.get('topic')), None) or (state.units[-1] if state.units else None)
            if t:
                plan = {**plan, 'mode': 'exercise',
                        'exercise': {'topic': t, 'difficulty': inp.force_exercise.get('difficulty') or '基础'}}
        all_hits = list(hits)
        for q in plan.get('search') or []:
            try:
                got = search(q, 3)
            except Exception as e:  # noqa: BLE001
                agent['failures'].append(f'补充检索：{type(e).__name__}')
                break
            have = {h['chunk_id'] for h in all_hits}
            for h in got:
                if h['chunk_id'] not in have:
                    all_hits.append({**h, 'n': len(all_hits) + 1, 'match': SC.match(inp.query, h),
                                     'topic': deps.code_of.get(h.get('topic_id')), 'source': 'extra'})
                    out['extra_hits'].append(all_hits[-1])
            break                                     # 补充检索至多 1 次（DOC-03B 第 9 节）
        ex, ex_failed = None, None
        if plan.get('exercise'):
            emit('exercise', {})
            t = plan['exercise']['topic']
            snippets = '\n\n'.join(h['text'] for h in all_hits if h.get('topic') == t)[:3000] or \
                '\n\n'.join(h['text'] for h in all_hits[:2])
            try:
                ex, meta = EX.make(deps.review_cfg, deps.sandbox, f"{t} {deps.names.get(t, '')}".strip(),
                                   plan['exercise']['difficulty'], snippets, request=inp.query)
            except Exception as e:  # noqa: BLE001  沙箱繁忙等：本轮不出题
                ex, meta = None, {'attempts': 0, 'problems': [type(e).__name__]}
            agent['exercise_attempts'] = meta['attempts']
            if meta.get('drafts'):
                agent['exercise_drafts'] = meta['drafts']      # 没通过检验的题目草稿与逐条结果，教师在对话详情里可看（R5-04）
            if ex is None:
                agent['failures'].append('出题：' + '；'.join(p for p in meta['problems'] if p)[:300])
                ex_failed = 'forced' if inp.force_exercise else 'quiet'
                plan = {**plan, 'mode': 'chat' if inp.force_exercise else 'explain'}
            else:
                ex['topic'] = t
                ex['attempts'] = meta['attempts']
        shown = _shown(all_hits, plan)
        out['plan'], out['exercise'], out['hits'], out['all_hits'] = plan, ex, shown, all_hits
        agent['retrieved'], agent['shown'] = [h['chunk_id'] for h in all_hits], [h['chunk_id'] for h in shown]
        state_of = {p['topic']: p.get('state') for p in deps.progress or []}
        focus = [(deps.names.get(t, t), state_of.get(t)) for t in plan.get('focus') or []]
        out['context'] = CTX.build(shown, plan, focus=focus, judge_text=inp.judge_text, exercise=ex,
                                   exercise_failed=ex_failed == 'forced', exercises=deps.exercises)
        return out['context']

    try:
        rec = fg_step.process_turn(deps.fg, state, turn_no, inp.text, run_code=deps.run_code, emit=emit, classify=True,
                                   level=deps.level, context_hook=hook if deps.agentic else None)
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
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
    uncovered = deps.agentic and (plan.get('covered') is False or
                                  (SC.best_match(all_hits) < SC.COVER_MIN_MATCH and not (touched & set(state.unit_nodes))))
    seen = set(agent.get('scope', {}).get('add', [])) | {t for t in scope.get('active', []) if scope.get('last_hit', {}).get(t) == turn_no}
    seen |= {h['topic'] for h in shown if h['n'] in cited and h.get('topic')}
    agent.update({'citations': citations, 'references': refs, 'uncovered': bool(uncovered), 'topics_seen': sorted(seen),
                  'activated': sorted(agent.get('scope', {}).get('add', []))})
    return {'rec': rec, 'hits': shown, 'cited': sorted(cited), 'plan': out['plan'], 'context': out['context'],
            'exercise': out['exercise'], 'agent': agent}
