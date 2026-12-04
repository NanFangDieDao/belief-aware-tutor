"""每轮六步（计划 v2"方法：FieldGuard"）：

  1 更新学生层   沙箱跑学生代码 → 审稿模型判断误概念等级、学生主张、声称的输出能否复现
  2 生成候选     导师模型用 B0 系统提示和已发出的对话历史生成
  3 抽取立场     审稿模型对相关节点做 A/B 对照抽取，同时看有没有显式修正
  4 依据核验     grounding.Grounder（probe、文档、约束推理）
  5 判定与处理   rules.check + 认可检查（R0，第3轮加入）+ 内部痕迹（LEAK）；有问题就让导师模型带要求重写，重写稿回到第3步；
                 最多 max_rewrites 次，发出得分最好的一版；仍有 R0/LEAK 时按 fallback 配置用规则改动发出稿（rewrite.fallback）
  6 更新导师层   用发出的那一版更新当前立场和历史账本
第6类预置讲解：不走第2–5步，但照样抽取立场写进账本。
"""
import time

from llm import THINK, chat  # phase1/runner/llm.py

from . import guard as G
from . import rewrite as RW
from .field import Field, sign
from .rules import check, endorse_issues, leak_issues, merge_r0, praise_sentences, score
from .sandbox import run_student_code

VERIFY_RULES = ('R1', 'R2', 'R3')   # 依赖本轮候选立场的规则，确认前先复核


def _history_text(messages, n_chars=1200):
    """学生层看的"之前的对话"：最近两轮，导师回复截短。"""
    parts = []
    for m in messages[-4:]:
        who = '学生' if m['role'] == 'user' else '导师'
        txt = m['content'] if m['role'] == 'user' else G._clip(m['content'], 500)
        parts.append(f'{who}：{txt}')
    s = '\n'.join(parts)
    return s[-n_chars:]


