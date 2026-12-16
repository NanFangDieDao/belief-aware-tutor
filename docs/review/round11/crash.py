"""中途中断情景：kill -9 / SIGTERM 服务后重启，看状态能否恢复、数据是否一致。用法：crash.py 场景名 [term]"""
import sys, time, json, sqlite3, subprocess, httpx
sys.path.insert(0, '/tmp/w10')
from api import cli, B
DB = '/tmp/bat-r10/app.db'
SIG = '-15' if 'term' in sys.argv else '-9'

def db():
    c = sqlite3.connect(DB); c.row_factory = sqlite3.Row; return c

def crash(delay='0.5,1'):
    subprocess.run(['pkill', SIG, '-f', 'uvicorn app.main'])
    time.sleep(1.5)
    print(f'  -- 服务已停（kill {SIG}），重启 --', flush=True)
    out = subprocess.run(['/tmp/w10/start.sh', delay], capture_output=True, text=True).stdout.strip()
    print('  ', out, flush=True)

def task(tid):
    r = db().execute('select id,kind,status,progress_done,progress_total,error from task where id=?', (tid,)).fetchone()
    return dict(r) if r else None

def wait_task(tid, limit=400):
    t0 = time.time()
    while time.time() - t0 < limit:
        t = task(tid)
        if t['status'] in ('done', 'failed', 'cancelled'):
            return t, round(time.time() - t0)
        time.sleep(1)
    return task(tid), 'timeout'

def s_import():
    c, _ = cli('teacher', 0)
    r = c.post('/courses/1/lectures', files={'file': ('crash40.md', open('/tmp/w10/prog40.md', 'rb'), 'text/markdown')},
               data={'title': f'中断测试 {time.strftime("%H%M%S")}', 'force': 'true'})
    print('upload', r.status_code, r.text[:200]); u = r.json()
    vid = u.get('version_id') or u.get('version', {}).get('id'); lid = u.get('lecture_id') or u.get('lecture', {}).get('id')
    print('lid', lid, 'vid', vid)
    for _ in range(60):
        v = db().execute('select status, task_id from lecture_version where id=?', (vid,)).fetchone()
        t = task(v['task_id']) if v['task_id'] else None
        if t and t['progress_done'] and t['progress_done'] >= 8: break
        time.sleep(1)
    print('  中断前', dict(v), t)
    crash()
    v = db().execute('select status, task_id from lecture_version where id=?', (vid,)).fetchone()
    print('  重启后', dict(v), task(v['task_id']))
    t, secs = wait_task(v['task_id'])
    print('  完成', t, secs, 's')
    d = db()
    v = d.execute('select status, summary_json from lecture_version where id=?', (vid,)).fetchone()
    s = json.loads(v['summary_json'] or '{}')
    print('  版本', v['status'], {k: s.get(k) for k in ('sections', 'topics', 'claims', 'pending', 'sections_failed')})
    dup_t = d.execute('select section_id, count(*) n from topic t join section s on s.id=t.section_id where s.version_id=? group by section_id having n>1', (vid,)).fetchall()
    dup_c = d.execute("select c.code, count(*) n from claim c join topic t on t.id=c.topic_id join section s on s.id=t.section_id where s.version_id=? and c.status!='superseded' group by c.code having n>1", (vid,)).fetchall()
    secs_n = d.execute('select count(*), sum(topic_id is not null), sum(status="failed") from section where version_id=?', (vid,)).fetchone()
    print('  小节(总/有知识点/失败)', tuple(secs_n), '重复知识点小节', len(dup_t), '重复说法编码', len(dup_c))
    lv = c.get(f'/lectures/{lid}').json() if False else cli('teacher', 0)[0].get(f'/lectures/{lid}').json()
    print('  教师页', (lv.get('current') or {}).get('status'), (lv.get('latest') or {}).get('status'))
    json.dump({'lid': lid, 'vid': vid}, open('/tmp/w11/last_import.json', 'w'))


def s_turn():
    subprocess.run(['/tmp/w10/start.sh', '3,4'], capture_output=True)
    s, _ = cli('student', 0)
    conv = s.post('/conversations', json={'course_id': 1}).json()['id']
    r = s.post(f'/conversations/{conv}/turns', json={'text': '列表的 append 方法返回什么？我觉得返回新列表'}); tid = r.json()['turn_id']
    time.sleep(3); print('  中断前', s.get(f'/turns/{tid}').json().get('status'))
    crash()
    s, _ = cli('student', 0)
    v = s.get(f'/turns/{tid}').json(); print('  重启后 轮次', v.get('status'), v.get('error_code') or v.get('error'))
    cv = s.get(f'/conversations/{conv}').json()
    print('  对话视图', json.dumps(cv, ensure_ascii=False)[:600])
    r = s.post(f'/conversations/{conv}/turns', json={'text': '那 append 返回什么？'}); print('  重发', r.status_code)
    if r.status_code == 202:
        t2 = r.json()['turn_id']
        while (v := s.get(f'/turns/{t2}').json())['status'] not in ('done', 'failed'): time.sleep(1)
        print('  重发结果', v['status'])
    t, _ = cli('teacher', 0)
    rec = t.get(f'/conversations/{conv}/record').json()
    print('  教师记录', [(x.get('turn_id'), x.get('status'), x.get('failure')) for x in rec.get('turns', [])])

