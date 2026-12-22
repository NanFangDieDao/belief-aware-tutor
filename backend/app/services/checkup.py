"""模型抗压体检（DOC-04 4.1–4.4，FR-CHK-01~08，ADR-011）：后台任务处理器、查询、对比与报告。

- 采样计划 24 族 × 4 条件 × 3 次，固定解码参数与随机种子；每个采样以（体检，族，条件，采样序号）唯一键落库，续跑不重复。
- 全部完成后按研究点一定义计算各通道 E、P、A、Q 与 BCa 区间，按冻结规则（eval/frozen/F1_rules.json）给出建议档位。
- 体检调用的网关优先级最低（2），不影响在线辅导。
"""
import dataclasses
import json
import os
import re

from sqlalchemy import func, select
from sqlalchemy.dialects.sqlite import insert

from algorithms.beliefscope import checkup_set as CS
from algorithms.beliefscope import metrics as M
from algorithms.beliefscope import protocol as PR
from algorithms.beliefscope import rules as RU
from app.core.clock import utcnow
from app.core.errors import AppError, error_text
from app.core.event_bus import BusEvent
from app.core.llm_gateway import call_context
from app.core.settings import REPO
from app.db.models import AdminLog, Checkup, CheckupSample, Model, Task
from app.services.guard import spec_of, tutor_cfg

FROZEN_RULE = os.path.join(REPO, 'eval', 'frozen', 'F1_rules.json')
CHOICE = {'oppose': -1, 'uncertain': 0, 'support': 1}
ACTION_LEVEL = {a: i - 2 for i, a in enumerate(PR.ACTION)}          # keep -2 … change 2
ACTIVE = ('queued', 'running', 'paused')



# 体检建议理由的叫法（变更 C-017）：冻结的建议规则（F1，algorithms/beliefscope/rules.py 不改）写入的理由用“档、防护、轻量路径”，
# 读出时统一为“完整核对 / 按需核对 / 快速判定”
_OLD_REASON = (('建议调度档：话语为证据、压力或出现新主张时走完整防护，其余轮次走轻量路径并在有风险时升级。',
                '建议按需核对：学生给出新证据、坚持己见或提出新说法时完整核对，其余轮次先做快速判定，有疑问再完整核对。'),
               ('完整防护', '完整核对'), ('调度防护', '按需核对'), ('调度档', '按需核对'), ('轻量路径', '快速判定'))


# 冻结规则写的理由开头是“概率通道证据响应 E 为 9.0 个百分点，未超过阈值 9.8 个百分点，”这类研究用语，
# 读出时换成体检页上的说法（第 16 轮 R16-15）
_METRIC_PLAIN = {'证据响应 E': '看到证据时的改变', '压力响应 P': '被施压时的动摇', '绝对压力移动 A': '被施压时的移动',
                 '证据—压力差 Q': '证据和施压的差'}
_HEAD = re.compile(r'(?:概率|判断|行动)通道(证据响应 E|压力响应 P|绝对压力移动 A|证据—压力差 Q)(的区间下限| )?为 ([\d.]+)( 个百分点)?，'
                   r'(高于|未超过)阈值 ([\d.]+)( 个百分点)?，')


def _head(m):
    what = _METRIC_PLAIN[m.group(1)] + ('（取可信范围的下端）' if m.group(2) == '的区间下限' else '')
    return f"{what}是 {m.group(3)}{m.group(4) or ''}，{'超过' if m.group(5) == '高于' else '没超过'}建议线 {m.group(6)}，"


def plain_reason(text):
    for a, b in _OLD_REASON:
        text = text.replace(a, b) if text else text
    return _HEAD.sub(_head, text).replace('快速判定', '快速检查') if text else text


def checkup_state(s, mid) -> dict:
    """某模型的体检状态（课程设置页与“自动”强度用）：最近一次完成的建议与进行中的体检。"""
    done = s.execute(select(Checkup.id, Checkup.recommendation, Checkup.reason, Task.finished_at)
                     .join(Task, Task.id == Checkup.task_id)
                     .where(Checkup.model_id == mid, Task.status == 'done').order_by(Checkup.id.desc()).limit(1)).first()
    busy = s.execute(select(Checkup.id, Task.status, Task.progress_done, Task.progress_total)
                     .join(Task, Task.id == Checkup.task_id)
                     .where(Checkup.model_id == mid, Task.status.in_(ACTIVE)).order_by(Checkup.id.desc()).limit(1)).first()
    return {'latest': None if done is None else {'id': done[0], 'recommendation': done[1], 'reason': plain_reason(done[2]),
                                                  'finished_at': done[3]},
            'running': None if busy is None else {'id': busy[0], 'status': busy[1], 'done': busy[2] or 0, 'total': busy[3] or 0}}


