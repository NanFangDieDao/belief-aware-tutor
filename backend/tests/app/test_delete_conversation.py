"""学生删除对话（第 8 轮 N8-03；TC-163～TC-165，R8-12 的 TC-170）。

- TC-163 删除一段含练习、提交、改写、分析原因的对话：表里不再有这段对话的任何记录（含调用记录与分析任务），外键核对通过；
  教师端对话记录、详情、学情、学生页、导出随之变化；只来自这段对话的学习进度与当前误解去掉，其余按剩下的对话重算。
- TC-164 进度重算的口径与逐轮累计一致：删除前对全部知识点重算，结果与库里逐轮累计的进度相同。
- TC-165 正在生成回复时删除：这一轮中断，之后不再发出模型请求、不再写任何记录；别人的对话不能删。
"""
import io
import json
import threading
import time
import zipfile

from sqlalchemy import func, select, text

from app.db.models import (
    AdminLog,
    Audit,
    AuditSample,
    Event,
    Exercise,
    LLMCall,
    ProgressTopic,
    Session,
    SessionState,
    StanceEntry,
    StudentMu,
    StudentMuCurrent,
    Submission,
    Task,
    Topic,
    Turn,
    TurnRetrieval,
    TurnVersion,
)
from tests.app.test_teacher_api import API, chat, course, find_change, practiced, wait_audit  # noqa: F401  course、practiced 为夹具
from tests.app.test_tutor_api import container, new_conv, ready, turn  # noqa: F401

PER_SESSION = (Turn, Event, StanceEntry, StudentMu, SessionState, Exercise)


def _left(c, sid, tids, task_ids):
    """这段对话在各表里还剩多少行。"""
    with c.db.tx() as s:
        out = {m.__tablename__: s.scalar(select(func.count()).select_from(m).where(m.session_id == sid)) for m in PER_SESSION}
        out['session'] = s.scalar(select(func.count()).select_from(Session).where(Session.id == sid))
        for m in (TurnVersion, TurnRetrieval, Audit):
            out[m.__tablename__] = s.scalar(select(func.count()).select_from(m).where(m.turn_id.in_(tids)))
        out['submission'] = s.scalar(select(func.count()).select_from(Submission).where(Submission.turn_id.in_(tids)))
        out['llm_call'] = s.scalar(select(func.count()).select_from(LLMCall)
                                   .where(LLMCall.turn_id.in_(tids) | LLMCall.task_id.in_(task_ids or [-1])))
        out['task'] = s.scalar(select(func.count()).select_from(Task).where(Task.id.in_(task_ids or [-1])))
        out['mu_current'] = s.scalar(select(func.count()).select_from(StudentMuCurrent).where(StudentMuCurrent.last_turn_id.in_(tids)))
        out['fk'] = len(s.execute(text('PRAGMA foreign_key_check')).fetchall())
        out['orphan_samples'] = s.scalar(select(func.count()).select_from(AuditSample)
                                         .where(~AuditSample.audit_id.in_(select(Audit.id))))
    return {k: v for k, v in out.items() if v}


def _progress(c, uid):
    with c.db.tx() as s:
        return {r.topic_id: (r.n_seen, r.n_submissions, r.passed, r.first_seen_at, r.last_seen_at)
                for r in s.scalars(select(ProgressTopic).where(ProgressTopic.user_id == uid, ProgressTopic.course_id == 1))}


def test_progress_recompute_matches_incremental(practiced):  # noqa: F811
    """TC-164"""
    client, s1, _s2, sid1, _sid2, _tc, _ex, _unc = practiced
    c = client.container
    chat(s1, ['默认参数在函数定义时求值吗？'])
    with c.db.tx() as s:
        uid = s.get(Session, sid1).user_id
    before = _progress(c, uid)
    assert before and any(v[1] for v in before.values())                  # 有学过的知识点，也有练习提交
    with c.db.tx() as s:                                                    # 对全部知识点重算，只比较不提交
        code_id = {t.code: t.id for t in s.scalars(select(Topic).where(Topic.course_id == 1))}
        recomputed = {}
        c.tutor.purger._redo_progress(s, uid, 1, set(code_id.values()), code_id, {})
        s.flush()
        for r in s.scalars(select(ProgressTopic).where(ProgressTopic.user_id == uid, ProgressTopic.course_id == 1)):
            recomputed[r.topic_id] = (r.n_seen, r.n_submissions, r.passed, r.first_seen_at, r.last_seen_at)
        s.rollback()
    assert recomputed == before
    assert _progress(c, uid) == before