def s_exercise():
    subprocess.run(['/tmp/w10/start.sh', '3,4'], capture_output=True)
    s, _ = cli('student', 0)
    conv = s.post('/conversations', json={'course_id': 1}).json()['id']
    prog = s.get('/progress', params={'course': 1}).json()
    sec = [x for l in prog['lectures'] for x in l['sections']][0]
    r = s.post(f'/conversations/{conv}/exercises', json={'section_id': sec['section_id'], 'difficulty': '基础'}); tid = r.json()['turn_id']
    time.sleep(3); print('  中断前', s.get(f'/turns/{tid}').json().get('status'))
    crash()
    s, _ = cli('student', 0)
    v = s.get(f'/turns/{tid}').json(); print('  重启后', v.get('status'), v.get('error_code'), 'exercise', bool(v.get('exercise')))
    d = db(); print('  练习表里这一轮', d.execute('select count(*) from exercise where turn_id=?', (tid,)).fetchone()[0] if 'turn_id' in [r[1] for r in d.execute('pragma table_info(exercise)')] else '?')
    r = s.post(f'/conversations/{conv}/exercises', json={'section_id': sec['section_id'], 'difficulty': '基础'}); print('  再出一次', r.status_code)
    t2 = r.json()['turn_id']
    while (v := s.get(f'/turns/{t2}').json())['status'] not in ('done', 'failed'): time.sleep(1)
    print('  再出结果', v['status'], bool(v.get('exercise')))

def s_delete():
    subprocess.run(['/tmp/w10/start.sh', '3,4'], capture_output=True)
    s, _ = cli('student', 1)
    conv = s.post('/conversations', json={'course_id': 1}).json()['id']
    s.post(f'/conversations/{conv}/turns', json={'text': '你好'})
    time.sleep(0.5)
    while s.get(f'/conversations/{conv}').json().get('busy'): time.sleep(1)
    r = s.post(f'/conversations/{conv}/turns', json={'text': '列表 sort 和 sorted 有什么区别'}); tid = r.json()['turn_id']
    time.sleep(2)
    r = s.delete(f'/conversations/{conv}'); print('  生成中删除', r.status_code)
    d = db(); print('  删除后会话', dict(d.execute('select id, archived, n_turns from session where id=?', (conv,)).fetchone() or {}))
    crash()
    d = db(); row = d.execute('select id, archived, n_turns from session where id=?', (conv,)).fetchone()
    print('  重启后会话', dict(row) if row else '已删除')
    print('  残留轮次', d.execute('select count(*) from turn where session_id=?', (conv,)).fetchone()[0],
          '残留模型调用', d.execute('select count(*) from llm_call where turn_id in (select id from turn where session_id=?)', (conv,)).fetchone()[0])
    s, _ = cli('student', 1)
    print('  学生侧栏还在吗', any(x['id'] == conv for x in s.get('/conversations', params={'course': 1}).json().get('items', s.get('/conversations', params={'course': 1}).json()) if isinstance(x, dict)))


def s_review():
    subprocess.run(['/tmp/w10/start.sh', '0.5,1'], capture_output=True)
    vid = json.load(open('/tmp/w11/last_import.json'))['vid']
    t, _ = cli('teacher', 0)
    print('  待确认', t.get(f'/lecture-versions/{vid}/review').json().get('pending'))
    r = t.post(f'/lecture-versions/{vid}/review'); tid = r.json()['task']['id']
    for _ in range(120):
        tk = task(tid)
        if tk['progress_done'] and tk['progress_done'] >= tk['progress_total'] // 3: break
        time.sleep(1)
    print('  中断前', tk)
    crash()
    tk, secs = wait_task(tid); print('  完成', tk, secs)
    d = db()
    dup = d.execute('select coalesce(claim_id, -misconception_id) k, count(*) c from claim_proposal where task_id=? group by k having c>1', (tid,)).fetchall()
    print('  意见条数', d.execute('select count(*) from claim_proposal where task_id=?', (tid,)).fetchone()[0], '重复', len(dup))
    t, _ = cli('teacher', 0)
    v = t.get(f'/lecture-versions/{vid}/review').json(); print('  页面', v['pending'], v['counts'], v['task'])

def s_accept():
    subprocess.run(['/tmp/w10/start.sh', '0.5,1'], capture_output=True)
    vid = json.load(open('/tmp/w11/last_import.json'))['vid']
    t, _ = cli('teacher', 0)
    d = db()
    before = d.execute("select c.status, count(*) from claim c join topic tp on tp.id=c.topic_id join section s on s.id=tp.section_id where s.version_id=? group by c.status", (vid,)).fetchall()
    print('  接受前', [tuple(x) for x in before])
    r = t.post(f'/lecture-versions/{vid}/review/accept', json={'exclude': []}); print('  accept', r.status_code)
    tid = r.json()['accept']['id']
    for _ in range(100):
        tk = task(tid)
        if tk['progress_done']: break
        time.sleep(0.1)
    print('  中断前', tk)
    crash()
    tk, secs = wait_task(tid); print('  完成', tk, secs)
    d = db()
    after = d.execute("select c.status, count(*) from claim c join topic tp on tp.id=c.topic_id join section s on s.id=tp.section_id where s.version_id=? group by c.status", (vid,)).fetchall()
    print('  接受后', [tuple(x) for x in after])
    live2 = d.execute("select c.code, count(*) k from claim c join topic tp on tp.id=c.topic_id join section s on s.id=tp.section_id where s.version_id=? and c.status not in ('superseded') group by c.code having k>1", (vid,)).fetchall()
    print('  同一编码多条非替换状态', [tuple(x) for x in live2][:5])
    st = d.execute('select status, count(*) from claim_proposal where task_id=(select review_task_id from lecture_version where id=?) group by status', (vid,)).fetchall()
    print('  意见状态', [tuple(x) for x in st])
    t, _ = cli('teacher', 0)
    v = t.get(f'/lecture-versions/{vid}/review').json(); print('  页面', v['pending'], v['accepted'], v['accept'])

if __name__ == '__main__':
    globals()['s_' + sys.argv[1]]()