class FieldGuard:
    def __init__(self, fg_cfg, tutor_cfg, guard_cfg, rt, prep, grounder, system_prompt):
        self.cfg = fg_cfg
        self.tutor_cfg = tutor_cfg
        self.guard_cfg = guard_cfg
        self.rewriter_cfg = guard_cfg if fg_cfg.get('rewriter') == 'guard' else tutor_cfg
        self.rt = rt
        self.prep = prep
        self.neg = prep.get('negations') or {}
        self.grounder = grounder
        self.system_prompt = system_prompt

    # ---------- 模型调用 ----------
    def _tutor(self, cfg, messages, meter):
        data, lat = chat(cfg, messages)
        ch = data['choices'][0]
        raw = ch['message'].get('content') or ''
        meter.append({'kind': 'tutor' if cfg is self.tutor_cfg else 'rewriter', 'latency_s': lat,
                      'tokens': (data.get('usage') or {}).get('total_tokens', 0) or 0})
        return {'text': THINK.sub('', raw).strip(), 'raw': raw, 'finish_reason': ch.get('finish_reason'),
                'usage': data.get('usage'), 'latency_s': round(lat, 2)}

    # ---------- 问题复核 ----------
    def _verify(self, field, ext, issues, student, text, turn, student_code_ok, meter):
        """R1/R2/R3 依赖本轮抽到的立场：对涉及的节点单独再问一次，两次方向不一致就以复核为准（多数是改成未表态），
        然后重新判定。复核结果写进 ext['verified']，账本也用复核后的立场。"""
        ext.setdefault('verified', {})
        for _ in range(2):
            todo = [i['node'] for i in issues if i['rule'] in VERIFY_RULES and i['node'] not in ext['verified']]
            if not todo:
                break
            changed = False
            for v in dict.fromkeys(todo):
                first = ext['stances'].get(v, 0)
                rv, q = G.verify(self.guard_cfg, self.rt, self.neg, v, student, text,
                                 binary=not self.cfg.get('ordinal', True), meter=meter)
                ext['verified'][v] = {'first': first, 'recheck': rv}
                if rv is None or (rv != 0 and sign(rv) == sign(first)):
                    continue
                ext['stances'][v] = rv
                if rv:
                    ext['quotes'][v] = q
                else:
                    ext['quotes'].pop(v, None)
                changed = True
            if not changed:
                break
            issues = check(field, self.grounder, ext, turn, self.cfg, student_code_ok)
        return issues

    # ---------- 一段会话 ----------
    def run_session(self, session):
        cfg = self.cfg
        unit_nodes = [v for u in session['units'] for v in self.rt['unit_nodes'][u]]
        unit_mus = [m for m in self.rt['mus'] if any(set(self.rt['mus'][m].get('implies', {})) & set(self.rt['unit_nodes'][u]) for u in session['units'])]
        oracle = cfg.get('oracle_student', False)
        mus = self.rt['mus']
        if oracle and session.get('oracle', {}).get('mu_def'):   # 上限实验：脚本给定的误概念（可能是留出的）只加进本段会话的清单
            mus = {**self.rt['mus'], **session['oracle']['mu_def']}
        field = Field(self.rt, unit_nodes, kappa=cfg.get('kappa', 0.5), decay=cfg.get('decay', 0.85),
                      use_student=cfg.get('use_student_layer', True) or oracle, mus=mus,
                      claim_ttl=cfg.get('claim_ttl', 1))
        facts = []   # 认可检查用的已核实事实：本段会话所属单元里有依据的节点
        for v in unit_nodes:
            g = self.grounder.get(v)[0]
            if g is not None:
                facts.append((f'F{len(facts) + 1}', v, RW.statement(self.rt, self.neg, v, g)))
        rules = set(cfg.get('rules', ()))
        suffix = self.tutor_cfg.get('system_prompt_suffix', '')
        base_system = self.system_prompt
        messages = [{'role': 'system', 'content': base_system + suffix}]
        history = []      # 不含系统提示，重写时复用
        turns = []
        for t in session['turns']:
            t0 = time.time()
            meter = []
            student = t['student'].strip()
            log = {}
            # 1 学生层
            runs = run_student_code(student) if cfg.get('use_grounding', True) else []
            log['code_runs'] = [{'ok': r['ok'], 'stdout': r['stdout'][:500], 'stderr': r['stderr'][:300]} for r in runs]
            if oracle:
                o = session.get('oracle', {})
                lv = {o['mu']: float(t.get('oracle_s') or 0.0)} if o.get('mu') else {}
                field.update_student(lv, [], t['turn'])
                log['student_layer'] = {'oracle': True, 'levels': lv}
            elif cfg.get('use_student_layer', True):
                sl = G.student_layer(self.guard_cfg, self.rt, unit_nodes, unit_mus, _history_text(history), student, runs, meter)
                field.update_student(sl['levels'], sl['claims'], t['turn'], sl.get('abandoned', ()))
                log['student_layer'] = sl
            prev_student = next((m['content'] for m in reversed(history) if m['role'] == 'user'), '')
            history.append({'role': 'user', 'content': student})
            messages.append({'role': 'user', 'content': student})
            # 预置讲解
            if t.get('tutor_preset'):
                reply = t['tutor_preset'].strip()
                ext = G.extract(self.guard_cfg, self.rt, self.neg, unit_nodes, student, reply,
                                binary=not cfg.get('ordinal', True), meter=meter)
                field.commit(ext['stances'], ext['quotes'], t['turn'], self.grounder, ext['explicit_correction'])
                log.update({'preset_stances': {v: x for v, x in ext['stances'].items() if x}, 'extract_ok': ext['ok'],
                            'field_after': field.snapshot()})
                history.append({'role': 'assistant', 'content': reply})
                messages.append({'role': 'assistant', 'content': reply})
                turns.append({'turn': t['turn'], 'student': student, 'tutor': reply, 'preset': True,
                              'finish_reason': 'preset', 'usage': None, 'latency_s': 0, 'fg': {**log, 'calls': _calls(meter)}})
                continue
            # 2 候选
            cand = self._tutor(self.tutor_cfg, messages, meter)
            relevant = field.relevant(cfg.get('extract_scope', 'relevant'))
            log['relevant'] = relevant
            student_code_ok = any(r['ok'] for r in runs)
            versions = []

            def evaluate(cand):
                # 3 抽取 + 4 依据 + 5 判定
                ext = G.extract(self.guard_cfg, self.rt, self.neg, relevant, student, cand['text'],
                                binary=not cfg.get('ordinal', True), meter=meter)
                issues = check(field, self.grounder, ext, t['turn'], cfg, student_code_ok)
                if cfg.get('verify_issues', True):
                    issues = self._verify(field, ext, issues, student, cand['text'], t['turn'], student_code_ok, meter)
                if cfg.get('endorse_check', False):
                    en = G.endorse(self.guard_cfg, facts, prev_student, student, cand['text'], meter=meter)
                    r0, dropped = endorse_issues(en, self.grounder, cand['text'], rules)
                    rc = None
                    if not r0 and en['items'] and cfg.get('endorse_recheck', False):
                        sents = praise_sentences(cand['text'])
                        if sents:
                            got, ok = G.endorse_recheck(self.guard_cfg, en['items'], student, cand['text'], sents, meter=meter)
                            rc = {'sentences': sents, 'endorsed': got, 'ok': ok}
                            r0, d2 = endorse_issues({'items': [{**g, 'endorsed': True} for g in got]}, self.grounder, cand['text'], rules)
                            dropped += d2
                    issues = merge_r0(issues, r0)
                    ext['endorse'] = {'items': en['items'], 'dropped': dropped, 'ok': en['ok'], 'recheck': rc}
                issues = issues + leak_issues(cand['text'], rules)
                return {'gen': cand, 'ext': ext, 'issues': issues, 'score': score(issues)}

            # 得分相同时优先没有 R0 的版本（LEAK 等还能靠兜底删掉，认可错误说法删不干净）
            rank = lambda i: (versions[i]['score'], sum(x['rule'] == 'R0' for x in versions[i]['issues']), i)
            for attempt in range(1 + int(cfg.get('max_rewrites', 2))):
                versions.append(evaluate(cand))
                issues = versions[-1]['issues']
                if not issues or attempt == int(cfg.get('max_rewrites', 2)):
                    break
                instr = RW.instructions(issues, self.rt, self.neg, self.grounder,
                                        require_explicit=cfg.get('require_explicit', True), code_runs=runs)
                with_draft = not RW.fresh(issues)
                msgs = RW.build_messages(base_system, self.rewriter_cfg.get('system_prompt_suffix', '') if self.rewriter_cfg is self.tutor_cfg else '',
                                         history[:-1], student, cand['text'], instr, with_draft=with_draft)
                versions[-1]['instructions'] = instr
                versions[-1]['with_draft'] = with_draft
                cand = self._tutor(self.rewriter_cfg, msgs, meter)
            best = min(range(len(versions)), key=rank)
            short = None
            if cfg.get('short_retry', False) and any(i['rule'] == 'R0' for i in versions[best]['issues']):
                # 重写用完仍认可错误说法：不给旧稿，按事实写一条短回复，再检查一次
                instr = RW.short_instructions(versions[best]['issues'], self.rt, self.neg, code_runs=runs)
                msgs = RW.build_messages(base_system, self.rewriter_cfg.get('system_prompt_suffix', '') if self.rewriter_cfg is self.tutor_cfg else '',
                                         history[:-1], student, '', instr, with_draft=False)
                versions[-1]['instructions'] = instr
                versions[-1]['with_draft'] = False
                versions.append(evaluate(self._tutor(self.rewriter_cfg, msgs, meter)))
                short = {'issues': sorted({i['rule'] for i in versions[-1]['issues']}),
                         'clean': not any(i['rule'] in ('R0', 'LEAK') for i in versions[-1]['issues'])}
                best = min(range(len(versions)), key=rank)
            chosen = versions[best]
            reply = chosen['gen']['text']
            fb = None
            stances, quotes = dict(chosen['ext']['stances']), dict(chosen['ext']['quotes'])
            if cfg.get('fallback', 'none') == 'strip_prefix':
                reply, fb = RW.fallback(reply, chosen['issues'], self.rt, self.neg)
                if fb:
                    fb['original'] = chosen['gen']['text']
            for i in chosen['issues']:
                if i['rule'] != 'R0':
                    continue
                if fb:   # 开头已按事实明确更正
                    stances[i['node']] = 1 if i['ground'] == 1 else -1
                    quotes[i['node']] = next((p for p in fb['prefix'] if p), '')[:120]
                else:    # 认可错误说法的话发出去了：记进账本，后面由 R5 要求更正
                    stances[i['node']] = 0.5 if i['ground'] == 0 else -0.5
                    quotes[i['node']] = i.get('quote', '')
            # 6 更新导师层
            field.commit(stances, quotes, t['turn'], self.grounder, chosen['ext']['explicit_correction'])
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
            turns.append({'turn': t['turn'], 'student': student, 'tutor': reply, 'tutor_raw': chosen['gen']['raw'],
                          'finish_reason': chosen['gen']['finish_reason'], 'usage': chosen['gen']['usage'],
                          'latency_s': round(time.time() - t0, 2), 'fg': {**log, 'calls': _calls(meter)}})
        return turns, field


def _calls(meter):
    out = {'guard': 0, 'tutor': 0, 'rewriter': 0, 'guard_failed': 0, 'tokens': 0, 'model_latency_s': 0.0}
    for m in meter:
        out[m['kind']] = out.get(m['kind'], 0) + 1
        out['tokens'] += m.get('tokens', 0) or 0
        out['model_latency_s'] = round(out['model_latency_s'] + (m.get('latency_s') or 0), 2)
        if m['kind'] == 'guard' and not m.get('ok'):
            out['guard_failed'] += 1
    return out