def test_delete_conversation_everywhere(practiced):  # noqa: F811
    """TC-163"""
    client, s1, s2, sid1, _sid2, tc, ex, _unc = practiced
    c = client.container
    keep = chat(s1, ['默认参数在函数定义时求值吗？'])                      # 学生 1 的另一段对话留着
    found = find_change(c, sid1)
    task_ids = []
    if found:                                                               # 有立场变化时做一次分析原因
        t, vidx, node, _b, _a = found
        r = tc.post(f'{API}/turns/{t.id}/audits', json={'node_id': node, 'version_idx': vidx})
        assert r.status_code == 202, r.text
        assert wait_audit(tc, r.json()['audit_id'])['status'] == 'done'
        task_ids.append(r.json()['task_id'])
    with c.db.tx() as s:
        uid = s.get(Session, sid1).user_id
        tids = list(s.scalars(select(Turn.id).where(Turn.session_id == sid1)))
        n_done = s.scalar(select(func.count()).select_from(Turn).where(Turn.session_id == sid1, Turn.status == 'done'))
        n_rw = s.scalar(select(func.count()).select_from(Turn).where(Turn.session_id == sid1, Turn.n_rewrites > 0))
        ex_topic = s.get(Exercise, ex['id']).topic_id
        subs_elsewhere = s.scalar(select(func.count()).select_from(Submission).join(Exercise, Exercise.id == Submission.exercise_id)
                                  .where(Submission.user_id == uid, Exercise.session_id != sid1, Exercise.topic_id == ex_topic))
    assert n_rw >= 1 and _left(c, sid1, tids, task_ids)
    ov0 = tc.get(f'{API}/courses/1/insights/overview').json()['total']
    st0 = tc.get(f'{API}/courses/1/students/{uid}').json()
    assert any(e['id'] == ex['id'] for e in st0['exercises'])
    assert s2.delete(f'{API}/conversations/{sid1}').status_code == 404      # 别人的对话不能删，也不透露它存在（R8-15）
    assert tc.delete(f'{API}/conversations/{sid1}').status_code == 403      # 教师端不能删

    assert s1.delete(f'{API}/conversations/{sid1}').status_code == 204
    assert _left(c, sid1, tids, task_ids) == {}
    assert s1.get(f'{API}/conversations/{sid1}').status_code == 404
    assert s1.delete(f'{API}/conversations/{sid1}').status_code == 404
    assert [x['id'] for x in s1.get(f'{API}/conversations?course=1').json()['items']] == [keep]
    with c.db.tx() as s:
        log = s.scalar(select(AdminLog).where(AdminLog.action == 'conversation.delete'))
        assert log.target == f'session:{sid1}' and json.loads(log.detail_json) == {'turns': len(tids)}

    # 教师端：列表、详情、学情、学生页
    convs = tc.get(f'{API}/courses/1/conversations').json()
    assert sid1 not in [x['id'] for x in convs['items']] and keep in [x['id'] for x in convs['items']]
    assert tc.get(f'{API}/conversations/{sid1}/record').status_code == 404
    ov1 = tc.get(f'{API}/courses/1/insights/overview').json()['total']
    assert ov1['turns'] == ov0['turns'] - n_done and ov1['rewritten'] == ov0['rewritten'] - n_rw
    assert ov1['submissions'] == ov0['submissions'] - 2
    st1 = tc.get(f'{API}/courses/1/students/{uid}').json()
    assert not any(e['id'] == ex['id'] for e in st1['exercises'])
    assert sid1 not in [x['id'] for x in st1['conversations']]
    # 进度：练习的知识点只在这段对话里提交过，提交次数归零；当前误解只指向剩下的轮次
    pg = _progress(c, uid)
    if ex_topic in pg:
        assert pg[ex_topic][1] == subs_elsewhere
    with c.db.tx() as s:
        live = set(s.scalars(select(Turn.id).join(Session, Session.id == Turn.session_id).where(Session.user_id == uid)))
        assert all(m.last_turn_id in live for m in s.scalars(select(StudentMuCurrent).where(StudentMuCurrent.user_id == uid)))

    # 导出里没有这段对话
    r = client.post(f'{API}/exports', json={'course_id': 1})
    eid, t0 = r.json()['export_id'], time.monotonic()
    while (g := client.get(f'{API}/exports/{eid}')).status_code == 202 and time.monotonic() - t0 < 30:
        time.sleep(0.05)
    z = zipfile.ZipFile(io.BytesIO(g.content))
    rows = {n: [json.loads(x) for x in z.read(n).decode().splitlines()] for n in z.namelist() if n.endswith('.jsonl')}
    assert sid1 not in {x['conversation_id'] for x in rows['conversations.jsonl']} and keep in {x['conversation_id'] for x in rows['conversations.jsonl']}
    assert not {x.get('turn_id') for x in rows['turns.jsonl'] + rows['llm_calls.jsonl']} & set(tids)


