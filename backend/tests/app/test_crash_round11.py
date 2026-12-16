"""第 11 轮 U11-02：中途中断（服务重启）后的显示与收尾。

- TC-199（U11-02a）失败的轮次在对话记录里带学生原话、附带的代码、给学生看的一句话和能否重发；事件流补出的结束事件与之相同，
  序号大于重启前发出的（U11-01）。
- TC-200（U11-02b）只有失败轮次的对话不算“空对话”，“新对话”不会沿用它。
- TC-201（U11-02c）生成中删除、没来得及收尾就重启的对话，启动时接着删完。
- TC-202（U11-02f）导出途中服务重启：提示“服务刚重启，请重新导出”。
"""
import os

from sqlalchemy import select

from app.core.clock import utcnow
from app.db.models import Session, Turn
from tests.app.test_delete_conversation import _left
from tests.app.test_teacher_api import API, chat
from tests.app.test_tutor_api import container, new_conv, read_stream, ready  # noqa: F401  夹具


def _crash_turn(c, sid, text, code=None):
    """模拟生成中断电：插一条进行中的轮次，再走启动恢复。"""
    with c.db.tx() as s:
        seq = (s.scalar(select(Turn.seq).where(Turn.session_id == sid).order_by(Turn.seq.desc()).limit(1)) or 0) + 1
        t = Turn(session_id=sid, seq=seq, status='running', student_text=text, code_attached=code, prompt_version='v',
                 created_at=utcnow())
        s.add(t)
        s.flush()
        s.get(Session, sid).busy_turn_id = t.id
        tid = t.id
    c.recover()
    return tid


def test_failed_turn_view_same_before_and_after_reload(ready):  # noqa: F811
    """TC-199、TC-200"""
    client, s1, _s2 = ready
    c = client.container
    conv = new_conv(s1)
    tid = _crash_turn(c, conv['id'], '默认参数每次都会重新创建吗？', 'def f(a=[]):\n    return a')
    v = s1.get(f'{API}/conversations/{conv["id"]}').json()
    t = v['turns'][-1]
    assert (t['turn_id'], t['status'], t['error_code']) == (tid, 'failed', 'E_INTERRUPTED')
    assert t['error'] == '这一轮中断了，可以重发' and t['retryable'] is True
    assert t['student_text'] == '默认参数每次都会重新创建吗？' and t['code'].startswith('def f')
    ev = read_stream(s1, tid, after=c.bus.base - 5)                       # 浏览器带着重启前的序号重连
    assert len(ev) == 1 and ev[0]['event'] == 'error' and ev[0]['id'] > c.bus.base - 5
    assert ev[0]['data'] == {'code': 'E_INTERRUPTED', 'message': t['error'], 'retryable': True}
    rows = {r['id']: r for r in s1.get(f'{API}/conversations', params={'course': 1}).json()['items']}
    assert rows[conv['id']]['n_turns'] == 0 and rows[conv['id']]['empty'] is False        # 只有失败轮次：不是空对话
    fresh = new_conv(s1)
    rows = {r['id']: r for r in s1.get(f'{API}/conversations', params={'course': 1}).json()['items']}
    assert rows[fresh['id']]['empty'] is True
    done = s1.get(f'{API}/conversations/{chat(s1, ["默认参数在定义时求值吗？"])}').json()['turns'][-1]
    assert done['error'] is None and done['retryable'] is False


def test_recover_finishes_delete_left_by_crash(ready):  # noqa: F811
    """TC-201：删除时那一轮还在生成（对话标为删除中，留着那一轮），没收尾就重启：启动时删完。"""
    client, s1, _s2 = ready
    c = client.container
    sid = chat(s1, ['默认参数在定义时求值吗？'])
    with c.db.tx() as s:
        t = Turn(session_id=sid, seq=2, status='running', student_text='再讲讲', prompt_version='v', created_at=utcnow())
        s.add(t)
        s.flush()
        keep = t.id
        sess = s.get(Session, sid)
        sess.busy_turn_id = keep
        tids = list(s.scalars(select(Turn.id).where(Turn.session_id == sid)))
        c.tutor.purger.purge(s, sess, keep_turn=keep)
    with c.db.tx() as s:
        assert s.get(Session, sid).archived == 2 and s.get(Turn, keep) is not None
    c.recover()
    assert _left(c, sid, tids, []) == {}
    c.recover()                                                            # 再启动一次也没事
    assert _left(c, sid, tids, []) == {}


def test_export_interrupted_by_restart(ready):  # noqa: F811
    """TC-202"""
    client, _s1, _s2 = ready
    c = client.container
    r = client.post(f'{API}/exports', json={'course_id': 1})
    assert r.status_code == 202
    eid = r.json()['export_id']
    c.executor.submit(lambda: None).result()
    path = c.exports._path(eid)
    for _ in range(200):                                                   # 等它写完，再模拟“重启后进程里没有、文件也没写完”
        if os.path.isfile(path):
            break
        import time
        time.sleep(0.05)
    os.remove(path)
    c.exports.status.clear()
    g = client.get(f'{API}/exports/{eid}')
    assert g.status_code == 409 and g.json()['error']['message'] == '服务刚重启，请重新导出。'