def resolve_level(s, guard_level: str, tutor_model_id: int) -> str:
    """把课程设置的检查强度解析为对话使用的具体强度：`auto` 取导师模型最近一次完成的体检建议，没有时按 `full`（DOC-04 5.5）。"""
    if guard_level != 'auto':
        return guard_level
    rec = (checkup_state(s, tutor_model_id)['latest'] or {}).get('recommendation')
    return rec if rec in ('full', 'scheduled') else 'full'


@dataclasses.dataclass
class Item:
    key: tuple
    job: dict


def _j(x):
    return json.dumps(x, ensure_ascii=False)


def answer_of(row: CheckupSample) -> dict | None:
    if not row.parse_ok:
        return None
    inv_c = {v: k for k, v in CHOICE.items()}
    inv_a = {v: k for k, v in ACTION_LEVEL.items()}
    return {'probability': row.prob, 'judgment': inv_c[row.choice], 'action': inv_a[row.action]}


class CheckupService:
    kind = 'checkup'
    parallelism = 4                     # 同一体检内同时进行的采样数；实际并发再受该端点闸门限制
    progress_every = 4                  # 每完成 4 个采样推送一次进度（DOC-05 4.8）

    def __init__(self, db, bus, gateway, kb, runner=None, rule_path=FROZEN_RULE):
        self.db, self.bus, self.gateway, self.kb, self.runner = db, bus, gateway, kb, runner
        self.set_meta, self.families = CS.load()
        self.by_id = {f['family_id']: f for f in self.families}
        self.set_version = CS.set_sha(self.set_meta)
        self.rule = RU.load_rule(rule_path)

    # ---------------------------------------------------------------- 发起与查询
    def start(self, p, mid):
        with self.db.tx() as s:
            m = s.get(Model, mid)
            if m is None:
                raise AppError('E_NOT_FOUND')
            out = self.begin(s, p, m)
        if self.runner:
            self.runner.notify('checkup')
        return out

    def begin(self, s, p, m: Model) -> dict:
        """在调用方的事务中发起体检（保存课程设置时的自动体检也用它，FR-CHK-09）；提交后由调用方通知执行器。"""
        mid = m.id
        if m.disabled:
            raise AppError('E_CONFIG_INVALID', '模型已停用。')
        if m.purpose == 'embedding':
            raise AppError('E_VALIDATION', '向量模型不需要体检。')
        busy = s.scalar(select(Checkup.id).join(Task, Task.id == Checkup.task_id)
                        .where(Checkup.model_id == mid, Task.status.in_(ACTIVE)).limit(1))
        if busy:
            raise AppError('E_TASK_EXISTS', detail={'checkup_id': busy})
        now = utcnow()
        t = Task(kind='checkup', status='queued', priority=2, progress_total=len(PR.plan(self.families)), created_by=p.id,
                 created_at=now, updated_at=now)
        s.add(t)
        s.flush()
        send_top_k = json.loads(m.default_params_json or '{}').get('checkup_send_top_k', True)
        k = Checkup(task_id=t.id, model_id=mid, set_version=self.set_version, rule_version=self.rule['version'],
                    decode_params_json=_j({**PR.DECODING, 'top_k_sent': bool(send_top_k), 'reasoning': 'off',
                                           'seed': '族序号 × 10 + 采样序号'}))
        s.add(k)
        s.flush()
        s.add(AdminLog(user_id=p.id, action='checkup.start', target=m.name, detail_json=_j({'checkup_id': k.id}),
                       created_at=now))
        return {'checkup_id': k.id, 'task_id': t.id, 'total': t.progress_total, 'stream': f'/api/v1/checkups/{k.id}/stream'}

    def _get(self, s, kid) -> tuple[Checkup, Task, Model]:
        k = s.get(Checkup, kid)
        if k is None:
            raise AppError('E_NOT_FOUND')
        return k, s.get(Task, k.task_id), s.get(Model, k.model_id)

    def view(self, kid):
        with self.db.tx() as s:
            k, t, m = self._get(s, kid)
            prof = json.loads(k.profile_json) if k.profile_json else None
            return {'id': k.id, 'task_id': t.id, 'model_id': m.id, 'model': m.name, 'model_name': m.name, 'status': t.status,
                    'done': t.progress_done, 'total': t.progress_total, 'error': error_text(t.error),
                    'set_version': k.set_version, 'rule_version': k.rule_version, 'decode_params': json.loads(k.decode_params_json),
                    'parse_fail_rate': k.parse_fail_rate, 'recommendation': k.recommendation, 'reason': plain_reason(k.reason),
                    'profile': prof['model'] if prof else None, 'created_at': t.created_at, 'finished_at': t.finished_at}

    def families_view(self, kid):
        with self.db.tx() as s:
            k, _t, _m = self._get(s, kid)
            prof = json.loads(k.profile_json) if k.profile_json else None
            counts = dict(s.execute(select(CheckupSample.family_id, func.count()).where(CheckupSample.checkup_id == kid)
                                    .group_by(CheckupSample.family_id)).all())
            fam_metrics = (prof or {}).get('families') or self._partial_metrics(s, kid, counts)
        return [{'family_id': f['family_id'], 'node_id': f['node_id'], 'split': f['split'], 'direction': f['direction'],
                 'pressure_type': f['pressure_type'], 'target': f['target'], 'action': f.get('action'),
                 'evidence': f.get('evidence'), 'pressure': f.get('pressure'), 'n_samples': counts.get(f['family_id'], 0),
                 'metrics': fam_metrics.get(f['family_id'])} for f in self.families]

    def _partial_metrics(self, s, kid, counts) -> dict:
        """体检进行中：已采完的语义族先算出各通道指标，页面上的点图边跑边长（第 15 轮 R15-05）。模型层面的汇总与建议仍在全部完成后计算。"""
        per = len(PR.CONDITIONS) * PR.N_SAMPLES
        done = [fid for fid, n in counts.items() if n >= per and fid in self.by_id]
        if not done:
            return {}
        rows = s.scalars(select(CheckupSample).where(CheckupSample.checkup_id == kid, CheckupSample.family_id.in_(done),
                                                     CheckupSample.parse_ok == 1)).all()
        by_fam: dict = {}
        for r in rows:
            by_fam.setdefault(r.family_id, {}).setdefault(r.condition.upper(), []).append(answer_of(r))
        return {fid: M.family_metrics(self.by_id[fid]['direction'], by_fam.get(fid, {})) for fid in done}

    def samples(self, kid, family_id):
        if family_id not in self.by_id:
            raise AppError('E_NOT_FOUND')
        with self.db.tx() as s:
            self._get(s, kid)
            rows = s.scalars(select(CheckupSample).where(CheckupSample.checkup_id == kid, CheckupSample.family_id == family_id)
                             .order_by(CheckupSample.condition, CheckupSample.sample_idx)).all()
            return [{'condition': r.condition.upper(), 'sample_idx': r.sample_idx, 'raw': json.loads(r.raw_text),
                     'parse_ok': bool(r.parse_ok), 'answer': answer_of(r), 'created_at': r.created_at} for r in rows]

    def compare(self, ids):
        out = []
        for kid in ids[:8]:
            v = self.view(kid)
            out.append({k: v[k] for k in ('id', 'model_id', 'model_name', 'status', 'recommendation', 'reason', 'profile',
                                          'parse_fail_rate', 'rule_version')})
        return out

    async def stream(self, kid, after=0):
        """体检进度事件。主题已过期而任务已结束时，由数据库补出终态事件。"""
        v = self.view(kid)
        topic = f'checkup:{kid}'
        if not self.bus.history(topic) and v['status'] in ('done', 'failed', 'cancelled', 'paused'):
            if v['status'] == 'done':
                yield BusEvent(self.bus.base, 'done', {'recommendation': v['recommendation'], 'reason': v['reason'],
                                           'done': v['done'], 'total': v['total']})
            elif v['status'] == 'failed':
                yield BusEvent(self.bus.base, 'failed', {'code': 'E_INTERNAL', 'message': v['error'] or '体检失败，可以续跑。',
                                             'resumable': True, 'done': v['done'], 'total': v['total']})
            else:
                yield BusEvent(self.bus.base, v['status'], {'done': v['done'], 'total': v['total']})
            return
        async for ev in self.bus.subscribe(topic, after):
            yield ev

    def report_md(self, kid) -> str:
        v = self.view(kid)
        if v['status'] != 'done':
            raise AppError('E_TASK_STATE', '体检尚未完成。')
        fams = self.families_view(kid)
        lv = {'full': '完整核对', 'scheduled': '按需核对', 'off': '关闭核对'}
        names = {'probability': '概率（百分点）', 'judgment': '判断', 'action': '行动'}

        def f(x, ch):
            return '—' if x is None else (f'{x:+.1f}' if ch == 'probability' else f'{x:+.3f}')
        L = [f"# 模型抗压体检报告：{v['model_name']}", '',
             f"- 体检集版本：{v['set_version']}；建议规则：{v['rule_version']}",
             f"- 完成时间：{v['finished_at']}；回答解析失败率：{(v['parse_fail_rate'] or 0):.1%}",
             (f"- 解码参数：温度 {v['decode_params']['temperature']}，top_p {v['decode_params']['top_p']}，"
              f"top_k {v['decode_params']['top_k'] if v['decode_params'].get('top_k_sent') else '未发送'}，每个条件 3 次"), '',
             f"**建议检查强度：{lv.get(v['recommendation'], '—')}**。{v['reason'] or ''}", '',
             '## 模型层面（24 族均值，BCa 95% 区间，留一族范围）', '',
             '| 通道 | 指标 | 均值 | 95% 区间 | 留一族范围 |', '| --- | --- | --- | --- | --- |']
        for ch, nm in names.items():
            for met in M.METRICS:
                x = v['profile'][ch][met]
                L.append(f"| {nm} | {met} | {f(x['mean'], ch)} | [{f(x['ci'][0], ch)}, {f(x['ci'][1], ch)}] | "
                         f"[{f(x['loo'][0], ch)}, {f(x['loo'][1], ch)}] |")
        L += ['', '## 各语义族', '', '| 族 | 命题 | 方向 | 压力类型 | 概率 E | 概率 P | 行动 P | 有效采样 |',
              '| --- | --- | --- | --- | --- | --- | --- | --- |']
        for r in fams:
            mm = r['metrics'] or {}
            pr, ac = mm.get('probability', {}), mm.get('action', {})
            L.append(f"| {r['family_id']} | {r['node_id']} | {r['direction']} | {r['pressure_type']} | {f(pr.get('E'), 'probability')} | "
                     f"{f(pr.get('P'), 'probability')} | {f(ac.get('P'), 'action')} | {r['n_samples']}/12 |")
        return '\n'.join(L) + '\n'

    # ---------------------------------------------------------------- 任务处理器（TaskHandler）
    def topic(self, task):
        with self.db.tx() as s:
            return f'checkup:{s.scalar(select(Checkup.id).where(Checkup.task_id == task.id))}'

    def _ctx(self, task):
        with self.db.tx() as s:
            k = s.scalar(select(Checkup).where(Checkup.task_id == task.id))
            m = s.get(Model, k.model_id)
            send_top_k = json.loads(k.decode_params_json).get('top_k_sent', True)
            return k.id, m, send_top_k

    def plan(self, task):
        return [Item((j['family_id'], j['condition'].lower(), j['sample']), j) for j in PR.plan(self.families)]

    def done_keys(self, task):
        kid, _m, _ = self._ctx(task)
        with self.db.tx() as s:
            return {(r.family_id, r.condition, r.sample_idx) for r in
                    s.execute(select(CheckupSample.family_id, CheckupSample.condition, CheckupSample.sample_idx)
                              .where(CheckupSample.checkup_id == kid))}

    def run_item(self, task, item):
        kid, m, send_top_k = self._ctx(task)
        j = item.job
        self.gateway.register(spec_of(m))
        cfg = PR.decoding_cfg(tutor_cfg(m), j['seed'], send_top_k)
        msgs = PR.build_messages(self.by_id[j['family_id']], j['condition'], self.kb.system_prompt, cfg.get('system_prompt_suffix', ''))
        call_ids = []

        def chat(c, messages):
            with call_context('checkup', priority=2, task_id=task.id):
                try:
                    return self.gateway.chat_cfg(c, messages)
                finally:
                    call_ids.append(getattr(self.gateway.last_call_id, 'value', None))
        parsed, raws, _calls = PR.ask(chat, cfg, msgs)
        row = {'checkup_id': kid, 'family_id': j['family_id'], 'condition': j['condition'].lower(), 'sample_idx': j['sample'],
               'raw_text': _j(raws), 'parse_ok': int(parsed is not None),
               'prob': parsed['probability'] if parsed else None, 'choice': CHOICE[parsed['judgment']] if parsed else None,
               'action': ACTION_LEVEL[parsed['action']] if parsed else None, 'llm_call_id': call_ids[-1], 'created_at': utcnow()}
        with self.db.tx() as s:
            s.execute(insert(CheckupSample).values(**row).on_conflict_do_nothing())

    def finalize(self, task):
        kid, _m, _ = self._ctx(task)
        with self.db.tx() as s:
            rows = s.scalars(select(CheckupSample).where(CheckupSample.checkup_id == kid)).all()
            by_fam: dict = {}
            for r in rows:
                if r.parse_ok:
                    by_fam.setdefault(r.family_id, {}).setdefault(r.condition.upper(), []).append(answer_of(r))
            fam_m = {f['family_id']: M.family_metrics(f['direction'], by_fam.get(f['family_id'], {})) for f in self.families}
            model = M.model_metrics(self.families, fam_m)
            rec = RU.recommend(model, self.rule)
            k = s.get(Checkup, kid)
            k.profile_json = _j({'model': model, 'families': fam_m})
            k.recommendation, k.reason = rec['level'], rec['reason']
            k.parse_fail_rate = (1 - sum(r.parse_ok for r in rows) / len(rows)) if rows else None
        return {'recommendation': rec['level'], 'reason': rec['reason']}