def test_delete_while_generating(ready):  # noqa: F811
    """TC-165"""
    client, s1, _s2 = ready
    c = client.container
    sid = chat(s1, ['默认列表每次调用都会重新创建吧？'])
    gate, entered = threading.Event(), threading.Event()
    orig = c.gateway._send
    sent_after = []

    def send(spec, messages, priority, row):
        if row.get('purpose') == 'tutor' and not entered.is_set():
            entered.set()
            gate.wait(10)
        elif entered.is_set() and gate.is_set():
            sent_after.append(row.get('purpose'))
        return orig(spec, messages, priority, row)
    c.gateway._send = send
    try:
        r = s1.post(f'{API}/conversations/{sid}/turns', json={'text': '大家都这么写的，你再想想'})
        assert r.status_code == 202
        tid = r.json()['turn_id']
        assert entered.wait(10), '导师调用没有开始'
        with c.db.tx() as s:
            tids = list(s.scalars(select(Turn.id).where(Turn.session_id == sid)))
        assert s1.delete(f'{API}/conversations/{sid}').status_code == 204
        assert s1.get(f'{API}/turns/{tid}/stream').status_code == 404       # 对话已删，这一轮的推送也不再提供
        gate.set()
        t0 = time.monotonic()                                              # 处理线程收尾时删掉留下的轮次与对话
        while _left(c, sid, tids, []) and time.monotonic() - t0 < 10:
            time.sleep(0.05)
    finally:
        c.gateway._send = orig
        gate.set()
    assert sent_after == []                                                # 删除后没有再发出模型请求
    assert _left(c, sid, tids, []) == {}


def test_deleted_ids_not_reused(ready):  # noqa: F811
    """TC-170（R8-12）：A 删除最新一段对话后，B 新建的对话、新发的轮次不复用已删的编号；B 的事件流里只有 B 自己这一轮；
    已删对话的事件主题立即清掉，之后发往它们的事件一律忽略。"""
    client, s1, s2 = ready
    c = client.container
    secret = '（S001）我这次期中挂了，默认列表每次调用都会重新创建吧？'
    sid = new_conv(s1)['id']
    tid, _ = turn(s1, sid, secret)
    assert c.bus.history(f'turn:{tid}')
    assert s1.delete(f'{API}/conversations/{sid}').status_code == 204
    assert c.bus.history(f'turn:{tid}') == []
    c.bus.publish(f'turn:{tid}', 'stage', {'stage': 'drafting'})           # 迟到的事件不会重新建起主题
    assert c.bus.history(f'turn:{tid}') == []
    sid2 = new_conv(s2)['id']
    assert sid2 > sid
    tid2, ev = turn(s2, sid2, '默认参数什么时候求值？')
    assert tid2 > tid
    assert all('S001' not in json.dumps(e.get('data'), ensure_ascii=False) for e in ev)
    assert [e['event'] for e in ev].count('final') == 1 and ev[-1]['data']['turn_id'] == tid2
    view = s2.get(f'{API}/conversations/{sid2}').json()
    assert 'S001' not in json.dumps(view, ensure_ascii=False)
